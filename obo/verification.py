"""Local evidence for a discovery. Check local files separately from reported outcomes."""

import json
import secrets
from datetime import UTC, datetime
from pathlib import Path

from . import discovery, drafts, folders
from .common import Problem, digest, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS discovery_fixes(
 id TEXT PRIMARY KEY, project TEXT, source TEXT, pattern TEXT, data TEXT);
CREATE INDEX IF NOT EXISTS reviews_by_pattern ON reviews(project,json_extract(data,'$.target.source'),json_extract(data,'$.pattern'));
CREATE INDEX IF NOT EXISTS discovery_fix_scope ON discovery_fixes(project,source,pattern);
"""


def stamp():
    return datetime.now(UTC).isoformat()


def history(app, key):
    return [
        json.loads(row[0])
        for row in app.db.execute(
            """SELECT data FROM discovery_fixes WHERE project=? AND source=? AND pattern=?
           ORDER BY rowid DESC""",
            (app.config["project"], app.config["source"], key),
        )
    ]


def save(app, key, fix):
    with app.db:
        app.db.execute(
            """INSERT INTO discovery_fixes VALUES(?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET data=excluded.data""",
            (fix["id"], app.config["project"], app.config["source"], key, json.dumps(fix)),
        )
    return fix


def record(app, key, version, path, content, action, **extra):
    return save(
        app,
        key,
        {
            "id": secrets.token_hex(16),
            "version": version,
            "path": str(path),
            "hash": digest(content.encode()),
            "action": action,
            "created": stamp(),
            "outcome": "untested",
            "note": "",
            **extra,
        },
    )


def detect_skill(app, card, text):
    path = drafts.destination(app.home, text)
    if drafts.matches(path, text):
        return record(
            app,
            card["id"],
            card["version"],
            path,
            text,
            "Detected in Library",
            draft=digest(text.encode()),
        )
    return None


def matches_review(app, r):
    try:
        current = app.reviewed_target(r)
        return (current["text"], current["mode"], current["path"]) == (
            r["after"],
            r["mode"],
            r["path"],
        )
    except folders.UNAVAILABLE:
        return False


def patch(app, r, version, external=False):
    target = r["target"]
    path = Path(target.get("folder") or target["skills"]) / r["path"]
    return record(
        app,
        r["pattern"],
        version,
        path,
        r["after"],
        "Detected patch" if external else "Applied patch",
        review=r["id"],
        external=external,
    )


def detect_patch(app, card):
    for row in app.db.execute(
        """SELECT data FROM reviews WHERE project=? AND
            json_extract(data,'$.target.source')=? AND json_extract(data,'$.pattern')=?
            AND json_extract(data,'$.status') IN ('applied','accepted','proposed')
            ORDER BY rowid DESC""",
        (app.config["project"], app.config["source"], card["id"]),
    ):
        review = json.loads(row[0])
        if (
            review.get("pattern_version", card["version"]) == card["version"]
            and review.get("classification") == card["classification"]
            and review.get("after")
            and matches_review(app, review)
        ):
            return patch(app, review, card["version"], review["status"] != "applied")
    return None


def resolve_by_model(app, card, review, quote):
    """Keep the source of a judgment separate from a passing test."""
    key = card["id"]
    target = review["target"]
    path = Path(target.get("folder") or target["skills"]) / review["path"]
    decided = stamp()
    report = discovery.assessment(app.db, app.config, key)
    with app.db:
        updated = app.db.execute(
            """UPDATE discovery_decisions SET resolved=1,previous_action=action,action=NULL,
               decided=?, basis=? WHERE project=? AND source=? AND pattern=? AND version=?
               AND action IS NOT NULL AND recurrence IS NULL AND resolved=0""",
            (
                decided,
                discovery.basis(card["title"], report),
                app.config["project"],
                app.config["source"],
                key,
                card["version"],
            ),
        )
        require(updated.rowcount == 1, "Discovery changed. Review it again.")
        record(
            app,
            key,
            card["version"],
            path,
            review["before"],
            "Resolved by model",
            judgment=review["id"],
            model=review["model"],
            quote=quote,
            note=review["proposal"]["reason"],
            outcome="judged",
            auto_resolved=decided,
        )


def retest(app, key, fix):
    # Preserve the earlier observation. A restored file needs a new result.
    fresh = {
        **fix,
        "id": secrets.token_hex(16),
        "outcome": "untested",
        "note": "",
        "created": stamp(),
        "action": "Reopened for testing",
        "reopened": True,
    }
    for field in ("tested", "ref", "missing", "auto_resolved"):
        fresh.pop(field, None)
    if fix.get("review") and not fix["external"]:
        review = app.get(fix["review"])
        app.save({**review, "outcome": "untested", "note": "", "follow_ref": ""})
    return save(app, key, fresh)


def present(app, fix, text):
    if fix.get("judgment"):
        try:
            review = app.get(fix["judgment"])
            current = app.reviewed_target(review)
            return current["sha256"] == fix["hash"] and current["mode"] == review["mode"]
        except folders.UNAVAILABLE:
            return False
    if fix.get("review"):
        review = app.get(fix["review"])
        statuses = ("accepted", "proposed") if fix["external"] else ("applied",)
        current = (
            review["status"] in statuses
            and digest(review["after"].encode()) == fix["hash"]
            and matches_review(app, review)
        )
        return current
    if not text or digest(text.encode()) != fix["draft"]:
        return False
    path = drafts.destination(app.home, text)
    return str(path) == fix["path"] and drafts.matches(path, text)


def reconcile(app, cards):
    for card in cards:
        if card["bucket"] in ("dismissed", "earlier"):
            continue
        key = card["id"]
        report = discovery.assessment(app.db, app.config, key) or {}
        draft = drafts.saved(app.db, app.config, key, report)
        text = draft["skill_draft"] if draft else None
        records = history(app, key)
        fix = records[0] if records else None
        if not fix and report.get("version") == card["version"]:
            fix = detect_skill(app, card, text) if text else detect_patch(app, card)
        if not fix:
            continue
        if fix["version"] != card["version"]:
            if card["bucket"] != "inbox":
                card.update(
                    bucket="verify", reason="New evidence needs a fresh check.", action=None
                )
            continue
        if fix.get("judgment") and card["bucket"] != "resolved":
            # A reopened or superseded judgment cannot serve as a test result.
            continue
        if not present(app, fix, text):
            if not fix.get("missing"):
                with app.db:
                    app.db.execute(
                        """UPDATE discovery_decisions SET resolved=0,
                        previous_action=coalesce(action,previous_action), action=NULL
                        WHERE project=? AND source=? AND pattern=? AND version=?""",
                        (app.config["project"], app.config["source"], key, card["version"]),
                    )
                save(app, key, {**fix, "missing": True})
                if fix.get("judgment"):
                    card["previous_action"] = discovery.decision(app.db, app.config, key)[
                        "previous_action"
                    ]
            elif card["bucket"] == "inbox":
                continue
            card.update(
                bucket="verify",
                reason="The recorded fix changed or is no longer available.",
                action=None,
            )
            continue
        if fix.get("missing"):
            fix = retest(app, key, fix)
        if fix["outcome"] == "recurred" and card["bucket"] == "inbox":
            continue
        card["fix"] = fix
        card["action"] = None
        if fix.get("judgment"):
            card["reason"] = "Resolved by model judgment. No automated test was run."
        elif fix["outcome"] == "recurred":
            card.update(bucket="verify", reason="The problem recurred. Review the fix again.")
        elif fix["outcome"] == "worked" and card["bucket"] == "resolved":
            card["reason"] = "Verified against the current fix."
        else:
            card.update(
                bucket="followup", reason="Fix detected. Check the result in a fresh session."
            )


def verify(app, key, fix_id, outcome, note, ref="", review=None):
    require(
        outcome in ("worked", "recurred", "inconclusive", "untested")
        and isinstance(note, str)
        and (outcome == "untested" or note.strip() or ref),
        "Record a test observation or link a later turn.",
    )
    card = next((c for c in app.discoveries() if c["id"] == key), None)
    if not card or not (fix := card.get("fix")) or fix["id"] != fix_id:
        raise Problem("The fix or evidence changed. Refresh Discoveries.")
    require(
        (review is not None or card["bucket"] == "followup")
        and (None if fix.get("external") else fix.get("review")) == review,
        "Verify this change through its applied review.",
    )
    if ref:
        turn = app.history.resolve(app.config, ref)
        require(
            datetime.fromisoformat(turn["stamp"]) > datetime.fromisoformat(fix["created"]),
            "Choose a turn after the change.",
        )
    app._save_decision(key, card["version"], outcome == "worked", None)
    save(app, key, {**fix, "outcome": outcome, "note": note.strip(), "ref": ref, "tested": stamp()})

"""Local evidence for a discovery. Git publication and behavior are separate facts."""

import json
import re
import secrets
from datetime import UTC, datetime
from pathlib import Path

from . import discovery, drafts, folders, publish, skills, updates
from .common import Problem, digest, directory, require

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


def git_details(repo, path, content):
    """Only associate an existing local commit if its file has the exact expected bytes."""
    if not repo or not path.is_relative_to(repo):
        return {}
    try:
        relative = str(path.relative_to(repo))
        if (
            skills.git(repo, "cat-file", "blob", "HEAD:" + relative, optional=True)
            != content.encode()
        ):
            return {}
        commit = skills.git(repo, "log", "-1", "--format=%H", "--", relative).decode().strip()
        return {"repository": str(repo), "branch": updates.status(repo)["branch"], "commit": commit}
    except folders.UNAVAILABLE:
        return {}


def publication(fix):
    """Check the last synced upstream locally. Browsing must never fetch or push."""
    if not fix.get("commit"):
        return {}
    root, path = Path(fix["repository"]), Path(fix["path"])
    if not path.is_relative_to(root) or folders.checkout(path.parent) != root:
        return {}
    try:
        info = updates.status(root)
        if not info["upstream"] or info["branch"] != fix["branch"] or not updates.idle(root):
            return {}
        url = publish.upstream_url(root, info["remote"])
        if not url or (fix.get("remote_id") and fix["remote_id"] != digest(url)):
            return {}
        tip = updates.revision(root, "refs/remotes/" + info["upstream"])
        commit = fix["commit"]
        if not tip or not info["head"]:
            return {}
        relative = str(path.relative_to(root))
        for rev in {tip, info["head"], commit}:
            if (
                rev != commit
                and skills.git(root, "merge-base", "--is-ancestor", commit, rev, optional=True)
                is None
            ):
                return {}
            data = skills.git(root, "cat-file", "blob", rev + ":" + relative, optional=True)
            if data is None or digest(data) != fix["hash"]:
                return {}
        return {
            "published": True,
            "remote_id": digest(url),
            "upstream": info["upstream"],
            "commit_url": publish.commit_link(url, commit),
        }
    except folders.UNAVAILABLE:
        return {}


def commit_uri(app, key, fix_id):
    fix = next((f for f in history(app, key) if f["id"] == fix_id), {})
    require(
        fix
        and re.fullmatch(
            r"https://(?:github\.com/[\w.-]+/[\w.-]+|gitlab\.com/(?:[\w.-]+/)+[\w.-]+/-)/commit/[0-9a-f]{40,64}",
            fix.get("commit_url", ""),
            re.ASCII,
        ),
        "No published commit link is available.",
    )
    return fix["commit_url"]


def installed(app, plan, action, content, **extra):
    path = plan.target.path(plan.text)
    return record(
        app,
        plan.key,
        plan.version,
        path,
        content,
        action,
        scope=plan.target.scope,
        library=plan.target.library,
        draft=digest(plan.text),
        **extra,
    )


def detect_skill(app, card, text, targets):
    # Backfill installations made before receipts existed, or made outside Obo.
    candidates = []
    for target in targets:
        path = target.path(text)
        try:
            with directory(path.parent) as fd:
                current = skills.contents(fd)[0]
            if current != text and not (
                target.scope == "shared" and drafts.combine(current, text) == current
            ):
                continue
            details = git_details(target.repo, path, current)
            candidates.append((target, current, details))
        except folders.UNAVAILABLE:
            continue
    if not candidates:
        return None
    target, current, details = max(candidates, key=lambda item: bool(item[2].get("commit")))
    return record(
        app,
        card["id"],
        card["version"],
        target.path(text),
        current,
        "Detected in Git" if details else "Detected on disk",
        scope=target.scope,
        library=target.library,
        draft=digest(text),
        **details,
    )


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
        **git_details(folders.checkout(path.parent), path, r["after"]),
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


def present(app, key, fix, text, targets):
    if fix.get("review"):
        review = app.get(fix["review"])
        statuses = ("accepted", "proposed") if fix["external"] else ("applied",)
        current = (
            review["status"] in statuses
            and digest(review["after"].encode()) == fix["hash"]
            and matches_review(app, review)
        )
        if current and not fix.get("commit"):
            path = Path(fix["path"])
            details = git_details(folders.checkout(path.parent), path, review["after"])
            if details:
                fix.update(details)
                save(app, key, fix)
        return current
    if not text or digest(text) != fix["draft"]:
        return False
    for target in targets:
        if (target.scope, target.library) != (fix["scope"], fix["library"]):
            continue
        path = target.path(text)
        if str(path) != fix["path"]:
            return False
        try:
            with directory(path.parent) as fd:
                content = skills.contents(fd)[0]
            if digest(content.encode()) != fix["hash"]:
                return False
            if not fix.get("commit") and target.repo:
                details = git_details(target.repo, path, content)
                if details:
                    fix.update(details)
                    save(app, key, fix)
            if fix.get("commit"):
                root = target.repo
                if not root or str(root) != fix["repository"] or not path.is_relative_to(root):
                    return False
                return (
                    skills.git(
                        root,
                        "cat-file",
                        "blob",
                        "HEAD:" + str(path.relative_to(root)),
                        optional=True,
                    )
                    == content.encode()
                )
            return True
        except folders.UNAVAILABLE:
            return False
    return False


def reconcile(app, cards):
    targets = None
    for card in cards:
        if card["bucket"] in ("dismissed", "earlier"):
            continue
        key = card["id"]
        report = discovery.assessment(app.db, app.config, key) or {}
        draft = drafts.saved(app.db, app.config, key, report)
        text = draft["skill_draft"] if draft else None
        if text and targets is None:
            targets = list(drafts.targets(app.db, app.home, app.config))
        records = history(app, key)
        fix = records[0] if records else None
        if not fix and report.get("version") == card["version"]:
            fix = detect_skill(app, card, text, targets) if text else detect_patch(app, card)
        if not fix:
            continue
        if fix["version"] != card["version"]:
            if card["bucket"] != "inbox":
                card.update(
                    bucket="verify", reason="New evidence needs a fresh check.", action=None
                )
            continue
        if not present(app, key, fix, text, targets):
            if not fix.get("missing"):
                with app.db:
                    app.db.execute(
                        """UPDATE discovery_decisions SET resolved=0,
                        previous_action=coalesce(action,previous_action), action=NULL
                        WHERE project=? AND source=? AND pattern=? AND version=?""",
                        (app.config["project"], app.config["source"], key, card["version"]),
                    )
                save(app, key, {**fix, "missing": True})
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
        if fix.get("commit"):
            synced = publication(fix)
            updated = {**fix, "published": False, **synced}
            if updated != fix:
                fix = save(app, key, updated)
            if (
                synced
                and not fix.get("partial")
                and not fix.get("reopened")
                and not fix.get("tested")
                and not fix.get("auto_resolved")
                and fix["outcome"] == "untested"
                and report.get("version") == card["version"]
            ):
                saved = discovery.decision(app.db, app.config, key)
                if not saved or not saved["recurrence"]:
                    app._save_decision(key, card["version"], True, None, None, automatic=True)
                    fix = save(app, key, {**fix, "auto_resolved": stamp()})
                    card["bucket"] = "resolved"
        card["fix"] = fix
        card["action"] = None
        if fix["outcome"] == "recurred":
            card.update(bucket="verify", reason="The problem recurred. Review the fix again.")
        elif fix["outcome"] == "worked" and card["bucket"] == "resolved":
            card["reason"] = "Verified against the current fix."
        elif fix.get("auto_resolved") and not fix.get("tested"):
            if fix.get("published") and card["bucket"] == "resolved":
                card["reason"] = (
                    "The reviewed change matches the checkout and the last synced upstream."
                )
            else:
                card.update(
                    bucket="verify",
                    reason="The published change could no longer be verified. Check the branch and sync status.",
                )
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
    app._save_decision(key, card["version"], outcome == "worked", None, None)
    save(app, key, {**fix, "outcome": outcome, "note": note.strip(), "ref": ref, "tested": stamp()})

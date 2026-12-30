"""Integrate: save supported Discovery changes so later studies start from them.

This is the last stage of Self-Improvement. With **Compare and adopt supported changes**
the operator delegates adoption once, and Obo saves each supported change itself. With
**Compare with model** Obo offers the same change and the operator adopts it here. Both
paths use the same checks and save the change the same way.

There is no probation and no automatic restore. Requests after an adoption are Diagnose
evidence like any other: a live problem becomes an objective, and Self-Improvement tests
a fix, which can be the earlier value. The operator can restore any adopted change.

MUTABLE is the complete surface Self-Improvement can change. The planner, the practice
case writer and check, the problem review, scoring, held-out suites and these rules are
outside it, so they always run as installed.
"""

import json

from . import (
    automatic,
    comparison,
    followup,
    guidance,
    integrity,
    journal,
    outcomes,
    self_improvement,
)
from . import discovery_harness as harness
from .common import Problem, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS adoptions(
 id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, source TEXT, study INTEGER,
 state TEXT, created TEXT, updated TEXT, data TEXT);
CREATE INDEX IF NOT EXISTS adoption_scope ON adoptions(project,source,id);
-- Batch and discussion trials from earlier versions. Kept for History and deletion.
CREATE TABLE IF NOT EXISTS discovery_pilots(
 id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, source TEXT, scope TEXT,
 state TEXT, created TEXT, updated TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS discussion_trials(
 study INTEGER PRIMARY KEY, project TEXT, source TEXT, scope TEXT, created TEXT,
 baseline TEXT, state TEXT, reason TEXT, updated TEXT);
"""
# Configuration keys an adoption may change, and what each may hold.
MUTABLE = {
    "discovery": tuple(harness.LIMITS),  # Bounded settings within their declared ranges.
    "guidance": harness.OPERATIONS,  # Edits to text that reaches one of these alone.
}
# Prompts that decide what changes. Nothing they include may be editable.
FIXED = (
    guidance.EXPERIMENT,
    guidance.PRACTICE,
    guidance.PRACTICE_CHECK,
    guidance.PROBLEM_REVIEW,
    guidance.AUDIT,
)
EDITS = 4  # Adopted guidance edits one configuration can hold.
BASELINE = 20  # Earlier requests that set the time and token reference.
# Earlier versions kept a change on probation, then marked it kept or replaced.
IN_EFFECT = ("adopted", "probation", "kept", "replaced")
LABELS = {
    "adopted": "adopted",
    "blocked": "not adopted",
    "restored": "restored",
    "probation": "adopted",
    "kept": "kept",
    "reverted": "reverted",
    "replaced": "configuration changed",
}


def enabled(cfg):
    return automatic.adopts(cfg.get("schedule") or {})


def applies(profile):
    """False when saved guidance edits no longer match the installed text."""
    if not profile.get("guidance"):
        return True
    try:
        harness.sources(profile)
    except Problem:
        return False
    return True


def editable():
    """Every file an adopted guidance edit may change."""
    return {name for job in MUTABLE["guidance"] for name in harness.editable(job)}


def within(cfg, candidate):
    """Problems that put a candidate outside the mutable surface. Empty when it fits."""
    problems = []
    for key in (cfg.keys() | candidate.keys()) - MUTABLE.keys():
        if cfg.get(key) != candidate.get(key):
            problems.append(f"{key} is not a Discovery setting or guidance edit.")
    try:
        harness.validate(harness.effective(candidate))
    except Problem as exc:
        problems.append(str(exc))
    allowed = editable()
    for edit in harness.adopted(candidate):
        if edit.get("file") not in allowed:
            problems.append(f"{edit.get('file')} reaches more than one Discovery operation.")
    return problems


def contracts(candidate):
    """Asset integrity's request checks on every Discovery operation, with the edits applied."""
    if not harness.adopted(candidate):
        return []
    try:
        sources = harness.sources(candidate)
    except Problem as exc:
        return [str(exc)]
    return integrity.contract_failures(sources, harness.PROMPTS.values())


def _rows(db, cfg, states=None, limit=None):
    query = "SELECT id,study,state,created,updated,data FROM adoptions WHERE project=? AND source=?"
    params = list(outcomes.location(cfg))
    if states:
        query += f" AND state IN ({','.join('?' * len(states))})"
        params += list(states)
    query += " ORDER BY id DESC"
    if limit:
        query += f" LIMIT {int(limit)}"
    return [{**dict(r), "data": json.loads(r["data"])} for r in db.execute(query, params)]


def _transition(db, cfg, row, state, reason, stamp):
    row["data"]["events"].append({"state": state, "reason": reason, "created": stamp})
    row.update(state=state, updated=stamp)
    db.execute(
        "UPDATE adoptions SET state=?,updated=?,data=? WHERE id=?",
        (state, stamp, json.dumps(row["data"]), row["id"]),
    )
    journal.record(
        db,
        cfg,
        stamp,
        "rollout",
        f"{row['data']['title']} · {LABELS[state]}",
        {"adoption": row["id"], "study": row["study"], "reason": reason},
    )


def _boundary(db):
    return db.execute("SELECT coalesce(max(id),0) FROM discovery_executions").fetchone()[0]


def _requests(db, cfg, scope, job, *, after=None, upto=None):
    if after is not None:
        condition, order, bound = "id>?", "", after
    else:
        condition, order, bound = "id<=?", f" ORDER BY id DESC LIMIT {BASELINE}", upto
    return db.execute(
        f"""SELECT {followup.COLUMNS} FROM discovery_executions
            WHERE project=? AND source=? AND scope=? AND operation=? AND release IS NULL
            AND state!='running' AND {condition}{order}""",
        (*outcomes.location(cfg), scope, job, bound),
    ).fetchall()


def evidence(db, cfg, data):
    """Live requests of the changed operation before and since the adoption."""
    return {
        "job": data["job"],
        "baseline": followup.measure(
            _requests(db, cfg, data["before"], data["job"], upto=data["boundary"])
        ),
        "live": followup.measure(
            _requests(db, cfg, data["after"], data["job"], after=data["boundary"])
        ),
    }


def undo(cfg, data):
    """The current configuration without this change. Later changes to other values stay."""
    restored = dict(cfg)
    settings = dict(harness.effective(cfg))
    for field, (old, new) in data["changes"].items():
        if settings[field] == new:
            settings[field] = old
    settings = harness.validate(settings)
    if settings == harness.DEFAULTS:
        restored.pop("discovery", None)
    else:
        restored["discovery"] = settings
    edits = harness.adopted(cfg)
    if data.get("edit") in edits:
        # Later edits were tested on top of this one, so they go too.
        edits = edits[: edits.index(data["edit"])]
    if edits:
        restored["guidance"] = edits
    else:
        restored.pop("guidance", None)
    return restored


def candidates(db, cfg):
    """Supported studies of this exact configuration that no adoption has used."""
    used = {r[0] for r in db.execute("SELECT study FROM adoptions WHERE study IS NOT NULL")}
    edits = harness.adopted(cfg)
    for key, raw in db.execute(
        """SELECT id,data FROM improvement_studies WHERE project=? AND source=?
           AND state='supported' AND json_extract(data,'$.scope')=? ORDER BY id DESC""",
        (*outcomes.location(cfg), outcomes.identity(cfg)),
    ):
        data = json.loads(raw)
        if key in used or not data.get("settings"):
            continue
        if data.get("guidance") and len(edits) >= EDITS:
            continue
        candidate = self_improvement.candidate_config(cfg, data)
        if comparison.snapshot(candidate)["version"] == data["candidate"]:
            yield key, data, candidate


def _changes(cfg, candidate):
    before, after = harness.effective(cfg), harness.effective(candidate)
    return {k: [before[k], v] for k, v in after.items() if before[k] != v}


def _insert(app, study, state, data, stamp):
    db, cfg = app.db, app.config
    data["events"] = [{"state": state, "reason": data.pop("reason"), "created": stamp}]
    with db:
        key = db.execute(
            """INSERT INTO adoptions(project,source,study,state,created,updated,data)
               VALUES(?,?,?,?,?,?,?)""",
            (*outcomes.location(cfg), study, state, stamp, stamp, json.dumps(data)),
        ).lastrowid
        journal.record(
            db,
            cfg,
            stamp,
            "rollout",
            f"{data['title']} · {LABELS[state]}",
            {"adoption": key, "study": study, "reason": data["events"][0]["reason"]},
        )
    return key


def _activate(app, candidate, title, key, study):
    if candidate.get("discovery") == harness.DEFAULTS:
        candidate = {k: v for k, v in candidate.items() if k != "discovery"}
    app.adopt_configuration(candidate, title, {"adoption": key, "study": study})


def adopt(app, study, data, candidate, stamp, *, operator=False):
    """Save one supported change after the boundary and contract checks. True if saved."""
    cfg = app.config
    who = "You" if operator else "Self-Improvement"
    item = {
        "title": f"Study #{study} · {data['title']}",
        "job": data["job"],
        "goal": data["goal"],
        "changes": _changes(cfg, candidate),
        "edit": data.get("guidance"),
        "hypothesis": data.get("hypothesis"),
        "before": outcomes.identity(cfg),
        "after": outcomes.identity(candidate),
        "boundary": _boundary(app.db),
        "candidate": data["candidate"],
        "operator": operator,
    }
    if problems := within(cfg, candidate) + contracts(candidate):
        item["reason"] = "Not adopted. " + " ".join(problems)
        _insert(app, study, "blocked", item, stamp)
        return False
    item["reason"] = f"Study #{study} was supported. {who} adopted it."
    key = _insert(app, study, "adopted", item, stamp)
    _activate(app, candidate, f"{who} adopted study #{study}", key, study)
    return True


def approve(app, study, stamp):
    """The operator adopts an offered study. The checks are the same as for delegation."""
    found = next((c for c in candidates(app.db, app.config) if c[0] == study), None)
    require(found, "This study no longer matches the active configuration. Refresh Evolution.")
    assert found is not None
    require(adopt(app, *found, stamp, operator=True), "Obo could not adopt this change.")


def revert(app, row, reason, stamp):
    db, cfg = app.db, app.config
    restored = undo(cfg, row["data"])
    require(restored != cfg, "This change is no longer in effect.")
    removed = [e for e in harness.adopted(cfg) if e not in harness.adopted(restored)]
    with db:
        _transition(db, cfg, row, "restored", reason, stamp)
        for other in _rows(db, cfg, IN_EFFECT):
            if other["id"] != row["id"] and other["data"].get("edit") in removed:
                _transition(
                    db,
                    cfg,
                    other,
                    "restored",
                    f"Removed with the edit from {row['data']['title']}, which it was tested on.",
                    stamp,
                )
    title = f"You restored the configuration before {row['data']['title'].split(' · ')[0]}"
    _activate(app, restored, title, row["id"], row["study"])


def maintain(app, stamp):
    """Adopt one supported study of the active configuration when adoption is delegated.

    Returns True when the active configuration changed. Later cycles find studies of the
    new configuration, so each change is the starting point for the next.
    """
    if not app.config.get("project") or not enabled(app.config):
        return False
    before = app.config
    for found in candidates(app.db, app.config):
        if adopt(app, *found, stamp):
            break
    return app.config is not before


def restore(app, key, stamp):
    row = next((r for r in _rows(app.db, app.config, IN_EFFECT) if r["id"] == key), None)
    require(row, "Only an adopted change can be restored.")
    assert row is not None
    revert(app, row, "You restored the earlier configuration.", stamp)


def recent(db, cfg, job):
    """Adopted changes to one operation that are still in effect, with live results since."""
    items = []
    for row in _rows(db, cfg, IN_EFFECT, limit=10):
        data = row["data"]
        if data["job"] != job or undo(cfg, data) == cfg:
            continue
        live = evidence(db, cfg, data)["live"]
        items.append(
            {
                "study": row["study"],
                "changes": data["changes"],
                "edited_file": (data.get("edit") or {}).get("file"),
                "live_since": {
                    k: live[k]
                    for k in ("requests", "met", "missed", "unknown", "failed", "corrections")
                },
            }
        )
    return items[:3]


def retire_trials(db, stamp):
    """Close batch and discussion trials left by earlier versions. Their history stays."""
    reason = "Trials were retired. Self-Improvement adopts or offers supported changes directly."
    for key, project, source, raw in db.execute(
        """SELECT id,project,source,data FROM discovery_pilots
           WHERE state IN ('passed','trial','deployed')"""
    ).fetchall():
        data = json.loads(raw)
        data["events"].append({"state": "expired", "reason": reason, "created": stamp})
        db.execute(
            "UPDATE discovery_pilots SET state='expired',updated=?,data=? WHERE id=?",
            (stamp, json.dumps(data), key),
        )
        journal.record(
            db,
            {"project": project, "source": source},
            stamp,
            "rollout",
            "Batch trial · expired",
            {"trial": key, "reason": reason},
        )
    for study, project, source in db.execute(
        "SELECT study,project,source FROM discussion_trials WHERE state='trial'"
    ).fetchall():
        db.execute(
            "UPDATE discussion_trials SET state='expired',reason=?,updated=? WHERE study=?",
            (reason, stamp, study),
        )
        journal.record(
            db,
            {"project": project, "source": source},
            stamp,
            "rollout",
            "Discussion history · expired",
            {"study": study, "reason": reason},
        )


def panel(db, cfg):
    items = []
    for row in _rows(db, cfg, limit=10):
        data = row["data"]
        try:
            active = row["state"] in IN_EFFECT and undo(cfg, data) != cfg
        except Problem:
            active = False
        item = {
            "id": row["id"],
            "study": row["study"],
            "state": "adopted" if row["state"] == "probation" else row["state"],
            "created": row["created"],
            "updated": row["updated"],
            "title": data["title"],
            "job": data["job"],
            "changes": data["changes"],
            "settings": [
                {"label": harness.LIMITS[field][0], "before": old, "after": new}
                for field, (old, new) in data["changes"].items()
            ],
            "edit": data["edit"],
            "hypothesis": data["hypothesis"],
            "operator": data.get("operator", False),
            "reason": data["events"][-1]["reason"],
            "active": active,
        }
        if active:
            item["live"] = evidence(db, cfg, data)["live"]
        items.append(item)
    offers = []
    if not enabled(cfg):
        for key, data, candidate in candidates(db, cfg):
            changes = _changes(cfg, candidate)
            offers.append(
                {
                    "study": key,
                    "title": data["title"],
                    "job": data["job"],
                    "hypothesis": data.get("hypothesis"),
                    "settings": [
                        {"label": harness.LIMITS[field][0], "before": old, "after": new}
                        for field, (old, new) in changes.items()
                    ],
                    "edit": data.get("guidance"),
                }
            )
    return {"enabled": enabled(cfg), "items": items, "offers": offers}

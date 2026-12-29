"""A one-time, explicitly authorised discussion history trial for a supported study."""

import json
from datetime import datetime, timedelta

from . import automatic, comparison, followup, improvements, journal, outcomes, self_improvement
from . import discovery_harness as harness
from .common import digest, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS discussion_trials(
 study INTEGER PRIMARY KEY, project TEXT, source TEXT, scope TEXT, created TEXT,
 baseline TEXT, state TEXT, reason TEXT, updated TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS active_discussion_trial
 ON discussion_trials(project) WHERE state='trial';
"""
WINDOW = timedelta(days=30)
CHANGED = "The approved configuration changed."
STALE = "Discussion trial or evidence changed. Refresh Evolution."


def candidate(cfg):
    return {**cfg, "discovery": {**harness.effective(cfg), "discussion_turns": 12}}


def scope(cfg):
    return digest([outcomes.identity(cfg), cfg["schedule"], self_improvement.POLICY])


def offer(db, cfg, usage):
    if not (
        usage
        and usage["current"] == 8
        and usage["candidate"] == 12
        and usage["affected"]
        and automatic.experiments(cfg["schedule"])
    ):
        return None
    row = db.execute(
        """SELECT id FROM improvement_studies
           WHERE project=? AND source=? AND state='supported'
           AND json_extract(data,'$.scope')=? AND json_extract(data,'$.candidate')=?
           AND json_extract(data,'$.suite') IN (?,?)
           AND json_extract(data,'$.field')='discussion_turns'
           AND json_extract(data,'$.validation.after.correct')=10
           AND NOT EXISTS (SELECT 1 FROM discussion_trials WHERE study=improvement_studies.id)
           AND NOT EXISTS (SELECT 1 FROM discussion_trials WHERE project=? AND state='trial')
           ORDER BY id DESC LIMIT 1""",
        (
            *outcomes.location(cfg),
            outcomes.identity(cfg),
            comparison.snapshot(candidate(cfg))["version"],
            self_improvement.POLICY,
            self_improvement.AUDIT_POLICY,
            cfg["project"],
        ),
    ).fetchone()
    return row[0] if row else None


def transition(db, row, stamp, phase, reason):
    with db:
        db.execute(
            "UPDATE discussion_trials SET state=?,reason=?,updated=? WHERE study=?",
            (phase, reason, stamp, row["study"]),
        )
        journal.record(
            db,
            row,
            stamp,
            "rollout",
            "Discussion history · " + phase,
            {"study": row["study"], "reason": reason},
        )


def decide(db, cfg, stamp, study, enable):
    require(type(study) is int and type(enable) is bool, STALE)
    active = maintain(db, cfg, stamp)
    if not enable:
        require(active == study, STALE)
        transition(db, {**cfg, "study": study}, stamp, "reverted", "You stopped the trial.")
        return
    require(offer(db, cfg, improvements.discussion_usage(db, cfg, stamp)) == study, STALE)
    _, sample = improvements.discussion_sample(db, cfg, stamp, 8, 12)
    ids = [key for key, extra, _ in sample if extra]
    with db:
        db.execute(
            """INSERT INTO discussion_trials VALUES(?,?,?,?,?,?,'trial','',?)""",
            (study, *outcomes.location(cfg), scope(cfg), stamp, json.dumps(ids), stamp),
        )
        journal.record(
            db,
            cfg,
            stamp,
            "rollout",
            "Discussion history · trial",
            {"study": study, "reason": "You approved up to ten longer requests in 30 days."},
        )


def comparison_data(db, row):
    baseline = db.execute(
        f"""SELECT {followup.COLUMNS} FROM discovery_executions
            WHERE id IN (SELECT value FROM json_each(?))""",
        (row["baseline"],),
    ).fetchall()
    live = db.execute(
        f"""SELECT {followup.COLUMNS} FROM discovery_executions
            WHERE operation='discussion' AND release=? AND state!='running' ORDER BY id""",
        (row["study"],),
    ).fetchall()
    return {
        "key": f"discussion-{row['study']}",
        "study": row["study"],
        "title": f"Discussion trial · Study #{row['study']} · 8 → 12 turns",
        "created": row["created"],
        "expires": (datetime.fromisoformat(row["created"]) + WINDOW).isoformat(),
        "phase": row["state"],
        "job": "discussion",
        "baseline": followup.measure(baseline),
        "live": followup.measure(live),
        "ratings": [
            {"id": r["id"], "turns": limit, "verdict": r["verdict"] or "unknown"}
            for limit, rows in ((8, baseline), (12, live))
            for r in rows
            if r["state"] == "complete"
        ],
    }


def maintain(db, cfg, stamp):
    row = db.execute(
        "SELECT * FROM discussion_trials WHERE project=? AND state='trial'", (cfg["project"],)
    ).fetchone()
    if not row:
        return None
    if row["scope"] != scope(cfg):
        transition(db, row, stamp, "expired", CHANGED)
        return None
    check = comparison_data(db, row)
    if reason := followup.regression(check):
        transition(db, row, stamp, "reverted", reason)
    elif check["live"]["requests"] >= 10:
        transition(db, row, stamp, "complete", "Ten longer requests used.")
    elif stamp >= check["expires"]:
        transition(db, row, stamp, "expired", "The 30-day trial ended.")
    else:
        return row["study"]
    return None


def recommendation(check, row, cfg):
    phase = check["phase"]
    if phase == "reverted":
        return "Reverted", row["reason"]
    if row["scope"] != scope(cfg) or row["reason"] == CHANGED:
        return "Inactive", CHANGED
    if phase == "trial":
        return "Observing", "Rate the affected requests. The saved limit remains eight turns."
    if reason := followup.regression(check):
        return "Keep eight turns", reason
    if any(
        side[key] is None
        for side in (check["baseline"], check["live"])
        for key in ("tokens", "seconds")
    ):
        return "Inconclusive", "Keep eight turns. Time or token measurements are missing."
    if followup.higher_goal_rate(check):
        return "Consider adoption", (
            "All longer requests met their goals and at least one earlier request missed. "
            "Workloads can differ. Review twelve turns before adopting."
        )
    return "Inconclusive", (
        "Keep eight turns. A gain needs at least three fully rated requests on each side "
        "and a missed goal at eight turns."
    )


def checks(db, cfg, stamp):
    maintain(db, cfg, stamp)
    since = (datetime.fromisoformat(stamp) - timedelta(days=30)).isoformat()
    for row in db.execute(
        """SELECT * FROM discussion_trials WHERE project=? AND source=?
           AND (state='trial' OR updated>=?) ORDER BY created DESC, study DESC""",
        (*outcomes.location(cfg), since),
    ):
        check = comparison_data(db, row)
        check["status"], check["action"] = recommendation(check, row, cfg)
        if check["status"] == "Consider adoption":
            check["suggested"] = candidate(cfg)["discovery"]
        yield check

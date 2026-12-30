"""A bounded, reversible override for scheduled Discovery scans only."""

import json
from datetime import datetime, timedelta
from statistics import median

from . import assurance, comparison, discovery, journal, outcomes
from . import discovery_harness as harness
from .common import digest, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS discovery_pilots(
 id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, source TEXT, scope TEXT,
 state TEXT, created TEXT, updated TEXT, data TEXT);
CREATE INDEX IF NOT EXISTS pilot_scope ON discovery_pilots(project,id);
"""
ACTIVE = ("trial", "deployed")
POLICY = "scheduled-batch-v1"
STALE = "Discovery settings or evidence changed. Refresh Evolution."


def scope(cfg):
    return digest([outcomes.identity(cfg), cfg.get("schedule"), assurance.SUITE, POLICY])


def candidate(cfg, limit=None):
    size = discovery.batch_size(cfg)
    require(6 <= size < 24, "This pilot supports batch limits from 6 to 23.")
    maximum = min(24, 2 * size)
    if limit is None:
        limit = maximum
    require(type(limit) is int and max(12, size + 1) <= limit <= maximum, STALE)
    values = harness.validate({**harness.effective(cfg), "scan_batch": limit})
    return {**cfg, "discovery": values}


def proposal(db, cfg, now, limit=None):
    size = discovery.batch_size(cfg)
    if not cfg["connection"] or not 6 <= size < 24:
        return None
    # Use only comparable, successful requests at the exact configured limit.
    rows = db.execute(
        """SELECT id, seconds, json_extract(data,'$.overflow') AS overflow
           FROM discovery_executions WHERE scope=? AND operation='scan' AND state='complete'
           AND release IS NULL AND units=? AND started>=? ORDER BY id DESC LIMIT 20""",
        (
            outcomes.identity(cfg),
            size,
            (datetime.fromisoformat(now) - timedelta(days=30)).isoformat(),
        ),
    ).fetchall()
    if len(rows) < 2 or not any(r["overflow"] for r in rows):
        return None
    proposed = candidate(cfg, limit)
    limit = discovery.batch_size(proposed)
    return {
        "signature": digest([scope(cfg), [r["id"] for r in rows]]),
        "base": size,
        "size": limit,
        "samples": len(rows),
        "splits": sum(r["overflow"] for r in rows),
        "seconds": median(r["seconds"] for r in rows) / size,
        "requests": assurance.requests(size, limit),
        "baseline": comparison.snapshot(cfg)["version"],
        "candidate": comparison.snapshot(proposed)["version"],
        "model": cfg["connection"]["model"],
        "policy": POLICY,
        "executions": [r["id"] for r in rows],
    }


def history(db, cfg):
    return [
        {**dict(row), "data": json.loads(row["data"])}
        for row in db.execute(
            """SELECT id,project,source,scope,state,created,updated,data FROM discovery_pilots
               WHERE project=? AND source=? ORDER BY id DESC LIMIT 10""",
            outcomes.location(cfg),
        )
    ]


def transition(db, item, state, reason, now):
    item["data"]["events"].append({"state": state, "reason": reason, "created": now})
    item.update(state=state, updated=now)
    with db:
        journal.record(
            db,
            item,
            now,
            "rollout",
            "Batch trial · " + state,
            {"trial": item["id"], "reason": reason, "candidate": item["data"]["candidate"]},
        )
        db.execute(
            "UPDATE discovery_pilots SET state=?,updated=?,data=? WHERE id=?",
            (state, now, json.dumps(item["data"]), item["id"]),
        )


def store(db, cfg, plan, report, now):
    state = "blocked" if report["failures"] else "passed"
    reason = " ".join(report["failures"]) or "All four replays passed."
    data = {**plan, **report, "events": [{"state": state, "reason": reason, "created": now}]}
    db.execute(
        "UPDATE discovery_pilots SET state='superseded' WHERE project=? AND source=? AND state='passed'",
        outcomes.location(cfg),
    )
    key = db.execute(
        """INSERT INTO discovery_pilots(project,source,scope,state,created,updated,data)
               VALUES(?,?,?,?,?,?,?)""",
        (*outcomes.location(cfg), scope(cfg), state, now, now, json.dumps(data)),
    ).lastrowid
    return key, state, reason


def save(db, cfg, plan, report, now):
    with db:
        key, state, reason = store(db, cfg, plan, report, now)
        runs = [r[side] for r in report["trials"] for side in ("baseline", "candidate")]
        journal.record(
            db,
            cfg,
            now,
            "experiment",
            "Batch comparison · " + state,
            {
                "goal": "cost",
                "model": plan["model"],
                "trial": key,
                "suite": report["suite"],
                "baseline": plan["baseline"],
                "candidate": plan["candidate"],
                "reason": reason,
                "requests": plan["requests"],
                "seconds": sum(r["seconds"] for r in runs),
                "tokens": sum(r["tokens"] for r in runs)
                if all(r["tokens"] is not None for r in runs)
                else None,
                "failed": bool(report["failures"]),
            },
        )


def maintain(db, cfg, now):
    # A project changing history folders must not silently reactivate an old grant.
    for row in db.execute(
        """SELECT * FROM discovery_pilots WHERE project=? AND state IN ('trial','deployed','passed')""",
        (cfg["project"],),
    ).fetchall():
        item = {**dict(row), "data": json.loads(row["data"])}
        if row["scope"] != scope(cfg):
            transition(db, item, "expired", "The approved configuration changed.", now)
        elif datetime.fromisoformat(now) - datetime.fromisoformat(row["created"]) >= timedelta(
            days=30
        ):
            transition(db, item, "expired", "The 30-day evaluation window ended.", now)
        elif row["state"] in ACTIVE:
            monitor(db, item, now)


def monitor(db, item, now):
    rows = db.execute(
        """SELECT id,state,seconds,units,json_extract(data,'$.verdict') AS verdict
           FROM discovery_executions WHERE operation='scan' AND release=? ORDER BY id""",
        (item["id"],),
    ).fetchall()
    plan = item["data"]
    for row in rows:
        if row["verdict"] == "missed":
            transition(db, item, "reverted", f"Request #{row['id']} missed its goal.", now)
            return
        if row["state"] in ("failed", "interrupted"):
            transition(db, item, "reverted", "A scheduled request failed or was interrupted.", now)
            return
        if (
            row["state"] == "complete"
            and row["units"] > plan["base"]
            and row["seconds"] > max(1, 1.5 * plan["seconds"] * row["units"])
        ):
            transition(db, item, "reverted", "Time per exchange exceeded the live limit.", now)
            return
    if (
        item["state"] == "trial"
        and sum(r["state"] == "complete" and r["units"] > plan["base"] for r in rows) >= 3
    ):
        transition(
            db, item, "deployed", "Three larger batches completed within the live limit.", now
        )


def current(db, cfg, now):
    maintain(db, cfg, now)
    items = history(db, cfg)
    return items[0] if items else None


def decide(db, cfg, key, enable, now, *, delegated=False):
    item = current(db, cfg, now)
    require(item and type(key) is int and item["id"] == key and type(enable) is bool, STALE)
    if enable:
        require(
            cfg["schedule"]["mode"] == "automatic"
            and item["state"] == "passed"
            and item["scope"] == scope(cfg)
            and not item["data"]["failures"]
            and proposal(db, cfg, now) is not None
            and item["data"]["candidate"]
            == comparison.snapshot(candidate(cfg, item["data"]["size"]))["version"]
            and (not delegated or cfg["schedule"].get("experiments") == "trial"),
            STALE,
        )
        reason = (
            "Self-Improvement started a delegated trial."
            if delegated
            else "User delegated the next three larger batches."
        )
        transition(db, item, "trial", reason, now)
    else:
        require(item["state"] in ACTIVE, STALE)
        transition(db, item, "reverted", "User restored the original batch limit.", now)


def panel(db, cfg, now):
    maintain(db, cfg, now)
    items = history(db, cfg)
    for item in items:
        item["live"] = dict(
            db.execute(
                """SELECT count(*) AS requests, coalesce(sum(units),0) AS exchanges,sum(seconds) AS seconds,
                      count(*) FILTER (WHERE units>?) AS larger
               FROM discovery_executions WHERE operation='scan' AND release=? AND state='complete'""",
                (item["data"]["base"], item["id"]),
            ).fetchone()
        )
    return {"history": items, "proposal": proposal(db, cfg, now)}

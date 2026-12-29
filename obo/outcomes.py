"""Local Discovery execution and decision records. Never store request bodies here."""

import json
import time
from contextlib import contextmanager
from datetime import datetime, timedelta

from . import comparison, composition, contracts, discovery, guidance
from . import discovery_harness as harness
from .common import MeteredReply, digest, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS discovery_executions(
 id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, source TEXT, scope TEXT, started TEXT,
 operation TEXT, state TEXT, seconds REAL, units INTEGER, release INTEGER, data TEXT);
CREATE INDEX IF NOT EXISTS execution_scope ON discovery_executions(project,source,id);
CREATE INDEX IF NOT EXISTS release_requests ON discovery_executions(release,id);
CREATE INDEX IF NOT EXISTS baseline_requests ON discovery_executions(scope,operation,id);
UPDATE discovery_executions SET state='interrupted' WHERE state='running';
CREATE TABLE IF NOT EXISTS discovery_actions(
 id INTEGER PRIMARY KEY, project TEXT, source TEXT, created TEXT, action TEXT, pattern TEXT,
 execution INTEGER);
CREATE INDEX IF NOT EXISTS action_execution ON discovery_actions(execution,action);
CREATE INDEX IF NOT EXISTS action_scope ON discovery_actions(project,source,created);
"""


def location(cfg):
    return cfg["project"], cfg["source"]


def identity(cfg):
    return digest([location(cfg), cfg["worktrees"], cfg["connection"], comparison.snapshot(cfg)])


class Execution(dict[str, object]):
    # Only the mapping is persisted. Keep the validated reply transient.
    reply = None


@contextmanager
def execution(
    db,
    cfg,
    started,
    operation,
    data,
    units,
    *,
    pattern=None,
    automatic=False,
    release=None,
    overflow=False,
    sampler=None,
):
    """One real request through validation and persistence, including rejected replies."""
    snapshot = comparison.snapshot(cfg)
    context = json.loads(data["messages"][1]["content"])
    prompt = data["messages"][0]["content"]
    template = harness.PROMPTS[operation]
    components = next(
        (
            {section["id"]: section["version"] for section in variant["sections"]}
            for variant in composition.variants(guidance.SOURCES, template)
            if variant["rendered"] == prompt
        ),
        {},
    )
    record = Execution(
        {
            "version": snapshot["version"],
            "dependencies": snapshot["dependencies"],
            "settings": snapshot["settings"],
            "prompt": digest(prompt.encode()),
            "components": components,
            "contract": digest(contracts.FORMATS[template].encode()),
            "input": digest(context),
            "assets": digest(context["current_assets"]) if context.get("current_assets") else None,
            "model": cfg["connection"]["model"],
            "provider": discovery.run_provider(cfg),
            "automatic": automatic,
            "overflow": overflow,
            "patterns": [pattern] if pattern else [],
        }
    )
    with db:
        key = db.execute(
            """INSERT INTO discovery_executions
               (project,source,scope,started,operation,state,units,release,data)
               VALUES(?,?,?,?,?,'running',?,?,?)""",
            (*location(cfg), identity(cfg), started, operation, units, release, json.dumps(record)),
        ).lastrowid
    begin = time.monotonic()
    state = "failed"
    try:
        yield record
        if sampler and cfg.get("schedule", {}).get("audit") and operation != "scan":
            record["refs"] = [item["id"] for item in context["examples"]]
        state = "complete"
    finally:
        elapsed = time.monotonic() - begin
        with db:
            db.execute(
                "UPDATE discovery_executions SET state=?,seconds=?,data=? WHERE id=?",
                (state, elapsed, json.dumps(record), key),
            )
    if sampler and cfg.get("schedule", {}).get("audit") and record.reply is not None:
        sampler.capture(cfg, key, operation, context, record.reply)


def result(record, reply, outcome, patterns=None):
    record.reply = reply
    record["result"] = outcome
    if patterns is not None:
        record["patterns"] = list(patterns)
    if isinstance(reply, MeteredReply):
        record["tokens"] = reply.inputs + reply.outputs


def action(app, created, name, pattern):
    # A link means the last request involving this finding, not causal credit.
    with app.db:
        app.db.execute(
            """INSERT INTO discovery_actions(project,source,created,action,pattern,execution)
               VALUES(?,?,?,?,?,(SELECT id FROM discovery_executions
               WHERE project=? AND source=? AND state='complete' AND EXISTS
               (SELECT 1 FROM json_each(data,'$.patterns') WHERE value=?)
               ORDER BY id DESC LIMIT 1))""",
            (*location(app.config), created, name, pattern, *location(app.config), pattern),
        )


def rate(db, cfg, created, key, verdict):
    require(type(key) is int and verdict in ("met", "missed", "unknown"), "Choose a task outcome.")
    with db:
        row = db.execute(
            """SELECT data FROM discovery_executions WHERE id=? AND project=? AND source=?
               AND state='complete'""",
            (key, *location(cfg)),
        ).fetchone()
        require(row, "Request no longer available.")
        data = json.loads(row["data"])
        if data.get("verdict", "unknown") == verdict:
            return
        data["verdict"] = verdict
        db.execute("UPDATE discovery_executions SET data=? WHERE id=?", (json.dumps(data), key))
        db.execute(
            """INSERT INTO discovery_actions(project,source,created,action,execution)
               VALUES(?,?,?,?,?)""",
            (*location(cfg), created, "Goal " + verdict, key),
        )


def period(db, cfg, start, end):
    args = (*location(cfg), start.isoformat(), end.isoformat())
    rows = db.execute(
        """SELECT operation,count(*) AS attempts,sum(state='complete') AS completed,
                  sum(state IN ('failed','interrupted')) AS failed,sum(seconds) AS seconds,
                  count(*) FILTER (WHERE json_extract(data,'$.verdict')='met') AS met,
                  count(*) FILTER (WHERE json_extract(data,'$.verdict')='missed') AS missed,
                  sum(CASE WHEN state='complete' THEN units ELSE 0 END) AS units
           FROM discovery_executions WHERE project=? AND source=? AND started>=? AND started<?
           GROUP BY operation ORDER BY seconds DESC""",
        args,
    )
    operations = [dict(row) for row in rows]
    actions = dict(
        db.execute(
            """SELECT action,count(*) FROM discovery_actions
           WHERE project=? AND source=? AND created>=? AND created<? GROUP BY action""",
            args,
        )
    )
    return {"operations": operations, "actions": actions}


def dashboard(app, now):
    db, cfg = app.db, app.config
    cards = app.discoveries()
    _, pending, scanned, _ = discovery.pending(db, cfg, 0)
    tomorrow = datetime.fromisoformat(now).date() + timedelta(days=1)
    week = tomorrow - timedelta(days=7)
    executions = [
        {**dict(row), "data": json.loads(row["data"])}
        for row in db.execute(
            """SELECT id,started,operation,units,seconds,state,release,data FROM discovery_executions
               WHERE project=? AND source=? ORDER BY id DESC LIMIT 30""",
            location(cfg),
        )
    ]
    return {
        "current": period(db, cfg, week, tomorrow),
        "previous": period(db, cfg, week - timedelta(days=7), week),
        "executions": executions,
        "decisions": [
            dict(row)
            for row in db.execute(
                """SELECT created,action,pattern,execution FROM discovery_actions
               WHERE project=? AND source=? ORDER BY id DESC LIMIT 30""",
                location(cfg),
            )
        ],
        "scanned": scanned,
        "pending": len(pending),
        "findings": [
            {k: c[k] for k in ("id", "title", "bucket", "reason")}
            | {"outcome": (c.get("fix") or {}).get("outcome")}
            for c in cards
        ],
    }

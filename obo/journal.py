"""Append-only, project-local observations. Callers own the transaction."""

import json

SCHEMA = """
CREATE TABLE IF NOT EXISTS evolution_events(
 id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, source TEXT, created TEXT,
 kind TEXT, title TEXT, data TEXT);
CREATE INDEX IF NOT EXISTS evolution_scope ON evolution_events(project,source,kind,id);
"""


def record(db, cfg, stamp, kind, title, data):
    db.execute(
        """INSERT INTO evolution_events(project,source,created,kind,title,data)
           VALUES(?,?,?,?,?,?)""",
        (cfg["project"], cfg["source"], stamp, kind, title, json.dumps(data)),
    )


def latest(db, cfg, kind):
    row = db.execute(
        """SELECT id,created,data FROM evolution_events
           WHERE project=? AND source=? AND kind=? ORDER BY id DESC LIMIT 1""",
        (cfg["project"], cfg["source"], kind),
    ).fetchone()
    return (row[0], row[1], json.loads(row[2])) if row else (0, None, None)


def experiment(db, cfg, stamp, title, goal, runs, **details):
    requests = sum(r["requests"] for r in runs)
    seconds = sum(r["seconds"] for r in runs)
    tokens = None
    if all(r["metered"] == r["requests"] for r in runs):
        tokens = sum(r["inputs"] + r["outputs"] for r in runs)
    record(
        db,
        cfg,
        stamp,
        "experiment",
        title,
        {
            "goal": goal,
            "model": cfg["connection"]["model"],
            "requests": requests,
            "seconds": seconds,
            "tokens": tokens,
            **details,
        },
    )

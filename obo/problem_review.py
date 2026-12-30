"""Advisory problem identification from aggregate Discovery evidence."""

import json
from datetime import datetime, timedelta

from . import automatic, evaluation_watch, guidance, investigations, journal, model, outcomes
from .common import Problem, digest, require

PROMPT = guidance.text(guidance.PROBLEM_REVIEW)


def scan_gap(db, cfg, since):
    # Examine a single cohort, even if the installed version has since changed.
    rows = db.execute(
        """SELECT id,scope,units,state,release,json_extract(data,'$.verdict') AS verdict,
                  json_array_length(data,'$.patterns') AS findings
           FROM discovery_executions WHERE project=? AND source=? AND operation='scan'
           AND started>=? AND state!='running' ORDER BY id DESC LIMIT 3""",
        (*outcomes.location(cfg), since),
    ).fetchall()
    if len(rows) < 3 or any(
        r["scope"] != rows[0]["scope"]
        or r["release"] is not None
        or r["state"] != "complete"
        or r["verdict"] in ("met", "missed")
        or r["findings"] != 0
        for r in rows
    ):
        return
    units = sum(r["units"] for r in rows)
    ids = [r["id"] for r in rows]
    current = rows[0]["scope"] == outcomes.identity(cfg)
    yield {
        "key": "empty-scans",
        "goal": "quality",
        "title": "Check whether empty scans missed feedback",
        "examples": ids,
        "evidence": "The last three unrated scans ("
        + ", ".join(f"#{n}" for n in ids)
        + f") returned no findings across {units} exchanges."
        + ("" if current else " These scans used an earlier configuration."),
        "action": "Compare the exchanges with the scan results before rating them. Empty results can be correct.",
        "criteria": "Identify a missed correction or confirm there was no reusable feedback.",
        "diagnostics": {"unrated_empty_scans": 3, "exchanges": units, "current_config": current},
    }


def prepare(db, cfg, state):
    """Attach only matching reviews. Keep the observed plan independent of model output."""
    cutoff = datetime.fromisoformat(state["checked"]) - timedelta(days=7)
    for item in state["plan"]:
        if "diagnostics" not in item:
            continue
        key = item["key"]
        row = db.execute(
            """SELECT id,created,data FROM evolution_events WHERE project=? AND source=?
               AND kind='problem' AND json_extract(data,'$.key')=? ORDER BY id DESC LIMIT 1""",
            (*outcomes.location(cfg), key),
        ).fetchone()
        signature = digest(
            [
                PROMPT,
                outcomes.identity(cfg),
                key,
                item["diagnostics"],
                item.get("examples"),
                item.get("last_action"),
            ]
        )
        item["review_signature"] = signature
        if row:
            previous = json.loads(row["data"])
            if previous["signature"] == signature:
                item["review_id"] = row["id"]
                item["review"] = previous["review"]
                continue
            if datetime.fromisoformat(row["created"]) > cutoff:
                item["review_deferred"] = True
                continue
        if automatic.experiments(cfg["schedule"]):
            item["review_pending"] = True


def validate(reply):
    error = "Invalid problem review. Check the proposed fix and test."
    require(isinstance(reply, dict) and reply.keys() == {"problem", "cause", "fix", "check"}, error)
    require((reply["cause"] is None) == (reply["fix"] is None), error)
    for field, value in reply.items():
        if field in ("cause", "fix") and value is None:
            continue
        require(
            isinstance(value, str) and value.isprintable() and value.strip() and len(value) <= 400,
            error,
        )
    return reply


def run_one(app, state, send, now):
    cfg = app.config
    item = next((i for i in state["plan"] if i.get("review_pending")), None)
    if not item or not automatic.experiments(cfg["schedule"]):
        return
    context = {"priority": item["goal"], "observations": item["diagnostics"]}
    saved = []
    app.automatic_total = 1
    app.stop_scan.clear()
    try:
        replay = evaluation_watch.incremental(app, saved, send, now)
        review = validate(
            replay(cfg["connection"], model.request(cfg["connection"], context, PROMPT))
        )
        usage = saved[0]["usage"]
        with app.db:
            journal.record(
                app.db,
                cfg,
                now(),
                "problem",
                item["title"],
                {
                    "key": item["key"],
                    "goal": item["goal"],
                    "signature": item["review_signature"],
                    "evidence": item["evidence"],
                    "review": review,
                    "requests": 1,
                    "seconds": saved[0]["seconds"],
                    "tokens": sum(usage) if usage else None,
                    "model": cfg["connection"]["model"],
                },
            )
            review_id = app.db.execute("SELECT last_insert_rowid()").fetchone()[0]
            investigations.begin(app.db, cfg, item, review_id, now())
            automatic.pause(
                app.db,
                cfg["project"],
                "Stopped after this request." if app.stop_scan.is_set() else None,
            )
    except Problem as exc:
        raise Problem(f"Problem review paused. {exc}") from exc
    finally:
        app.active_scan = None

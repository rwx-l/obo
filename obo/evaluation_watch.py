"""Incremental replay of the installed Discovery operations on synthetic cases."""

import json
import time

from . import automatic, benchmark, comparison, discovery, guidance, journal, outcomes, subscription
from . import discovery_harness as harness
from .common import MeteredReply, Problem, digest, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS evaluation_watch(
 project TEXT, source TEXT, operation TEXT, scope TEXT, data TEXT,
 PRIMARY KEY(project, source, operation, scope));
"""
SETTINGS = {
    "scan": ("scan_batch", "scan_output_tokens", "previous_pattern_limit"),
    "assessment": ("assessment_min_examples", "assessment_max_examples"),
    "diagnosis": ("diagnosis_max_examples",),
    "discussion": ("discussion_turns",),
}


def targets(cfg):
    # Hash the expanded prompt so a shared instruction invalidates each consumer.
    # Changes to shared runner code or the setup can affect every operation.
    shared = digest([harness.IMPLEMENTATION, guidance.REQUESTS, discovery.current_obo()])
    settings = harness.effective(cfg)
    for job, keys in SETTINGS.items():
        components = {
            "prompt": harness.PROMPT_VERSIONS[job],
            "runner": shared,
            "settings": {key: settings[key] for key in keys},
        }
        yield job, components


def scope(cfg):
    return digest([cfg["connection"], comparison.SUITE])


def queue(db, cfg):
    if cfg.get("schedule", {}).get("evaluate"):
        # Reorder pending work only. Never change the cases, scorer or budget.
        plan = journal.latest(db, cfg, "plan")[2]
        ranks = {}
        if plan and plan["scope"] == outcomes.identity(cfg):
            for item in plan["items"].values():
                if item["enabled"] and "job" in item:
                    job = item["job"]
                    ranks[job] = min(item["rank"], ranks.get(job, item["rank"]))

        def priority(row):
            key, data = row
            return (not data["checkpoint"], ranks.get(key[2], float("inf")))

        yield from sorted(_records(db, cfg), key=priority)


def _records(db, cfg):
    if not cfg.get("connection"):
        return
    for job, components in targets(cfg):
        key = cfg["project"], cfg["source"], job, scope(cfg)
        row = db.execute(
            """SELECT data FROM evaluation_watch
               WHERE project=? AND source=? AND operation=? AND scope=?""",
            key,
        ).fetchone()
        stored = json.loads(row[0]) if row else {}
        version = digest(components)
        # Keep the last two completed runs separate from unfinished work. A
        # revert during a replay restores the original comparison immediately.
        latest = stored.get("latest")
        data = {
            "version": version,
            "components": components,
            "latest": latest,
            "prior": stored.get("prior"),
            "checkpoint": stored["checkpoint"] if stored.get("version") == version else [],
        }
        yield key, data


def current(data):
    return data["latest"] and data["latest"]["version"] == data["version"]


def total(cfg, job):
    if job == "scan":
        return sum(map(len, benchmark.replay_batches(cfg)))
    return 2 * len(comparison.CASES)


def results(db, cfg):
    rows = []
    for key, data in _records(db, cfg):
        job = key[2]
        result = data["latest"] if current(data) else None
        previous = data["prior"] if result else data["latest"]
        changes = [
            k for k, v in data["components"].items() if previous and previous["components"][k] != v
        ]
        rows.append(
            {
                "job": job,
                "version": data["version"],
                "changes": changes,
                "previous": previous,
                "result": result,
                "done": result["requests"] if result else len(data["checkpoint"]),
                "total": total(cfg, job),
            }
        )
    return rows


def panel(db, cfg):
    if not cfg.get("schedule", {}).get("evaluate"):
        return None
    rows = results(db, cfg)
    if not rows:
        return None
    return {
        "model": cfg["connection"]["model"],
        "provider": discovery.run_provider(cfg),
        "suite": comparison.SUITE,
        "rows": rows,
    }


class NextCheck(Exception):
    """The operation needs another request on a later scheduler tick."""


def incremental(app, saved, send, now, *, offset=0):
    """Replay validated checkpoints and reserve at most one new request per tick."""
    cfg = app.config
    completed = len(saved)
    index = 0

    def replay(settings, request):
        # Rebuild matching hints and validate each response with the normal scorer.
        # Only one new synthetic request can leave the process per scheduler check.
        nonlocal index
        if index < completed:
            item = saved[index]
            index += 1
            require(item["input"] == digest(request), "Synthetic evaluation inputs changed.")
            if item["usage"] is not None:
                return MeteredReply(item["reply"], *item["usage"])
            return item["reply"]
        if len(saved) > completed:
            raise NextCheck
        if settings.get("provider") == "codex" and (floor := app.codex_reserve()):
            subscription.check_reserve(floor)
        require(not app.stop_scan.is_set(), "Evaluation stopped.")
        automatic.reserve(app.db, cfg, now())
        app.active_scan = ("automatic", "evaluating", completed + offset)
        start = time.monotonic()
        reply = app._send(settings, request, send)
        saved.append(
            {
                "input": digest(request),
                "reply": reply,
                "seconds": time.monotonic() - start,
                "usage": [reply.inputs, reply.outputs] if isinstance(reply, MeteredReply) else None,
            }
        )
        return reply

    return replay


def run_one(app, send, now):
    cfg = app.config
    pending = next((row for row in queue(app.db, cfg) if not current(row[1])), None)
    if not pending:
        return
    key, data = pending
    job = key[2]
    saved = data["checkpoint"]
    completed = len(saved)
    replay = incremental(app, saved, send, now)
    app.automatic_total = total(cfg, job)
    app.stop_scan.clear()
    app.active_scan = ("automatic", "evaluating", completed)
    try:
        try:
            outcome = comparison.evaluate(cfg, replay, lambda: None, jobs=(job,))["operations"][job]
        except NextCheck:
            pass
        else:
            outcome.pop("details")
            outcome["seconds"] = sum(item["seconds"] for item in saved)
            previous = data["latest"]
            outcome["regressions"] = (
                list(comparison.regressed_metrics(previous, outcome)) if previous else []
            )
            outcome["misses"] = [k for k, v in outcome["scores"].items() if v != 1]
            outcome.update(version=data["version"], components=data["components"], created=now())
            data.update(latest=outcome, prior=previous, checkpoint=[])
        with app.db:
            if current(data):
                result = data["latest"]
                journal.experiment(
                    app.db,
                    cfg,
                    result["created"],
                    f"Scheduled {job} evaluation",
                    "quality",
                    [result],
                    suite=comparison.SUITE,
                    candidate=result["version"],
                    scores=result["scores"],
                    regressions=result["regressions"],
                    failed=bool(result["misses"] or result["regressions"]),
                )
            app.db.execute(
                "INSERT OR REPLACE INTO evaluation_watch VALUES(?,?,?,?,?)",
                (*key, json.dumps(data)),
            )
            automatic.pause(
                app.db,
                cfg["project"],
                "Stopped after this request." if app.stop_scan.is_set() else None,
            )
    except Problem as exc:
        raise Problem(f"Discovery {job} evaluation paused. {exc}") from exc
    finally:
        app.active_scan = None

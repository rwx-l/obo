"""Self-Improvement selects bounded Discovery experiments. It cannot score its own proposals."""

import json
from math import ceil

from . import (
    assurance,
    automatic,
    comparison,
    evaluation_watch,
    guidance,
    improvements,
    journal,
    model,
    outcomes,
    pilot,
)
from . import discovery_harness as harness
from .common import Problem, digest, require

PROMPT = guidance.text(guidance.EXPERIMENT)
TARGETS = {"discussion_turns": "memory", "previous_pattern_limit": "split_recall"}
POLICY = digest(["experiment-v1", PROMPT, comparison.SUITE, assurance.SUITE, pilot.POLICY])

SCHEMA = """
CREATE TABLE IF NOT EXISTS improvement_studies(
 id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, source TEXT, signature TEXT UNIQUE,
 created TEXT, state TEXT, data TEXT, checkpoint TEXT DEFAULT '[]');
CREATE INDEX IF NOT EXISTS studies_scope ON improvement_studies(project,source,id);
"""


def probe(cfg, key, batch):
    """Search on synthetic fixtures only. These measurements establish feasibility."""
    settings = harness.effective(cfg)
    local = {**cfg, "connection": cfg["connection"] or {"model": "local"}}
    for field, limit, measure, _, unit in improvements.context_probes():
        if key != field:
            continue
        before = settings[field]
        samples = []
        for value in range(before, limit + 1):
            trial = harness.validate({**settings, field: value})
            samples.append([value, measure({**local, "discovery": trial})])
        best = max(samples, key=lambda pair: pair[1])
        return {
            "field": field,
            "before": before,
            "after": best[0],
            "candidates": samples,
            "unit": unit,
        }
    if key == "batch" and batch:
        base, size = batch["base"], batch["size"]
        samples = [[n, ceil(size / n)] for n in range(base, size + 1)]
        return {
            "field": "scan_batch",
            "before": base,
            "after": size,
            "candidates": samples,
            "unit": f"requests for {size} synthetic exchanges",
        }


def observe(db, cfg, state):
    stamp = state["checked"]
    identity = outcomes.identity(cfg)
    studies = []
    batch = pilot.proposal(db, cfg, stamp)
    for item in state["plan"]:
        key = item["key"]
        if "job" not in item or item.get("trial"):
            continue
        # The replay suite cannot establish recovery from a provider failure
        # or isolate the cause of a live slowdown.
        if key == "latency" or key.endswith("-failed requests"):
            continue
        if key == "batch" and not batch:
            continue
        signature = digest(
            [
                POLICY,
                identity,
                key,
                [batch["base"], batch["size"]]
                if key == "batch"
                else item.get("examples", item["evidence"]),
            ]
        )
        row = db.execute(
            "SELECT id,state,data FROM improvement_studies WHERE signature=?", (signature,)
        ).fetchone()
        if not row:
            result = probe(cfg, key, batch)
            data = {
                "key": key,
                "scope": identity,
                "goal": item["goal"],
                "job": item["job"],
                "title": item["title"],
                "evidence": item["evidence"],
                "sample_size": item.get("sample_size"),
                "target": TARGETS.get(key),
                "probe": result,
                "baseline": state["version"],
                "created": stamp,
                "revision": state["mandate"]["revision"],
                "done": 0,
                "total": 1,
            }
            with db:
                study_id = db.execute(
                    """INSERT INTO improvement_studies(project,source,signature,created,state,data)
                       VALUES(?,?,?,?,'ready',?)""",
                    (*outcomes.location(cfg), signature, stamp, json.dumps(data)),
                ).lastrowid
                journal.record(
                    db, cfg, stamp, "study", "Study prepared", {"study": study_id, **data}
                )
            status = "ready"
        else:
            study_id, status, raw = row
            data = json.loads(raw)
        studies.append({"id": study_id, "state": status, **data})
    return studies


def allowed(cfg, study):
    settings = harness.effective(cfg)
    job = study["job"]
    if study["key"] == "batch":
        size = settings["scan_batch"]
        return {"scan_batch": [max(12, size + 1), min(24, 2 * size)]}
    if probe := study["probe"]:
        return {probe["field"]: [probe["before"] + 1, probe["after"]]}
    fields = {
        "scan": ("previous_pattern_limit", "scan_output_tokens"),
        "discussion": ("discussion_turns",),
        "assessment": ("assessment_max_examples",),
        "diagnosis": ("diagnosis_max_examples",),
    }[job]
    limits = {}
    for field in fields:
        if field == "scan_output_tokens" and cfg["connection"].get("provider") == "codex":
            continue
        _, low, high = harness.LIMITS[field]
        if field == "discussion_turns":
            high = len(comparison.HISTORY)
        if field == "assessment_max_examples":
            low = settings["assessment_min_examples"]
        if field == "scan_output_tokens":
            high = min(high, max(settings[field], harness.DEFAULTS[field]))
        if low < high or low != settings[field]:
            limits[field] = [low, high]
    return limits


def experience(db, cfg, study):
    # Feed back only structured measurements, never free-form prior replies.
    rows = db.execute(
        """SELECT state,data FROM improvement_studies
           WHERE project=? AND source=? AND json_extract(data,'$.scope')=?
           AND json_extract(data,'$.job')=? AND state IN ('rejected','inconclusive','supported')
           ORDER BY id DESC LIMIT 3""",
        (*outcomes.location(cfg), study["scope"], study["job"]),
    )
    result = []
    for state, raw in rows:
        data = json.loads(raw)
        result.append(
            {"outcome": state, **{k: data[k] for k in ("field", "value", "before", "after")}}
        )
    return result


def propose(cfg, study, replay, prior):
    options = allowed(cfg, study)
    settings = harness.effective(cfg)
    context = {
        "operation": study["job"],
        "objective": study["title"],
        "priority": study["goal"],
        "measurements": study["probe"],
        "sample_size": study["sample_size"],
        "prior_results": prior,
        "current": {k: settings[k] for k in options},
        "allowed_ranges_inclusive": options,
        "target": "Reduce calls with exact grouping"
        if study["key"] == "batch"
        else f"Improve {study['target'] or 'synthetic quality'} without regressions",
    }
    reply = replay(cfg["connection"], model.request(cfg["connection"], context, PROMPT))
    error = "Invalid experiment proposal. Check the planner response format and limits."
    require(isinstance(reply, dict) and reply.keys() == {"field", "value", "hypothesis"}, error)
    field, value, reason = reply["field"], reply["value"], reply["hypothesis"]
    require(
        isinstance(reason, str) and reason.isprintable() and 0 < len(reason.strip()) <= 400, error
    )
    if field is None and value is None:
        return {"hypothesis": reason}
    require(
        isinstance(field, str)
        and field in options
        and type(value) is int
        and options[field][0] <= value <= options[field][1]
        and value != settings[field],
        error,
    )
    candidate = harness.validate({**settings, field: value})
    return {"field": field, "value": value, "hypothesis": reason, "settings": candidate}


def measure(cfg, candidate, study, replay, saved):
    job = study["job"]
    runs = []
    for config in (cfg, candidate):
        run = comparison.evaluate(config, replay, lambda: None, jobs=(job,))["operations"][job]
        runs.append(run)
    inputs = [entry["input"] for entry in saved]
    half = len(inputs) // 2
    status, reason = assurance.verdict(
        *runs, distinct=inputs[:half] != inputs[half:], target=study["target"]
    )
    for run, entries in zip(runs, (saved[:half], saved[half:]), strict=True):
        run["seconds"] = sum(r["seconds"] for r in entries)
        run["tokens"] = (
            run["inputs"] + run["outputs"] if run["metered"] == run["requests"] else None
        )
    return status, {
        "reason": reason,
        **{
            label: {**run["scores"], **totals([run], ("false_positives",))}
            for label, run in zip(("before", "after"), runs, strict=True)
        },
    }


def totals(runs, counts):
    return {
        **{key: sum(r[key] for r in runs) for key in (*counts, "requests", "seconds")},
        "tokens": sum(r["tokens"] for r in runs)
        if all(r["tokens"] is not None for r in runs)
        else None,
    }


def meter(items):
    usages = [item["usage"] for item in items if item["usage"] is not None]
    return {
        "requests": len(items),
        "seconds": sum(i["seconds"] for i in items),
        "metered": len(usages),
        "inputs": sum(u[0] for u in usages),
        "outputs": sum(u[1] for u in usages),
    }


def persist(db, cfg, stamp, data, status, saved, audit=None):
    running = status == "testing"
    with db:
        if audit:
            plan = pilot.proposal(db, cfg, stamp, data["value"])
            require(
                plan
                and plan["candidate"] == data["candidate"]
                and plan["signature"] == data["approval_scope"],
                pilot.STALE,
            )
            trial, _, reason = pilot.store(db, cfg, plan, audit, stamp)
            data.update(trial=trial, reason=reason)
        db.execute(
            "UPDATE improvement_studies SET state=?,data=?,checkpoint=? WHERE id=?",
            (status, json.dumps(data), json.dumps(saved if running else []), data["id"]),
        )
        if not running:
            journal.experiment(
                db,
                cfg,
                stamp,
                "Self-Improvement · " + status,
                data["goal"],
                [data["planning"], meter(saved)],
                suite=POLICY,
                candidate=data.get("candidate", data["baseline"]),
                baseline=data["baseline"],
                study=data["id"],
                study_title=data["title"],
                revision=data["revision"],
                trial=data.get("trial"),
                hypothesis=data["hypothesis"],
                settings={data["field"]: data["value"]} if "field" in data else {},
                reason=data["reason"],
                before=data.get("before"),
                after=data.get("after"),
                failed=status == "rejected",
            )
        elif data["done"] == 1:
            journal.record(
                db, cfg, stamp, "study", "Study " + status, {"study": data["id"], **data}
            )
        automatic.pause(db, cfg["project"], None)


def start(db, cfg, data, replay, saved):
    prior = experience(db, cfg, data)
    change = propose(cfg, data, replay, prior)
    data.update(change, planning=meter(saved), done=1)
    saved.clear()
    if "settings" not in change:
        data["reason"] = "The planner declined to propose a change."
        return "declined"

    candidate = {**cfg, "discovery": data["settings"]}
    data["candidate"] = comparison.snapshot(candidate)["version"]
    if any((r["field"], r["value"]) == (data["field"], data["value"]) for r in prior):
        data["reason"] = "This change was already tested on the same configuration."
        return "skipped"

    if data["key"] == "batch":
        data["total"] = 1 + assurance.requests(harness.effective(cfg)["scan_batch"], data["value"])
        data["delegated"] = cfg["schedule"]["experiments"] == "trial"
    else:
        data["total"] = 1 + 2 * evaluation_watch.total(cfg, data["job"])
    return "testing"


def advance(cfg, data, replay, saved):
    candidate = {**cfg, "discovery": data["settings"]}
    if data["key"] != "batch":
        status, details = measure(cfg, candidate, data, replay, saved)
        data.update(details)
        return status, None

    audit = assurance.audit(cfg, candidate, replay, timings=lambda: [i["seconds"] for i in saved])
    for label, side in (("before", "baseline"), ("after", "candidate")):
        runs = [t[side] for t in audit["trials"]]
        data[label] = totals(runs, ("matched", "extra"))
    return ("rejected" if audit["failures"] else "supported"), audit


def run_one(app, state, send, now):
    cfg, db = app.config, app.db
    pending = [s for s in state["studies"] if s["state"] in ("ready", "testing")]
    if not pending:
        return
    item = min(pending, key=lambda s: s["state"] != "testing")
    data = dict(item)
    status = data.pop("state")
    saved = json.loads(
        db.execute(
            "SELECT checkpoint FROM improvement_studies WHERE id=?", (item["id"],)
        ).fetchone()[0]
    )
    app.automatic_total = data["total"]
    app.stop_scan.clear()
    replay = evaluation_watch.incremental(app, saved, send, now, offset=int(status == "testing"))
    batch = data["key"] == "batch"
    audit = None
    try:
        if batch:
            plan = pilot.proposal(db, cfg, now())
            if status == "testing" and (not plan or plan["signature"] != data["approval_scope"]):
                data["reason"] = (
                    "The schedule or supporting scan evidence changed. Trial cancelled."
                )
                persist(db, cfg, now(), data, "expired", saved)
                return
            require(plan, pilot.STALE)
            data["approval_scope"] = plan["signature"]
        if status == "ready":
            data["revision"] = state["mandate"]["revision"]
            status = start(db, cfg, data, replay, saved)
        else:
            try:
                status, audit = advance(cfg, data, replay, saved)
            except evaluation_watch.NextCheck:
                pass
            data["done"] = 1 + len(saved)
        require(status == "testing" or data["done"] == data["total"], "Incomplete experiment.")
        persist(db, cfg, now(), data, status, saved, audit)
        if (
            audit
            and status == "supported"
            and data.get("delegated")
            and cfg["schedule"]["experiments"] == "trial"
            and not app.stop_scan.is_set()
        ):
            pilot.decide(db, cfg, data["trial"], True, now(), delegated=True)
        if app.stop_scan.is_set():
            with db:
                automatic.pause(db, cfg["project"], "Stopped after this request.")
    except Problem as exc:
        raise Problem(f"Self-Improvement paused. {exc}") from exc
    finally:
        app.active_scan = None

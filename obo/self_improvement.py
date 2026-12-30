"""Self-Improvement selects bounded Discovery experiments. It cannot score its own proposals."""

import json
from math import ceil

from . import (
    assurance,
    audit_cases,
    automatic,
    comparison,
    discussion_validation,
    evaluation_watch,
    guidance,
    improvements,
    integration,
    investigations,
    journal,
    live_audit,
    model,
    outcomes,
    practice,
    problem_review,
)
from . import discovery_harness as harness
from .common import Problem, digest, require

PROMPT = guidance.text(guidance.EXPERIMENT)
TARGETS = {"discussion_turns": "memory", "previous_pattern_limit": "split_recall"}
# The planner can edit guidance only where a separate held-out suite checks the result.
GUIDANCE_JOBS = ("discussion",)
POLICY = digest(
    [
        "experiment-v2",
        PROMPT,
        comparison.SUITE,
        discussion_validation.SUITE,
        discussion_validation.DECISION_SUITE,
        assurance.SUITE,
        "scheduled-batch-v1",
    ]
)
AUDIT_POLICY = digest([POLICY, audit_cases.SUITE])
# Evaluate. Each kind of change passes these checks in order and ends in the same
# verdict states. A held-out check runs only after the reference comparison supports
# the change, and the planner never sees its cases or keys.
EVALUATIONS = {
    "setting": ("reference",),
    "discussion setting": ("reference", discussion_validation.SUITE),
    "guidance": ("reference", discussion_validation.DECISION_SUITE),
    "batch": (assurance.SUITE,),
}
HELD_OUT = {
    discussion_validation.SUITE: (
        discussion_validation.validate,
        discussion_validation.REQUESTS,
        "Checking the gain on held-out discussions.",
    ),
    discussion_validation.DECISION_SUITE: (
        discussion_validation.validate_decisions,
        discussion_validation.DECISION_REQUESTS,
        "Checking the edited guidance on held-out decisions.",
    ),
}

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
    for field, limit, measure, _, unit in improvements.context_probes(cfg):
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
    batch = improvements.batch_signal(db, cfg, stamp)

    def prepare(item):
        key = item["key"]
        issue = item.get("issue")
        policy = AUDIT_POLICY if issue else POLICY
        signature = digest(
            [
                policy,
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
                "target": f"{issue}_case" if issue else item.get("target", TARGETS.get(key)),
                "investigation_id": item.get("investigation"),
                "issue": issue,
                "suite": policy,
                "reopens": item.get("reopens"),
                "examples": item.get("examples", []),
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
        return study_id

    def schedule_study(case, existing):
        if existing is None:
            return prepare(investigations.comparison(case))
        status, data = investigations.result(db, cfg, existing)
        studies.append({**data, "id": existing, "state": status})
        return existing

    for item in state["plan"]:
        key = item["key"]
        if "job" not in item:
            continue
        # The replay suite cannot establish recovery from a provider failure
        # or isolate the cause of a live slowdown.
        if key == "latency" or key.endswith("-failed requests"):
            continue
        if key == "batch" and not batch:
            continue
        prepare(item)
    investigations.follow(db, cfg, state, schedule_study)
    ranks = {g["id"]: i for i, g in enumerate(state["mandate"]["goals"])}
    studies.sort(key=lambda s: ranks[s["goal"]])
    return studies


def watches(db, cfg, candidate, stamp):
    """Freeze supported studies for this exact adoption while the old scope is active."""
    evidence = {
        row["execution"]
        for row in live_audit.panel(db, cfg, stamp)["results"]
        if row["corroborated"]
    }
    if not evidence:
        return []
    rows = db.execute(
        """SELECT id,data FROM improvement_studies WHERE project=? AND source=?
           AND state='supported' AND json_extract(data,'$.scope')=?
           AND json_extract(data,'$.candidate')=? AND json_extract(data,'$.suite')=?
           ORDER BY id DESC""",
        (*outcomes.location(cfg), outcomes.identity(cfg), candidate, AUDIT_POLICY),
    )
    matches = {}
    for key, raw in rows:
        study = json.loads(raw)
        issue = study["issue"]
        if evidence.intersection(study["examples"]):
            matches.setdefault(issue, {"study": key, "issue": issue, "job": study["job"]})
    return list(matches.values())


def allowed(cfg, study):
    settings = harness.effective(cfg)
    job = study["job"]
    if study["key"] == "batch":
        size = settings["scan_batch"]
        return {"scan_batch": [max(12, size + 1), min(24, 2 * size)]}
    if probe := study["probe"]:
        # Only the full fixture reaches the review code at its oldest turn.
        low = probe["after"] if job == "discussion" else probe["before"] + 1
        return {probe["field"]: [low, probe["after"]]}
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
           AND json_extract(data,'$.job')=? AND json_extract(data,'$.issue') IS ?
           AND coalesce(json_extract(data,'$.suite'),?)=?
           AND state IN ('rejected','inconclusive','supported')
           ORDER BY id DESC LIMIT 3""",
        (
            *outcomes.location(cfg),
            study["scope"],
            study["job"],
            study.get("issue"),
            POLICY,
            study.get("suite", POLICY),
        ),
    )
    result = []
    for state, raw in rows:
        data = json.loads(raw)
        item = {"outcome": state, **{k: data.get(k) for k in ("field", "value", "before", "after")}}
        if data.get("guidance"):
            item["guidance"] = data["guidance"]
        result.append(item)
    return result


def offers_guidance(study):
    """A probe measures one limit. Other discussion objectives can test a guidance edit."""
    return study["job"] in GUIDANCE_JOBS and study["key"] != "batch" and not study["probe"]


def candidate_config(cfg, study):
    candidate = {**cfg, "discovery": study["settings"]}
    if study.get("guidance"):
        # A candidate edit applies after the edits this configuration already adopted.
        candidate["guidance"] = [*harness.adopted(cfg), study["guidance"]]
    return candidate


def traces(run):
    """Synthetic reference results that explain a failure. Held-out keys stay local."""
    cases = []
    for label, (examples, _) in comparison.CASES.items():
        rows = [r for r in run["details"] if r["case"] == label]
        cases.append(
            {
                "case": label,
                "examples": [
                    {"request": q, "reply": a, "follow_up": c}
                    for q, a, c in examples[: rows[0]["examples"]]
                ],
                "expected": rows[0]["expected"],
                "answers": [
                    {
                        "trial": r["trial"],
                        "decision": r["actual"],
                        "correct": r["correct"],
                        "recalled_code": r["memory"],
                        "reply": r["answer"][:600],
                    }
                    for r in rows
                ],
            }
        )
    return {"question": comparison.QUESTION, "cases": cases, "scores": run["scores"]}


def kind(study):
    if study["key"] == "batch":
        return "batch"
    if study.get("guidance"):
        return "guidance"
    return "discussion setting" if study["job"] == "discussion" else "setting"


def propose(cfg, study, replay, prior, evidence=None, adopted=None):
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
        **(evidence or {}),
    }
    if case := practice.brief(study.get("practice")):
        context["practice_case"] = case
    if adopted:
        # Live results since an adoption let the planner test the earlier value.
        context["adopted_changes"] = adopted
    reply = replay(cfg["connection"], model.request(cfg["connection"], context, PROMPT))
    error = "Invalid experiment proposal. Check the planner response format and limits."
    keys = {"field", "value", "hypothesis"} | ({"guidance"} if evidence else set())
    require(isinstance(reply, dict) and reply.keys() == keys, error)
    field, value, reason = reply["field"], reply["value"], reply["hypothesis"]
    edit = reply.get("guidance")
    require(
        isinstance(reason, str) and reason.isprintable() and 0 < len(reason.strip()) <= 400, error
    )
    if field is None and value is None and edit is None:
        return {"hypothesis": reason}
    if edit is not None:
        require(field is None and value is None, error)
        try:
            edit = harness.check_edit(study["job"], edit, harness.adopted(cfg))
        except Problem as exc:
            raise Problem(f"{error} {exc}") from exc
        return {"guidance": edit, "hypothesis": reason, "settings": dict(settings)}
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
    issue = study.get("issue")
    target = study["target"]
    tags = []

    def tagger(side):
        def tagged(metric):
            def send(settings, body):
                tags.append((side, metric, digest(body)))
                return replay(settings, body)

            return send

        return tagged

    runs = []
    for side, config in (("before", cfg), ("after", candidate)):
        tagged = tagger(side)
        run = comparison.evaluate(config, tagged(None), lambda: None, jobs=(job,))
        run = run["operations"][job]
        practice.score(config, job, study.get("practice"), tagged, run["scores"])
        if issue:
            control = audit_cases.CASES[issue].control
            for metric, case in (("control_case", control), (f"{issue}_case", issue)):
                passed = audit_cases.passes(config, job, case, tagged(metric))
                run["scores"][metric] = int(passed) if passed is not None else None
        runs.append(run)

    def inputs(side, metric):
        return [d for s, m, d in tags if s == side and metric in (None, m)]

    # A changed benchmark or control alone cannot explain a different answer
    # to the same target request.
    focused = target if any(m == target for _, m, _ in tags) else None
    distinct = inputs("before", focused) != inputs("after", focused)
    status, reason = assurance.verdict(*runs, distinct=distinct, target=target)
    if focused and status != "rejected":
        scores = runs[1]["scores"]
        controls = [m for m in ("practice_control", "control_case") if m in scores]
        if scores[target] is None or any(scores[m] is None for m in controls):
            status, reason = (
                "inconclusive",
                "The practice case needs more exchanges than one scan batch allows."
                if target == "practice_case"
                else "Checking the scan category needs two exchanges per batch.",
            )
        elif not distinct:
            reason = "The change did not affect the targeted synthetic request."
        elif status == "supported" and not all(scores[m] for m in controls):
            status, reason = "inconclusive", "The candidate failed the contrasting control case."
    half = len(saved) // 2
    for run, entries in zip(runs, (saved[:half], saved[half:]), strict=True):
        run.update(meter(entries))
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


def persist(db, cfg, stamp, data, status, saved, *, started=False):
    running = status in ("ready", "testing")
    with db:
        db.execute(
            "UPDATE improvement_studies SET state=?,data=?,checkpoint=? WHERE id=?",
            (status, json.dumps(data), json.dumps(saved if running else []), data["id"]),
        )
        if not running:
            practice.settle(db, cfg, data, status, stamp)
            journal.experiment(
                db,
                cfg,
                stamp,
                "Self-Improvement · " + status,
                data["goal"],
                [
                    data["planning"],
                    data.get("reference_usage", meter([])),
                    data.get("acquisition", meter([])),
                    meter(saved),
                ],
                suite=data.get("suite", POLICY),
                issue=data.get("issue"),
                reopens=data.get("reopens"),
                candidate=data.get("candidate", data["baseline"]),
                baseline=data["baseline"],
                study=data["id"],
                study_title=data["title"],
                revision=data["revision"],
                hypothesis=data["hypothesis"],
                settings={data["field"]: data["value"]} if data.get("field") else {},
                guidance=data.get("guidance"),
                reason=data["reason"],
                before=data.get("before"),
                after=data.get("after"),
                validation=data.get("validation"),
                failed=status == "rejected",
            )
        elif started:
            journal.record(
                db, cfg, stamp, "study", "Study " + status, {"study": data["id"], **data}
            )
        automatic.pause(db, cfg["project"], None)


def start(db, cfg, data, replay, saved, review=None):
    if "practice" not in data:
        # Freeze the selection so every later check replays the same inputs.
        data["practice"] = practice.select(db, cfg, data)
        data["acquisition"] = practice.acquisition(db, cfg, data["id"])
    selection = data["practice"]
    if selection and selection["target"]:
        data["target"] = "practice_case"
    extra = (2 if data.get("issue") else 0) + practice.requests(selection)
    evidence = None
    adopted = integration.recent(db, cfg, data["job"])
    if offers_guidance(data):
        # Run the baseline first so the planner can read why reference cases failed.
        # The same replies later serve as the measured baseline.
        data["total"] = 1 + 2 * (evaluation_watch.total(cfg, data["job"]) + extra)
        try:
            run = comparison.evaluate(cfg, replay, lambda: None, jobs=(data["job"],))
            baseline = {}
            practice.score(cfg, data["job"], selection, lambda _: replay, baseline)
            evidence = {
                "reference_results": traces(run["operations"][data["job"]]),
                "editable_guidance": {
                    name: harness.sources(cfg)[name] for name in harness.editable(data["job"])
                },
            }
            if review:
                evidence["advisory_review"] = {k: review[k] for k in ("cause", "fix", "check")}
            if baseline:
                evidence["practice_results"] = baseline
            change = propose(cfg, data, replay, experience(db, cfg, data), evidence, adopted)
        except evaluation_watch.NextCheck:
            data["done"] = len(saved)
            return "ready"
        planning = saved.pop()
        data.update(change, planning=meter([planning]), done=1 + len(saved))
        if review:
            data["review"] = review
    else:
        change = propose(cfg, data, replay, experience(db, cfg, data), adopted=adopted)
        data.update(change, planning=meter(saved), done=1)
        saved.clear()
    prior = experience(db, cfg, data)
    if "settings" not in change:
        data["reason"] = "The planner declined to propose a change."
        data["total"] = data["done"]
        return "declined"

    data["candidate"] = comparison.snapshot(candidate_config(cfg, data))["version"]
    tried = (data.get("field"), data.get("value"), data.get("guidance"))
    if any((r["field"], r["value"], r.get("guidance")) == tried for r in prior):
        data["reason"] = "This change was already tested on the same configuration."
        data["total"] = data["done"]
        return "skipped"

    if data["key"] == "batch":
        data["total"] = 1 + assurance.requests(harness.effective(cfg)["scan_batch"], data["value"])
    else:
        data["total"] = 1 + 2 * (evaluation_watch.total(cfg, data["job"]) + extra)
    return "testing"


def advance(cfg, data, replay, saved):
    """Run the next check in EVALUATIONS for this kind of change. Returns the new state."""
    candidate = candidate_config(cfg, data)
    checks = EVALUATIONS[kind(data)]
    if "validation" in data:
        check, _, _ = HELD_OUT[data["validation"]["suite"]]
        status, result = check(cfg, candidate, replay, saved)
        data.update(validation=result, reason=result["reason"])
        return status
    if checks[0] == assurance.SUITE:
        audit = assurance.audit(
            cfg, candidate, replay, timings=lambda: [i["seconds"] for i in saved]
        )
        for label, side in (("before", "baseline"), ("after", "candidate")):
            runs = [t[side] for t in audit["trials"]]
            data[label] = totals(runs, ("matched", "extra"))
        data["reason"] = " ".join(audit["failures"]) or "All four replays passed."
        return "rejected" if audit["failures"] else "supported"
    status, details = measure(cfg, candidate, data, replay, saved)
    data.update(details)
    if status == "supported" and len(checks) > 1:
        suite = checks[1]
        _, requests, reason = HELD_OUT[suite]
        data.update(validation={"suite": suite}, reason=reason, reference_usage=meter(saved))
        data["total"] += requests
        saved.clear()
        return "testing"
    return status


def run_one(app, state, send, now):
    cfg, db = app.config, app.db
    pending = [s for s in state["studies"] if s["state"] in ("ready", "testing")]
    if not pending:
        if any("task" in case for case in state["investigations"]):
            return investigations.run_one(app, state, send, now)
        return problem_review.run_one(app, state, send, now)
    # Finish a started baseline before opening another study.
    item = min(pending, key=lambda s: (s["state"] != "testing", not s["done"]))
    objective = next((i for i in state["plan"] if i["key"] == item["key"]), {})
    if item["state"] == "ready" and not item["done"]:
        acquiring = practice.needed(db, cfg, item)
        if (offers_guidance(item) or acquiring) and objective.get("review_pending"):
            # Let the advisory review reach the planner and the practice case
            # writer before either chooses what to test.
            return problem_review.run_one(app, state, send, now)
        if acquiring:
            # Decide what experience this comparison needs before planning it.
            return practice.run_one(app, item, objective.get("review"), send, now)
    data = dict(item)
    status = data.pop("state")
    saved = json.loads(
        db.execute(
            "SELECT checkpoint FROM improvement_studies WHERE id=?", (item["id"],)
        ).fetchone()[0]
    )
    app.automatic_total = data["total"]
    app.stop_scan.clear()
    offset = int(status == "testing") + data.get("reference_usage", {}).get("requests", 0)
    replay = evaluation_watch.incremental(app, saved, send, now, offset=offset)
    try:
        if data["key"] == "batch":
            signal = improvements.batch_signal(db, cfg, now())
            if status == "testing" and (
                not signal or signal["signature"] != data["evidence_scope"]
            ):
                data["reason"] = "The scan evidence for larger batches changed. Study cancelled."
                persist(db, cfg, now(), data, "expired", saved)
                return
            require(signal, improvements.STALE)
            data["evidence_scope"] = signal["signature"]
        if status == "ready":
            data["revision"] = state["mandate"]["revision"]
            status = start(db, cfg, data, replay, saved, objective.get("review"))
        else:
            try:
                status = advance(cfg, data, replay, saved)
            except evaluation_watch.NextCheck:
                pass
            data["done"] = 1 + data.get("reference_usage", {}).get("requests", 0) + len(saved)
        require(
            status in ("ready", "testing") or data["done"] == data["total"],
            "Incomplete experiment.",
        )
        started = item["state"] == "ready" and status == "testing"
        persist(db, cfg, now(), data, status, saved, started=started)
        if app.stop_scan.is_set():
            with db:
                automatic.pause(db, cfg["project"], "Stopped after this request.")
    except Problem as exc:
        raise Problem(f"Self-Improvement paused. {exc}") from exc
    finally:
        app.active_scan = None


def adoption(db, cfg, key):
    """Return the tested file text for a supported edit under the current configuration."""
    row = db.execute(
        "SELECT state,data FROM improvement_studies WHERE id=? AND project=? AND source=?",
        (key, *outcomes.location(cfg)),
    ).fetchone()
    data = json.loads(row[1]) if row else {}
    edit = data.get("guidance")
    if not (row and row[0] == "supported" and edit):
        raise Problem("Only a supported guidance edit can be applied.")
    require(
        data["scope"] == outcomes.identity(cfg),
        "The configuration changed after this study. Run a new comparison.",
    )
    return edit["file"], guidance.variant([*harness.adopted(cfg), edit])[0][edit["file"]]

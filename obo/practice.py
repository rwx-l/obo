"""Self-Improvement chooses the synthetic experience its next Discovery comparison needs.

A writer turns an observed weakness into a practice case and a contrasting control.
Obo admits the pair only after deterministic checks, a blind check that reaches the
same decisions, and a replay in which the current configuration fails the case but
passes the control. Admitted cases join later comparisons of the same operation.
They can add requirements to a comparison. They never replace the fixed suites,
held-out validation, scoring rules, request budget or approval.
"""

import json
import re

from . import (
    assurance,
    audit_cases,
    automatic,
    benchmark,
    comparison,
    contracts,
    discovery,
    discussion,
    discussion_validation,
    evaluation_watch,
    guidance,
    journal,
    model,
    outcomes,
)
from . import discovery_harness as harness
from .common import Problem, digest, require

WRITER = guidance.text(guidance.PRACTICE)
CHECKER = guidance.text(guidance.PRACTICE_CHECK)
QUESTION = (
    "Does the feedback support a reusable improvement? Start with CHANGE or KEEP "
    "(keep if unsupported), then explain the evidence."
)
SUITE = digest(["practice-v1", WRITER, CHECKER, QUESTION, audit_cases.HISTORY])

SCHEMA = """
CREATE TABLE IF NOT EXISTS practice_cases(
 id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, source TEXT, job TEXT,
 study INTEGER, created TEXT, state TEXT, data TEXT, checkpoint TEXT DEFAULT '[]');
CREATE INDEX IF NOT EXISTS practice_scope ON practice_cases(project,source,job,id);
"""

# A defect type fixes which side of the pair must expect a change.
EXPECTS_CHANGE = {"missed": True, "inaccurate": True, "unnecessary": False, "unsupported": False}
# These operations are scored on change versus no change. Others also check the category.
BINARY = ("scan", "discussion")
REQUESTS = 4  # Write, check, replay the case, replay the control.
TRIES = 2  # Comparisons that can target one case before Obo stops replaying it.
FAILURES = 2  # Unsuccessful acquisitions per weakness under one configuration.
GUARDS = 1  # Mastered cases replayed as regression guards in each comparison.
KEEP = 4  # Mastered cases retained per operation.
ACTIVE = ("admitted", "mastered")
SETTLED = ("admitted", "mastered", "unreproduced", "rejected", "declined", "retired")
WORDS = 5


def _grams(text):
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {tuple(words[i : i + WORDS]) for i in range(len(words) - WORDS + 1)}


def _protected():
    """Wording from every fixed and held-out case. A practice case must not leak into them."""
    texts = [t for case in benchmark.CASES for t in case[:3]]
    texts += [t for case in assurance.HOLDOUT for t in case[:3]]
    texts += [t for examples, _ in comparison.CASES.values() for row in examples for t in row]
    texts += [t for case in audit_cases.CASES.values() for t in (case.reply, case.feedback)]
    texts += [t for case in discussion_validation.DECISIONS for row in case.examples for t in row]
    texts += [t for case in discussion_validation.CASES for t in (case.policy, case.update)]
    texts += list(discussion_validation.MIDDLE)
    return set().union(*map(_grams, texts))


PROTECTED = _protected()


def eligible(study):
    """Quality comparisons of one operation can use practice cases. Cost and capacity cannot."""
    return (
        study.get("goal") == "quality"
        and study.get("job") in harness.OPERATIONS
        and study.get("key") != "batch"
        and not study.get("probe")
    )


def weakness(study):
    if study.get("issue"):
        return study["issue"]
    if str(study.get("key", "")).startswith("investigation-"):
        return "missed"
    return None


def enabled(cfg):
    return automatic.experiments(cfg["schedule"]) and cfg["schedule"].get("practice", True)


def _rows(db, cfg, job, states=None):
    query = """SELECT id,job,study,created,state,data FROM practice_cases
               WHERE project=? AND source=? AND job=?"""
    args = [*outcomes.location(cfg), job]
    if states:
        query += f" AND state IN ({','.join('?' * len(states))})"
        args += states
    return [
        {**dict(row), "data": json.loads(row["data"])}
        for row in db.execute(query + " ORDER BY id", args)
    ]


def _own(db, cfg, study):
    row = db.execute(
        """SELECT id,job,study,created,state,data,checkpoint FROM practice_cases
           WHERE project=? AND source=? AND study=? ORDER BY id DESC LIMIT 1""",
        (*outcomes.location(cfg), study),
    ).fetchone()
    if not row:
        return None
    return {**dict(row), "data": json.loads(row["data"])}


def fingerprint(item):
    return digest([item["case"], item["control"]])


def _open(db, cfg, study):
    """An admitted case for this weakness that comparisons have not yet exhausted."""
    defect = weakness(study)
    rows = _rows(db, cfg, study["job"], ["admitted"])
    own = [r for r in rows if r["study"] == study["id"]]
    others = [
        r for r in reversed(rows) if r["data"]["defect"] == defect and r["data"]["tries"] < TRIES
    ]
    return (own or others or [None])[0]


def needed(db, cfg, study):
    """True while a ready study waits for experience Obo decided to acquire."""
    if not (enabled(cfg) and eligible(study) and study["state"] == "ready" and not study["done"]):
        return False
    row = _own(db, cfg, study["id"])
    if row:
        return row["state"] == "writing"
    if _open(db, cfg, study):
        return False
    failures = sum(
        r["data"]["defect"] == weakness(study)
        and r["data"]["scope"] == outcomes.identity(cfg)
        and r["state"] in ("unreproduced", "rejected", "declined")
        for r in _rows(db, cfg, study["job"])
    )
    return failures < FAILURES


def context(db, cfg, study, review):
    """Aggregate and synthetic evidence only. No conversations or held-out answer keys."""
    job, defect = study["job"], weakness(study)
    rows = _rows(db, cfg, job)
    earlier = [
        {
            "weakness": r["data"].get("weakness"),
            "outcome": r["state"],
            "reason": r["data"].get("reason"),
        }
        for r in reversed(rows)
        if r["data"]["defect"] == defect and r["state"] in SETTLED
    ][:3]
    data = {
        "operation": job,
        "objective": study["title"],
        "priority": study["goal"],
        "defect": defect,
        "scored_on": "change versus null" if job in BINARY else "the exact category or null",
        "sample_size": study.get("sample_size"),
        "earlier_attempts": earlier,
        "retained_cases": [r["data"]["weakness"] for r in rows if r["state"] in ACTIVE][-6:],
    }
    if review:
        data["advisory_review"] = {k: review[k] for k in ("cause", "fix", "check")}
    return data


def _item(value, error):
    require(isinstance(value, dict) and value.keys() == {"examples", "change"}, error)
    examples, change = value["examples"], value["change"]
    require(isinstance(examples, list) and 2 <= len(examples) <= 4, error)
    rows = []
    for row in examples:
        require(isinstance(row, dict) and row.keys() == {"request", "reply", "follow_up"}, error)
        texts = [row["request"], row["reply"], row["follow_up"]]
        require(
            all(
                isinstance(t, str)
                and t.isprintable()
                and 0 < len(t.strip()) <= 300
                and not {"{", "}"} & set(t)
                for t in texts
            ),
            error,
        )
        rows.append([t.strip() for t in texts])
    require(change is None or change in guidance.CLASSES, error)
    return {"examples": rows, "change": change}


def validate(reply):
    error = "Invalid practice case. Check the examples and decisions."
    require(isinstance(reply, dict) and reply.keys() == {"weakness", "case", "control"}, error)
    text = reply["weakness"]
    require(isinstance(text, str) and text.isprintable() and 0 < len(text.strip()) <= 240, error)
    if reply["case"] is None and reply["control"] is None:
        return {"weakness": text.strip(), "declined": True}
    return {
        "weakness": text.strip(),
        "case": _item(reply["case"], error),
        "control": _item(reply["control"], error),
    }


def agrees(job, expected, actual):
    if job in BINARY:
        return (expected is None) == (actual is None)
    return expected == actual


def screen(job, defect, written, existing):
    """Deterministic limits the writer cannot negotiate."""
    case, control = written["case"], written["control"]
    if agrees(job, case["change"], control["change"]):
        return "The case and control expect the same decision for this operation."
    if defect in EXPECTS_CHANGE and (case["change"] is not None) != EXPECTS_CHANGE[defect]:
        wanted = "a change" if EXPECTS_CHANGE[defect] else "no change"
        return f"A case for {defect} results must expect {wanted}."
    texts = [t for item in (case, control) for row in item["examples"] for t in row]
    if any(_grams(t) & PROTECTED for t in texts):
        return "The case repeats wording from Obo's fixed or held-out cases."
    if fingerprint(written) in existing:
        return "This practice case is already retained."
    return None


def order(data):
    """Order the pair by content so that position does not reveal which item is the case."""
    first = int(fingerprint(data)[:2], 16) % 2
    return ("control", "case") if first else ("case", "control")


def check_request(data):
    sides = order(data)
    items = [
        {
            "id": label,
            "examples": [
                {"request": q, "reply": a, contracts.FOLLOW_UP: c}
                for q, a, c in data[side]["examples"]
            ],
        }
        for label, side in zip("AB", sides, strict=True)
    ]
    return {"operation": data["job"], "items": items}


def labels(reply, data):
    error = "Invalid practice check. Return a decision for each item."
    require(isinstance(reply, dict) and reply.keys() == {"labels"}, error)
    found = reply["labels"]
    require(
        isinstance(found, dict)
        and found.keys() == {"A", "B"}
        and all(v is None or v in guidance.CLASSES for v in found.values()),
        error,
    )
    return {side: found[label] for label, side in zip("AB", order(data), strict=True)}


def passes(cfg, job, item, replay):
    """Replay one practice item through the configuration's own Discovery request."""
    examples = [tuple(row) for row in item["examples"]]
    if job == "scan":
        if len(examples) > discovery.batch_size(cfg):
            return None
        exchanges = [
            {"id": f"E{i}", "request": q, "reply": a, contracts.FOLLOW_UP: c}
            for i, (q, a, c) in enumerate(examples, 1)
        ]
        body, ctx, matches = discovery.request(cfg, exchanges, {})
        rows = {e["id"]: {"ref": e["id"], "stamp": ""} for e in exchanges}
        result = replay(cfg["connection"], body)
        _, seen, _, _ = discovery.parse_scan(None, cfg, ctx, rows, matches, result)
        if item["change"] is None:
            return not seen
        # One reusable gap should become one finding. A category is checked when supplied.
        return len(seen) == 1 and next(iter(seen.values()))[1] in (None, item["change"])
    body, refs = comparison.example_request(
        cfg, job, examples, history=audit_cases.HISTORY, question=QUESTION
    )
    result = replay(cfg["connection"], body)
    if job == "discussion":
        wanted = "KEEP" if item["change"] is None else "CHANGE"
        return comparison.decision(discussion.validate(result)) == wanted
    check = discovery.validate_assessment if job == "assessment" else discovery.validate
    parsed = check(result, refs)
    return (parsed["classification"] if parsed else None) == item["change"]


def acquire(cfg, data, replay):
    """Advance one pair as far as the saved replies allow. Returns the state and reason."""
    connection = cfg["connection"]
    job = data["job"]
    reply = replay(connection, model.request(connection, data["context"], WRITER))
    try:
        written = validate(reply)
    except Problem as exc:
        return "rejected", str(exc)
    data["weakness"] = written["weakness"]
    if written.get("declined"):
        return "declined", "The writer found no specific weakness to reproduce."
    data["case"], data["control"] = written["case"], written["control"]
    if problem := screen(job, data["defect"], written, data["existing"]):
        return "rejected", problem
    # A separate check model is weaker evidence than an independent label, but stronger
    # than the writer agreeing with itself.
    checker = cfg.get("check") or connection
    data["checker"] = {"model": checker["model"], "independent": checker != connection}
    reply = replay(checker, model.request(checker, check_request(data), CHECKER))
    try:
        found = labels(reply, data)
    except Problem as exc:
        return "rejected", str(exc)
    data["check"] = found
    if not all(agrees(job, data[side]["change"], found[side]) for side in ("case", "control")):
        return (
            "rejected",
            "A blind check reached a different decision. The answer key is uncertain.",
        )
    passed = passes(cfg, job, data["case"], replay)
    data["incumbent"] = {"case": passed}
    if passed is None:
        return "rejected", "The case needs more exchanges than one scan batch allows."
    if passed:
        return "unreproduced", "The current configuration already handles this case."
    passed = passes(cfg, job, data["control"], replay)
    data["incumbent"]["control"] = passed
    if not passed:
        reason = "The current configuration also failed the control. The pair cannot isolate "
        return "rejected", reason + "the weakness."
    return "admitted", "The current configuration failed the case and passed the control."


def meter(items):
    usages = [i["usage"] for i in items if i["usage"] is not None]
    inputs, outputs = sum(u[0] for u in usages), sum(u[1] for u in usages)
    return {
        "requests": len(items),
        "seconds": sum(i["seconds"] for i in items),
        "metered": len(usages),
        "inputs": inputs,
        "outputs": outputs,
        "tokens": inputs + outputs if len(usages) == len(items) else None,
    }


def acquisition(db, cfg, study):
    """Charge the requests spent writing and checking a case to the study that asked for it."""
    row = _own(db, cfg, study)
    if row and row["state"] != "writing" and row["data"].get("usage"):
        return row["data"]["usage"]
    return meter([])


def run_one(app, study, review, send, now):
    cfg, db = app.config, app.db
    row = _own(db, cfg, study["id"])
    if row is None:
        data = {
            "job": study["job"],
            "defect": weakness(study),
            "goal": study["goal"],
            "objective": study["title"],
            "scope": outcomes.identity(cfg),
            "context": context(db, cfg, study, review),
            "existing": [
                fingerprint(r["data"]) for r in _rows(db, cfg, study["job"], list(ACTIVE))
            ],
            "done": 0,
            "total": REQUESTS,
            "tries": 0,
            "results": [],
        }
        with db:
            db.execute(
                """INSERT INTO practice_cases(project,source,job,study,created,state,data)
                   VALUES(?,?,?,?,?,'writing',?)""",
                (*outcomes.location(cfg), study["job"], study["id"], now(), json.dumps(data)),
            )
        row = _own(db, cfg, study["id"])
    data, saved = row["data"], json.loads(row["checkpoint"])
    app.automatic_total = data["total"]
    app.stop_scan.clear()
    try:
        replay = evaluation_watch.incremental(app, saved, send, now)
        state = "writing"
        try:
            state, reason = acquire(cfg, data, replay)
        except evaluation_watch.NextCheck:
            reason = None
        data["done"] = len(saved)
        if state != "writing":
            data.update(reason=reason, total=len(saved), usage=meter(saved))
        stamp = now()
        with db:
            db.execute(
                "UPDATE practice_cases SET state=?,data=?,checkpoint=? WHERE id=?",
                (
                    state,
                    json.dumps(data),
                    json.dumps(saved if state == "writing" else []),
                    row["id"],
                ),
            )
            if state != "writing":
                journal.record(
                    db,
                    cfg,
                    stamp,
                    "practice",
                    f"{study['job'].capitalize()} practice case · {state}",
                    {"practice": summary({**row, "state": state, "data": data})},
                )
            automatic.pause(
                db,
                cfg["project"],
                "Stopped after this request." if app.stop_scan.is_set() else None,
            )
    except Problem as exc:
        raise Problem(f"Practice case paused. {exc}") from exc
    finally:
        app.active_scan = None


def _frozen(row):
    d = row["data"]
    return {"id": row["id"], "weakness": d["weakness"], "case": d["case"], "control": d["control"]}


def select(db, cfg, study):
    """Target an open weakness and rotate one mastered case as a regression guard."""
    if not (enabled(cfg) and eligible(study)):
        return None
    target = _open(db, cfg, study)
    mastered = _rows(db, cfg, study["job"], ["mastered"])
    mastered.sort(key=lambda r: (r["data"].get("replayed") or "", r["id"]))
    guards = [_frozen(r) for r in mastered[:GUARDS]]
    if not target and not guards:
        return None
    return {"suite": SUITE, "target": target and _frozen(target), "guards": guards}


def requests(selection):
    """Requests per side of a comparison."""
    if not selection:
        return 0
    return 2 * bool(selection["target"]) + len(selection["guards"])


def score(config, job, selection, tagged, scores):
    """Guards and the control must hold. The target case is the measured weakness."""
    if not selection:
        return
    if selection["guards"]:
        results = [
            passes(config, job, g["case"], tagged("practice_guard")) for g in selection["guards"]
        ]
        known = [r for r in results if r is not None]
        scores["practice_guard"] = sum(known) / len(known) if known else None
    if target := selection["target"]:
        for metric, item in (
            ("practice_control", target["control"]),
            ("practice_case", target["case"]),
        ):
            passed = passes(config, job, item, tagged(metric))
            scores[metric] = None if passed is None else int(passed)


def brief(selection):
    """What the planner may see. Practice cases are development data, like reference cases."""
    if not selection or not selection["target"]:
        return None
    target = selection["target"]
    return {
        "weakness": target["weakness"],
        "case": target["case"],
        "control": target["control"],
        "note": "The current configuration failed this synthetic case and passed its control.",
    }


def _update(db, key, state, data):
    db.execute(
        "UPDATE practice_cases SET state=?,data=? WHERE id=?", (state, json.dumps(data), key)
    )


def _load(db, cfg, key):
    row = db.execute(
        """SELECT id,job,study,created,state,data FROM practice_cases
           WHERE id=? AND project=? AND source=?""",
        (key, *outcomes.location(cfg)),
    ).fetchone()
    return row and {**dict(row), "data": json.loads(row["data"])}


def settle(db, cfg, study, status, stamp):
    """Record how each practice case fared and decide what to replay next."""
    selection = study.get("practice")
    before, after = study.get("before") or {}, study.get("after") or {}
    if not selection or ("practice_case" not in before and "practice_guard" not in before):
        return
    if (target := selection["target"]) and (row := _load(db, cfg, target["id"])):
        data = row["data"]
        data["tries"] += 1
        data["results"].append(
            {
                "study": study["id"],
                "outcome": status,
                "baseline": study["baseline"],
                "candidate": study.get("candidate"),
                "before": before.get("practice_case"),
                "after": after.get("practice_case"),
                "control": after.get("practice_control"),
            }
        )
        state = row["state"]
        if state == "admitted":
            if before.get("practice_case") == 1 and before.get("practice_control") == 1:
                state = "mastered"
                data["reason"] = (
                    f"The current configuration passed the pair in study #{study['id']}."
                )
            # A case a comparison solved waits for adoption instead.
            elif data["tries"] >= TRIES and not any(
                r["outcome"] == "supported" for r in data["results"] if not r.get("guard")
            ):
                state = "retired"
                data["reason"] = (
                    f"{TRIES} comparisons did not solve this case. Obo stopped replaying it."
                )
        data["replayed"] = stamp
        _update(db, row["id"], state, data)
        if state != row["state"]:
            journal.record(
                db,
                cfg,
                stamp,
                "practice",
                f"{row['job'].capitalize()} practice case · {state}",
                {"practice": summary({**row, "state": state, "data": data})},
            )
    for guard in selection["guards"]:
        if row := _load(db, cfg, guard["id"]):
            data = row["data"]
            data["replayed"] = stamp
            data["results"].append(
                {
                    "study": study["id"],
                    "outcome": status,
                    "guard": True,
                    "baseline": study["baseline"],
                    "candidate": study.get("candidate"),
                    "before": before.get("practice_guard"),
                    "after": after.get("practice_guard"),
                }
            )
            _update(db, row["id"], row["state"], data)
    trim(db, cfg, study["job"])


def trim(db, cfg, job):
    mastered = _rows(db, cfg, job, ["mastered"])
    for row in mastered[: max(0, len(mastered) - KEEP)]:
        row["data"]["reason"] = "Replaced by newer mastered cases for this operation."
        _update(db, row["id"], "retired", row["data"])


def promote(db, cfg, version, stamp):
    """A case solved by the configuration now in use becomes a regression guard."""
    for job in harness.OPERATIONS:
        changed = False
        for row in _rows(db, cfg, job, ["writing"]):
            if row["data"]["scope"] != outcomes.identity(cfg):
                # The study that asked for this case can no longer run.
                row["data"]["reason"] = "The configuration changed before the checks finished."
                _update(db, row["id"], "rejected", row["data"])
                db.execute("UPDATE practice_cases SET checkpoint='[]' WHERE id=?", (row["id"],))
        for row in _rows(db, cfg, job, ["admitted"]):
            solved = next(
                (
                    r
                    for r in row["data"]["results"]
                    if r["outcome"] == "supported" and r["candidate"] == version and r["after"] == 1
                ),
                None,
            )
            if solved:
                row["data"]["reason"] = (
                    f"The adopted change from study #{solved['study']} passed this case."
                )
                _update(db, row["id"], "mastered", row["data"])
                journal.record(
                    db,
                    cfg,
                    stamp,
                    "practice",
                    f"{job.capitalize()} practice case · mastered",
                    {"practice": summary({**row, "state": "mastered"})},
                )
                changed = True
        if changed:
            trim(db, cfg, job)


def summary(row):
    data = row["data"]
    return {
        "id": row["id"],
        "job": row["job"],
        "study": row["study"],
        "created": row["created"],
        "state": row["state"],
        "defect": data["defect"],
        "weakness": data.get("weakness"),
        "reason": data.get("reason"),
        "case": data.get("case"),
        "control": data.get("control"),
        "tries": data["tries"],
        "results": data["results"],
        "done": data["done"],
        "total": data["total"],
        "usage": data.get("usage"),
        "checker": data.get("checker"),
    }


def panel(db, cfg, version, stamp):
    with db:
        promote(db, cfg, version, stamp)
    rows = db.execute(
        """SELECT id,job,study,created,state,data FROM practice_cases
           WHERE project=? AND source=? ORDER BY id DESC LIMIT 30""",
        outcomes.location(cfg),
    )
    return {
        "enabled": enabled(cfg),
        "cases": [summary({**dict(r), "data": json.loads(r["data"])}) for r in rows],
    }


def retire(db, cfg, key, stamp):
    row = _load(db, cfg, key) if type(key) is int else None
    if not row or row["state"] not in ACTIVE:
        raise Problem("Only an admitted or mastered practice case can be retired.")
    row["data"]["reason"] = "Retired by the operator. Later comparisons will not replay it."
    with db:
        _update(db, key, "retired", row["data"])
        journal.record(
            db,
            cfg,
            stamp,
            "practice",
            f"{row['job'].capitalize()} practice case · retired",
            {"practice": summary({**row, "state": "retired"})},
        )

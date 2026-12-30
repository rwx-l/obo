"""Follow reviewed problems independently of the rolling objective window."""

import json
from datetime import datetime, timedelta

from . import audit_cases, automatic, discovery, evaluation_watch, journal, outcomes
from .common import Problem, require


def save(db, cfg, stamp, case):
    journal.record(
        db,
        cfg,
        stamp,
        "investigation",
        case["title"] + " · " + case["status"],
        {"investigation": case},
    )


def begin(db, cfg, item, review_id, stamp):
    boundary = db.execute("SELECT coalesce(max(id),0) FROM discovery_executions").fetchone()[0]
    case = {
        "id": review_id,
        "key": item["key"],
        "goal": item["goal"],
        "title": item["title"],
        "evidence": item["evidence"],
        "scope": outcomes.identity(cfg),
        "created": stamp,
        "examples": item.get("examples", []),
        "diagnostics": item["diagnostics"],
        "boundary": boundary,
        "tests": {},
        "rechecks": {},
        "attempts": [],
        "status": "Investigating",
        "action": "Check the original evidence and later outcomes.",
    }
    if item["key"] == "edits":
        case["last_action"] = item["last_action"]
    save(db, cfg, stamp, case)
    return case


def recent(db, cfg):
    # One owner per problem. An updated review replaces the previous investigation
    # of that kind. Older snapshots and their decisions remain in History.
    rows = db.execute(
        """SELECT data FROM evolution_events WHERE id IN (
           SELECT max(id) FROM evolution_events WHERE project=? AND source=?
           AND kind='investigation' GROUP BY json_extract(data,'$.investigation.key'))
           ORDER BY id DESC""",
        outcomes.location(cfg),
    )
    cases = (json.loads(raw)["investigation"] for (raw,) in rows)
    return {case["key"]: case for case in cases}


def later(db, case, job, limit):
    return db.execute(
        """SELECT id,state,seconds,units,json_extract(data,'$.verdict') AS verdict,
           EXISTS(SELECT 1 FROM discovery_actions WHERE execution=e.id
           AND action IN ('Edited step','Reopened','recurred')) AS correction
           FROM discovery_executions e WHERE scope=? AND id>? AND operation=?
           AND release IS NULL AND state!='running' ORDER BY id DESC LIMIT ?""",
        (case["scope"], case["boundary"], job, limit),
    ).fetchall()


def monitor(db, cfg, case):
    key = case["key"]
    if key == "edits":
        # Only count verification of the particular findings behind this review.
        rows = db.execute(
            """SELECT (SELECT action FROM discovery_actions a WHERE a.project=d.project
               AND a.source=d.source AND a.pattern=d.pattern AND a.id>?
               AND a.action IN ('worked','recurred','Edited step','Reopened','inconclusive','untested')
               ORDER BY a.id DESC LIMIT 1)
               FROM discovery_actions d WHERE project=? AND source=? AND id<=?
               AND created>=? AND action IN ('Edited step','Reopened') GROUP BY pattern""",
            (
                case["last_action"],
                *outcomes.location(cfg),
                case["last_action"],
                (datetime.fromisoformat(case["created"]) - timedelta(days=30)).isoformat(),
            ),
        ).fetchall()
        worked = sum(r[0] == "worked" for r in rows)
        if rows and worked == len(rows):
            return (
                "Resolved",
                "All affected findings passed a later verification. Monitor for recurrence.",
            )
        if any(r[0] in ("recurred", "Edited step", "Reopened") for r in rows):
            return (
                "Reopened",
                "A linked finding needed another correction. Recheck the proposed fix.",
            )
        return (
            "Monitoring",
            f"{worked} of {len(rows)} affected findings passed a later verification.",
        )
    speed = key == "latency"
    n = 5 if speed else 3
    rows = later(db, case, case["diagnostics"]["operation"], n)
    if any(r["state"] != "complete" for r in rows):
        return (
            "Reopened",
            "Another request failed or was interrupted. Check the connection and limits.",
        )
    if len(rows) < n:
        return (
            "Monitoring",
            f"Waiting for comparable requests after the review · {len(rows)} of {n}.",
        )
    if speed:
        if any(not r["units"] or r["seconds"] is None for r in rows):
            return "Blocked", "Missing timing or exchange counts."
        value = sum(r["seconds"] / r["units"] for r in rows) / n
        before = case["diagnostics"]["earlier_seconds_per_exchange"]
        if value > max(before * 1.5, before + 0.1):
            return (
                "Reopened",
                f"Still slow at {value:.2f} seconds per exchange. Compare batch sizes.",
            )
        return (
            "Resolved",
            f"Five later scans averaged {value:.2f} seconds per exchange, below the slowdown threshold.",
        )
    return "Resolved", "Three later requests completed in a row. This establishes recovery only."


def scan_evidence(db, cfg, case):
    ratings = []
    for key in case["examples"]:
        row = db.execute(
            """SELECT json_extract(data,'$.verdict')
               FROM discovery_executions WHERE id=? AND project=? AND source=?
               AND operation='scan' AND state='complete' AND release IS NULL""",
            (key, *outcomes.location(cfg)),
        ).fetchone()
        if row:
            ratings.append({"id": key, "verdict": row[0] or "unknown"})
    return ratings


def scan_next(db, cfg, case, stamp):
    ratings = case["ratings"] = scan_evidence(db, cfg, case)
    if len(ratings) != 3:
        return "Blocked", "An original scan is unavailable."
    if all(r["verdict"] == "met" for r in ratings):
        return "Disproven", "All three original scans were rated Goal met."
    if case.get("adoption"):
        rows = later(db, case, "scan", 3)
        if any(
            r["state"] != "complete" or r["verdict"] == "missed" or r["correction"] for r in rows
        ):
            return (
                "Reopened",
                "A later scan failed, missed its goal or needed correction. Recheck the change.",
            )
        if len(rows) == 3 and all(r["verdict"] == "met" for r in rows):
            return (
                "Resolved",
                "Three later scans met their goals. Continue watching for recurrence.",
            )
        return "Monitoring", "Waiting for three later successful scans rated Goal met."
    schedule = cfg["schedule"]
    if not automatic.experiments(schedule):
        return "Blocked", "Model comparisons are off. Local evidence checks continue."
    if datetime.fromisoformat(stamp) - datetime.fromisoformat(case["created"]) > timedelta(days=30):
        return "Blocked", "The evidence is over 30 days old. Check current scans."
    if schedule.get("recheck_empty"):
        for row in ratings:
            if row["verdict"] == "unknown" and str(row["id"]) not in case["rechecks"]:
                case["task"] = row["id"]
                return "Investigating", f"Recheck scan #{row['id']} without earlier matching hints."
    for test in ("missed", "unnecessary"):
        if test not in case["tests"]:
            case["task"] = test
            return (
                "Testing",
                "Check a known correction and a no-change control on synthetic exchanges.",
            )
    if not case["tests"]["unnecessary"]:
        return (
            "Blocked",
            "The no-change control failed. Check false positives before increasing recall.",
        )
    if case["tests"]["missed"]:
        if any(r["verdict"] == "missed" for r in ratings):
            return "Testing", "A rated miss warrants a broader test of scan recall."
        if any(r.get("positions") for r in case["rechecks"].values()):
            return (
                "Blocked",
                "A second scan disagreed. Inspect the cited exchanges before rating the originals.",
            )
        if len(case["rechecks"]) == 3 and all(
            r.get("positions") == [] for r in case["rechecks"].values()
        ):
            return (
                "Monitoring",
                "All three rechecks agreed. This does not establish accuracy. Watch for later ratings.",
            )
        return (
            "Blocked",
            "Synthetic checks passed. Rate the original scans to determine whether feedback was missed.",
        )
    return "Testing", "The synthetic scan missed a known correction. Test a bounded change."


def step(db, cfg, case, state):
    case.pop("task", None)
    if not any(g["enabled"] and g["id"] == case["goal"] for g in state["mandate"]["goals"]):
        return "Paused", "The corresponding priority is paused."
    if case["scope"] != outcomes.identity(cfg):
        return (
            "Blocked",
            "The configuration changed. Results from different configurations stay separate.",
        )
    if case["key"] == "empty-scans":
        return scan_next(db, cfg, case, state["checked"])
    return monitor(db, cfg, case)


def recheck(app, key, replay):
    cfg, db = app.config, app.db
    require(cfg["schedule"].get("recheck_empty"), "Empty scan rechecks are off.")
    row = db.execute(
        """SELECT units,json_extract(data,'$.refs') FROM discovery_executions
           WHERE project=? AND source=? AND id=? AND operation='scan' AND state='complete'
           AND release IS NULL AND json_array_length(data,'$.patterns')=0
           AND coalesce(json_extract(data,'$.verdict'),'unknown')='unknown'""",
        (*outcomes.location(cfg), key),
    ).fetchone()
    if not row or not row[1]:
        return {"unavailable": True}
    refs = json.loads(row[1])
    if not refs or len(refs) != row[0] or len(refs) > discovery.batch_size(cfg):
        return {"unavailable": True}
    try:
        available, _ = discovery.selected_rows(db, cfg, refs, recheck=True)
        examples = discovery.read_exchanges(cfg, app.history, [available[r] for r in refs])
        body, context, matches = discovery.request(cfg, examples, {})
    except Problem:
        return {"unavailable": True}
    rows = {ex["id"]: available[ref] for ex, ref in zip(examples, refs, strict=True)}
    result = replay(cfg["connection"], body)
    labels, _, _, _ = discovery.parse_scan(db, cfg, context, rows, matches, result)
    return {"positions": [i for i, ex in enumerate(examples, 1) if labels.get(ex["id"])]}


def run_one(app, state, send, now):
    case = next((c for c in state["investigations"] if "task" in c), None)
    if not case or not automatic.experiments(app.config["schedule"]):
        return
    task = case.pop("task")
    saved = []
    app.automatic_total = 1
    app.stop_scan.clear()
    try:
        replay = evaluation_watch.incremental(app, saved, send, now)
        if isinstance(task, int):
            case["rechecks"][str(task)] = recheck(app, task, replay)
        else:
            case["tests"][task] = audit_cases.passes(app.config, "scan", task, replay)
        with app.db:
            if saved:
                case["requests"] = case.get("requests", 0) + 1
            save(app.db, app.config, now(), case)
            automatic.pause(
                app.db,
                app.config["project"],
                "Stopped after this request." if app.stop_scan.is_set() else None,
            )
    except Problem as exc:
        raise Problem(f"Investigation paused. {exc}") from exc
    finally:
        app.active_scan = None


def result(db, cfg, study):
    row = db.execute(
        "SELECT state,data FROM improvement_studies WHERE id=? AND project=? AND source=?",
        (study, *outcomes.location(cfg)),
    ).fetchone()
    return (row[0], json.loads(row[1])) if row else ("missing", {})


def adopted(db, cfg, case):
    if not case["attempts"] or case.get("adoption"):
        return
    status, study = result(db, cfg, case["attempts"][-1])
    if status != "supported":
        return
    event, _, data = journal.latest(db, cfg, "settings")
    track = (data or {}).get("tracking", {})
    if (
        event > case["id"]
        and track.get("before") == study["scope"]
        and data["candidate"] == study["candidate"]
        and track["after"] == outcomes.identity(cfg)
    ):
        case.update(adoption=event, boundary=track["boundary"], scope=track["after"])


def comparison(case):
    return {
        "key": f"investigation-{case['id']}-{len(case['attempts'])}",
        "title": "Scan · Recover missed feedback",
        "job": "scan",
        "goal": case["goal"],
        "evidence": case["evidence"],
        "examples": case["examples"],
        "sample_size": len(case["examples"]),
        "issue": None if case["tests"]["missed"] else "missed",
        "target": "recall",
        "investigation": case["id"],
    }


def follow(db, cfg, state, schedule_study):
    """Drive investigations from recorded evidence, including after an objective retires."""
    cases = recent(db, cfg)
    for item in state["plan"]:
        if "review_id" in item:
            previous = cases.get(item["key"])
            if not previous or previous["id"] < item["review_id"]:
                with db:
                    cases[item["key"]] = begin(db, cfg, item, item["review_id"], state["checked"])
    ranks = {g["id"]: i for i, g in enumerate(state["mandate"]["goals"])}
    state["investigations"] = sorted(cases.values(), key=lambda c: ranks[c["goal"]])
    state["investigation_sources"] = {}
    for case in state["investigations"]:
        previous = dict(case)
        adopted(db, cfg, case)
        status, action = step(db, cfg, case, state)
        if status == "Testing" and "task" not in case:
            tries = case["attempts"]
            outcome = result(db, cfg, tries[-1])[0] if tries else None
            if outcome in ("ready", "testing"):
                schedule_study(case, tries[-1])
                action = f"Study #{tries[-1]} is comparing the proposed change with the baseline."
            elif outcome == "supported":
                schedule_study(case, tries[-1])
                status, action = (
                    ("Supported", f"Study #{tries[-1]} passed. Self-Improvement adopts it next.")
                    if automatic.adopts(cfg["schedule"])
                    else (
                        "Needs approval",
                        f"Study #{tries[-1]} passed synthetic tests. Adopt it in Experiments.",
                    )
                )
            elif len(tries) < 2 and outcome in (None, "rejected", "inconclusive"):
                study = schedule_study(case, None)
                case["attempts"] = [*tries, study]
                action = f"Study #{study} will test a change against the baseline."
                if tries:
                    action = f"Study #{tries[-1]} was {outcome}. Seek a different change in study #{study}."
            else:
                status, action = (
                    "Blocked",
                    f"Study #{tries[-1]} was {outcome}. No further automatic attempts.",
                )
        case.update(status=status, action=action)
        # A new group of empty scans can become eligible while a comparison
        # or its live follow-up is still in progress. Keep that work visible.
        if status in ("Investigating", "Testing", "Supported", "Needs approval") or (
            status == "Monitoring" and case.get("adoption")
        ):
            for item in state["plan"]:
                if item["key"] == case["key"] and item.pop("review_pending", False):
                    item["review_deferred"] = True
        if previous != case:
            with db:
                save(db, cfg, state["checked"], case)
        for row in case.get("ratings", []):
            refs = db.execute(
                """SELECT json_extract(data,'$.refs') FROM discovery_executions
                   WHERE id=? AND project=? AND source=?""",
                (row["id"], *outcomes.location(cfg)),
            ).fetchone()
            if refs and refs[0]:
                state["investigation_sources"][str(row["id"])] = json.loads(refs[0])

"""Compare live Discovery requests locally. Never grant or extend a rollout."""

import json
from datetime import datetime, timedelta

from . import discovery_harness as harness
from . import evaluation_watch, journal, live_audit, outcomes

COLUMNS = """id, state, units, seconds, json_extract(data,'$.tokens') AS tokens,
             json_extract(data,'$.verdict') AS verdict,
             (SELECT issue FROM discovery_audits WHERE execution=discovery_executions.id) AS audit,
             (SELECT count(*) FROM discovery_actions WHERE execution=discovery_executions.id
              AND action IN ('Edited step','Reopened')) AS corrections,
             (SELECT count(*) FROM discovery_actions WHERE execution=discovery_executions.id
              AND action='recurred') AS recurred"""


def measure(rows):
    completed = [r for r in rows if r["state"] == "complete"]
    met = sum(r["verdict"] == "met" for r in completed)
    missed = sum(r["verdict"] == "missed" for r in completed)
    flagged = [
        r["id"]
        for r in rows
        if r["state"] != "complete" or r["verdict"] == "missed" or r["corrections"] or r["recurred"]
    ]
    return {
        "flagged": sorted(flagged, reverse=True)[:3],
        "requests": len(rows),
        "corrections": sum(r["corrections"] for r in completed),
        "recurred": sum(r["recurred"] for r in completed),
        "units": sum(r["units"] for r in completed),
        "failed": len(rows) - len(completed),
        "met": met,
        "missed": missed,
        "unknown": len(completed) - met - missed,
        "audited": sum(r["audit"] is not None for r in completed),
        "audit_flags": sum(r["audit"] not in (None, "clear") for r in completed),
        "seconds": sum(r["seconds"] for r in rows)
        if rows and all(r["seconds"] is not None for r in rows)
        else None,
        "tokens": sum(r["tokens"] for r in rows)
        if rows and all(r["tokens"] is not None for r in rows)
        else None,
    }


def batches(db, cfg, since):
    for key, created, phase, raw in db.execute(
        """SELECT id,created,state,data FROM discovery_pilots WHERE project=? AND source=?
           AND created>=? AND state IN ('trial','deployed','reverted','expired') ORDER BY id DESC""",
        (*outcomes.location(cfg), since),
    ):
        plan = json.loads(raw)
        if not any(event["state"] == "trial" for event in plan["events"]):
            continue
        baseline = db.execute(
            f"""SELECT {COLUMNS} FROM discovery_executions
                WHERE id IN (SELECT value FROM json_each(?)) AND project=? AND source=?
                AND operation='scan' AND release IS NULL""",
            (json.dumps(plan["executions"]), *outcomes.location(cfg)),
        ).fetchall()
        live = db.execute(
            f"""SELECT {COLUMNS} FROM discovery_executions
                WHERE operation='scan' AND release=? AND project=? AND source=? AND state!='running'""",
            (key, *outcomes.location(cfg)),
        ).fetchall()
        yield {
            "key": f"trial-{key}",
            "trial": key,
            "title": f"Batch trial #{key} · {plan['base']} → {plan['size']} exchanges",
            "created": created,
            "phase": phase,
            "reason": plan["events"][-1]["reason"],
            "job": "scan",
            "baseline": measure(baseline),
            "live": measure(live),
        }


def settings(db, cfg, since):
    # IDs distinguish repeated adoptions and requests in the same second.
    current = outcomes.identity(cfg)
    end = None
    for key, created, raw in db.execute(
        """SELECT id,created,data FROM evolution_events WHERE project=? AND source=?
           AND kind='settings' AND created>=? ORDER BY id DESC""",
        (*outcomes.location(cfg), since),
    ):
        data = json.loads(raw)
        track = data.get("tracking")
        if not track:
            continue
        boundary = track["boundary"]
        phase = "active" if track["after"] == current else "inactive"
        if end is not None:
            phase = "superseded"
        for job, fields in evaluation_watch.SETTINGS.items():
            changes = [
                f"{harness.LIMITS[field][0]} {pair[0]} → {pair[1]}"
                for field, pair in data["changes"].items()
                if field in fields
            ]
            if not changes:
                continue
            baseline = db.execute(
                f"""SELECT {COLUMNS} FROM discovery_executions WHERE scope=? AND operation=?
                    AND release IS NULL AND state!='running' AND id<=? AND started>=?
                    ORDER BY id DESC LIMIT 20""",
                (
                    track["before"],
                    job,
                    boundary,
                    (datetime.fromisoformat(created) - timedelta(days=30)).isoformat(),
                ),
            ).fetchall()
            live = db.execute(
                f"""SELECT {COLUMNS} FROM discovery_executions WHERE scope=? AND operation=?
                    AND release IS NULL AND state!='running' AND id>? AND (? IS NULL OR id<=?)""",
                (track["after"], job, boundary, end, end),
            ).fetchall()
            watches = []
            for watch in track.get("watches", []):
                if watch["job"] != job:
                    continue
                examples = [
                    r["id"]
                    for r in live
                    if r["audit"] == watch["issue"]
                    and live_audit.corroborated(
                        r["audit"], r["verdict"], r["corrections"], r["recurred"]
                    )
                ]
                watches.append(
                    {
                        "issue": watch["issue"],
                        "study": watch["study"],
                        "examples": sorted(examples, reverse=True)[:3],
                    }
                )
            yield {
                "watches": watches,
                "key": f"settings-{key}-{job}",
                "title": f"{job.capitalize()} · " + ", ".join(changes),
                "created": created,
                "phase": phase,
                "job": job,
                "baseline": measure(baseline),
                "live": measure(live),
            }
        end = boundary


def overhead(check):
    base, live = check["baseline"], check["live"]
    if min(base["requests"], live["requests"]) < 3 or base["failed"] or live["failed"]:
        return
    scan = check["job"] == "scan"
    divisor = "units" if scan else "requests"
    unit = "exchange" if scan else "request"
    for field, label, margin in (("seconds", "time", 0.1), ("tokens", "reported tokens", 0)):
        if base[field] is None or live[field] is None:
            continue
        before = base[field] / base[divisor]
        after = live[field] / live[divisor]
        if after > max(before * 1.5, before + margin):
            yield f"{label} per {unit}"


def regression(check):
    live = check["live"]
    if live["missed"] or live["failed"]:
        return "Check missed goals and failed requests in Evolution history."
    if live["corrections"] or live["recurred"]:
        return "Inspect linked corrections or recurrences in Evolution history before crediting a gain."
    if increases := list(overhead(check)):
        measures = " and ".join(increases)
        return f"Check the increase in {measures} against the workload."


def higher_goal_rate(check):
    base, live = check["baseline"], check["live"]
    return (
        all(s["requests"] >= 3 and not s["failed"] and not s["unknown"] for s in (base, live))
        and base["missed"] > 0
        and not live["missed"]
    )


def verdict(check):
    base, live = check["baseline"], check["live"]
    if check["phase"] == "reverted":
        return "Reverted", check["reason"]
    if check["phase"] == "expired":
        return "Expired", check["reason"]
    if check["phase"] in ("inactive", "superseded"):
        return "Inactive", "The active configuration changed. Earlier results remain available."
    if any(w["examples"] for w in check.get("watches", [])):
        return (
            "Review",
            "A corroborated audit defect returned. Check the investigation in Direction.",
        )
    if reason := regression(check):
        return "Review", reason
    if live["requests"] < 3 or live["unknown"]:
        return (
            "Observing",
            "Quality is unknown until at least three requests complete and all are rated.",
        )
    if higher_goal_rate(check):
        return (
            "Higher goal rate",
            "All live requests met their goals. Continue monitoring for later corrections.",
        )
    if check["job"] != "scan":
        return (
            "Observing",
            "No improvement in goal attainment established against the earlier requests.",
        )
    if (
        base["requests"]
        and not base["failed"]
        and live["requests"] * base["units"] < base["requests"] * live["units"]
    ):
        return (
            "Fewer requests",
            "Fewer calls per exchange with all live goals met. Continue monitoring.",
        )
    return "Observing", "No reduction in calls per exchange observed yet."


def observe(db, cfg, stamp, trials=()):
    since = (datetime.fromisoformat(stamp) - timedelta(days=30)).isoformat()
    checks = [*settings(db, cfg, since), *batches(db, cfg, since), *trials]
    with db:
        for check in checks:
            if "status" not in check:
                check["status"], check["action"] = verdict(check)
            previous = db.execute(
                """SELECT data FROM evolution_events WHERE project=? AND source=?
                   AND kind='followup' AND json_extract(data,'$.check.key')=? ORDER BY id DESC LIMIT 1""",
                (*outcomes.location(cfg), check["key"]),
            ).fetchone()
            last = json.loads(previous["data"])["check"] if previous else {}
            if any(last.get(k) != check[k] for k in ("status", "phase", "action")) or last.get(
                "watches", []
            ) != check.get("watches", []):
                check["updated"] = stamp
                journal.record(
                    db,
                    cfg,
                    stamp,
                    "followup",
                    check["title"] + " · " + check["status"],
                    {"check": check},
                )
            else:
                check["updated"] = last["updated"]
    return sorted(checks, key=lambda c: c["updated"], reverse=True)

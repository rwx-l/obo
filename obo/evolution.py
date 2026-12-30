"""Plan Discovery improvements from local evidence under an operator mandate."""

import json
from collections import Counter
from datetime import datetime, timedelta

from . import (
    automatic,
    comparison,
    evaluation_watch,
    followup,
    history_trial,
    improvements,
    journal,
    live_audit,
    outcomes,
    pilot,
    problem_review,
)
from .common import require

GOALS = {
    "quality": "Improve accuracy and reliability",
    "effort": "Reduce human intervention",
    "capability": "Expand agent capabilities",
    "cost": "Reduce unnecessary computation",
    "speed": "Improve execution speed",
}


def mandate(db, cfg):
    revision, created, goals = journal.latest(db, cfg, "mandate")
    return {
        "revision": revision,
        "created": created,
        "goals": goals or [{"id": key, "enabled": True} for key in GOALS],
    }


def save(db, cfg, stamp, revision, goals):
    current = mandate(db, cfg)
    require(
        type(revision) is int and revision == current["revision"], "Priorities changed. Refresh."
    )
    require(
        isinstance(goals, list)
        and len(goals) == len(GOALS)
        and all(
            isinstance(g, dict)
            and g.keys() == {"id", "enabled"}
            and isinstance(g["id"], str)
            and type(g["enabled"]) is bool
            for g in goals
        )
        and {g["id"] for g in goals} == GOALS.keys()
        and any(g["enabled"] for g in goals),
        "Keep all five priorities and enable at least one.",
    )
    if goals != current["goals"]:
        with db:
            journal.record(db, cfg, stamp, "mandate", "Priorities revised", goals)


CRITERIA = {
    "quality": "Reduce misses or failures on comparable requests without a benchmark regression.",
    "effort": "Reduce repeat edits and reopenings without increasing recurrence.",
    "capability": "Retain the omitted context and improve recall without reducing precision.",
    "cost": "Use fewer requests in every replay with exact grouping and within the latency limit.",
    "speed": "Reduce time per exchange without more failures or missed goals.",
}


def opportunities(db, cfg, review, counts, audit, followups):
    yield from live_audit.objectives(audit["results"], followups)
    yield from review["suggestions"]
    stamp = review["checked"]
    confirmed = counts.get("Confirmed", 0)
    if confirmed:
        yield {
            "key": "integrity",
            "goal": "quality",
            "title": "Repair confirmed asset issues",
            "evidence": f"{confirmed} confirmed findings in the local integrity report.",
            "action": "Inspect the affected assets in Library and rerun integrity checks.",
            "criteria": "Clear the confirmed findings and check the affected operations.",
        }

    since = (datetime.fromisoformat(stamp) - timedelta(days=30)).isoformat()
    yield from problem_review.scan_gap(db, cfg, since)
    edits, reopened, findings, latest = db.execute(
        """SELECT count(*),sum(action='Reopened'),count(DISTINCT pattern),max(id)
           FROM discovery_actions WHERE project=? AND source=? AND created>=?
           AND action IN ('Edited step','Reopened')""",
        (*outcomes.location(cfg), since),
    ).fetchone()
    if edits >= 2:
        yield {
            "key": "edits",
            "goal": "effort",
            "title": "Reduce repeated manual corrections",
            "evidence": f"{edits - reopened} next-step edits and {reopened} reopenings across {findings} findings in 30 days.",
            "diagnostics": {
                "step_edits": edits - reopened,
                "reopenings": reopened,
                "findings": findings,
            },
            "last_action": latest,
            "action": "Compare the decisions in Evolution history for a shared requirement to test.",
        }

    rows = db.execute(
        """SELECT seconds/units,id,units FROM discovery_executions
           WHERE scope=? AND operation='scan' AND state='complete' AND units>0
           AND release IS NULL AND started>=? ORDER BY id DESC LIMIT 10""",
        (outcomes.identity(cfg), since),
    ).fetchall()
    if len(rows) == 10:
        recent = sum(r[0] for r in rows[:5]) / 5
        prior = sum(r[0] for r in rows[5:]) / 5
        if recent > max(prior * 1.5, prior + 0.1):
            yield {
                "key": "latency",
                "goal": "speed",
                "job": "scan",
                "title": "Investigate slower scans",
                "examples": [r[1] for r in rows],
                "diagnostics": {
                    "operation": "scan",
                    "requests_per_group": 5,
                    "earlier_seconds_per_exchange": round(prior, 3),
                    "recent_seconds_per_exchange": round(recent, 3),
                    "earlier_exchanges": sum(r[2] for r in rows[5:]),
                    "recent_exchanges": sum(r[2] for r in rows[:5]),
                },
                "evidence": f"Mean seconds per exchange rose from {prior:.2f} to {recent:.2f} across two groups of five scans.",
                "action": "Replay equivalent batches and compare input size and provider time.",
            }

    row = db.execute(
        """SELECT id,state,data FROM discovery_pilots WHERE project=? AND source=?
           ORDER BY id DESC LIMIT 1""",
        outcomes.location(cfg),
    ).fetchone()
    if row and row["state"] in (*pilot.ACTIVE, "passed"):
        data = json.loads(row["data"])
        yield {
            "key": "batch",
            "goal": "cost",
            "job": "scan",
            "title": "Scan · Test larger batches",
            "trial": row["id"],
            "status": {"passed": "Evaluated", "trial": "In trial", "deployed": "Monitoring"}[
                row["state"]
            ],
            "evidence": f"Trial #{row['id']} · {data['base']} to {data['size']} exchanges. "
            + data["events"][-1]["reason"],
            "action": "Review the replay results and rollout in Evolution experiments.",
            "criteria": "Monitor larger batches for failures, missed goals and excess latency.",
        }


def transition(old, new):
    if not new:
        return "Retired"
    if new.get("reopens") and new["enabled"] and (not old or not old.get("reopens")):
        return "Reopened"
    if not old:
        return "Opened" if new["enabled"] else "Suspended"
    if old["enabled"] != new["enabled"]:
        return "Resumed" if new["enabled"] else "Suspended"
    if old["rank"] != new["rank"]:
        return "Reprioritised"
    return "Updated"


def usage(runs):
    tokens = [r["tokens"] for r in runs]
    return {
        "runs": len(runs),
        "requests": sum(r["requests"] for r in runs),
        "seconds": sum(r["seconds"] for r in runs),
        "tokens": None if None in tokens else sum(tokens),
    }


def apply_results(cfg, item, runs):
    if "settings" not in item:
        return
    before = comparison.snapshot(cfg)["version"]
    after = comparison.snapshot({**cfg, "discovery": item["settings"]})["version"]
    matches = [
        r
        for r in runs
        if r.get("scope") == evaluation_watch.scope(cfg)
        and r.get("baseline") == before
        and r["candidate"] == after
    ]
    if not matches:
        return
    item["usage"] = usage(matches)
    if matches[0]["failed"]:
        item["status"] = "Regression"
        item["action"] = "Review the regressions before trying another configuration."
        if len(matches) > 1 and matches[1]["failed"]:
            item["enabled"] = False
            item["action"] = "Two consecutive comparisons regressed. Reconsider the proposal."
    else:
        item["status"] = "Evaluated"
        item["action"] = (
            "No measured regression. Check whether the replay tested the intended benefit before adopting."
        )


def observe(db, cfg, review, counts):
    policy = mandate(db, cfg)
    priorities = {g["id"]: (i, g["enabled"]) for i, g in enumerate(policy["goals"], 1)}
    stamp = review["checked"]
    since = (datetime.fromisoformat(stamp) - timedelta(days=30)).isoformat()
    runs = [
        {**json.loads(row["data"]), "title": row["title"]}
        for row in db.execute(
            """SELECT title,data FROM evolution_events WHERE project=? AND source=?
               AND kind='experiment' AND created>=? ORDER BY id DESC""",
            (*outcomes.location(cfg), since),
        )
    ]
    items = {}
    audit = live_audit.panel(db, cfg, stamp)
    followups = followup.observe(db, cfg, stamp, history_trial.checks(db, cfg, stamp))
    discussion_usage = review["discussion_usage"]
    work = list(opportunities(db, cfg, review, counts, audit, followups))
    # Explore longer histories only in spare capacity, after observed problems and batch work.
    if automatic.experiments(cfg["schedule"]) and not any("job" in item for item in work):
        work.extend(improvements.context_checks(cfg, discussion_usage, long_discussion=True))
    for item in work:
        rank, enabled = priorities[item["goal"]]
        items[item["key"]] = {
            "rank": rank,
            "enabled": enabled,
            "status": "Proposed"
            if "settings" in item or item["key"] == "batch"
            else "Investigating",
            "criteria": CRITERIA[item["goal"]],
            **item,
        }
        objective = items[item["key"]]
        apply_results(cfg, objective, runs)
        if item.get("trial"):
            matches = [r for r in runs if r.get("trial") == item["trial"]]
            if matches:
                objective["usage"] = usage(matches)
    ordered = sorted(items.values(), key=lambda i: i["rank"])
    previous = journal.latest(db, cfg, "plan")[2] or {}
    current = {
        "scope": outcomes.identity(cfg),
        "version": review["version"],
        "revision": policy["revision"],
        "items": items,
    }
    if current != previous:
        with db:
            before = previous.get("items", {})
            for key in dict.fromkeys([*before, *items]):
                old, new = before.get(key), items.get(key)
                if new != old:
                    journal.record(
                        db,
                        cfg,
                        stamp,
                        "objective",
                        transition(old, new),
                        {
                            "objective": new or old,
                            "revision": policy["revision"],
                            "version": review["version"],
                        },
                    )
            journal.record(db, cfg, stamp, "plan", "Plan checked", current)
    state = {
        "discussion_usage": discussion_usage,
        "discussion_offer": history_trial.offer(db, cfg, discussion_usage),
        "audit": audit,
        "followups": followups,
        "mandate": policy,
        "labels": GOALS,
        "checked": stamp,
        "version": review["version"],
        "plan": [i for i in ordered if i["enabled"]],
        "suspended": [i for i in ordered if not i["enabled"]],
    }
    problem_review.prepare(db, cfg, state)
    return {**state, **assess(db, cfg, state, runs)}


def progress(db, cfg, stamp):
    end = datetime.fromisoformat(stamp).date() + timedelta(days=1)
    weeks = []
    for _ in range(4):
        start = end - timedelta(days=7)
        period = outcomes.period(db, cfg, start, end)
        rows = period["operations"]
        actions = period["actions"]
        scan = next((row for row in rows if row["operation"] == "scan"), None)
        weeks.append(
            {
                "start": start.isoformat(),
                "actions": sum(actions.values()),
                "worked": actions.get("worked", 0),
                "recurred": actions.get("recurred", 0),
                "seconds": scan["seconds"] / scan["units"] if scan and scan["units"] else None,
                **{
                    key: sum(row[key] for row in rows)
                    for key in ("attempts", "met", "missed", "failed")
                },
            }
        )
        end = start
    return weeks


def assess(db, cfg, state, runs):
    stamp = state["checked"]
    effort = {key: usage([r for r in runs if r["goal"] == key]) for key in GOALS}
    failures = Counter(
        (r["title"], r["candidate"], r["suite"], r["model"]) for r in runs if r.get("failed")
    )

    weeks = progress(db, cfg, stamp)
    results = evaluation_watch.results(db, cfg)
    covered = sum(bool(r["result"]) for r in results)
    notes = []
    if covered < len(evaluation_watch.SETTINGS):
        notes.append(
            f"Current synthetic scores cover {covered} of {len(evaluation_watch.SETTINGS)} operations. Small replays cannot establish live accuracy."
        )
    if not (weeks[0]["met"] + weeks[0]["missed"]):
        notes.append("No live requests rated this week. Goal attainment is unknown.")
    if weeks[0]["recurred"]:
        notes.append(
            f"{weeks[0]['recurred']} recurrences reported this week. Review the fixes before counting sustained gains."
        )
    for (title, version, _, _), n in failures.items():
        if n >= 2:
            notes.append(
                f"Repeated weak results for {title} ({version[:8]}) in {n} runs. Revisit the approach before retrying."
            )
    lead = next(g["id"] for g in state["mandate"]["goals"] if g["enabled"])
    spent = sum(t["requests"] for t in effort.values())
    largest = max(effort, key=lambda k: effort[k]["requests"])
    if spent and largest != lead and effort[largest]["requests"] > spent / 2:
        notes.append(
            f"{effort[largest]['requests']} of {spent} experiment requests went to “{GOALS[largest]}”. The current first priority is “{GOALS[lead]}”."
        )
    if state["plan"]:
        focus = state["plan"][0]["goal"]
        if spent and not effort[focus]["runs"]:
            notes.append(
                f"No completed experiment for the leading active objective’s priority “{GOALS[focus]}” in 30 days."
            )
    if not notes:
        notes.append(
            "No flags from the available checks. Verify outcomes against later live requests."
        )
    last = journal.latest(db, cfg, "assessment")
    if (
        not last[1]
        or last[2]["notes"] != notes
        or datetime.fromisoformat(stamp) - datetime.fromisoformat(last[1]) >= timedelta(days=7)
    ):
        with db:
            journal.record(
                db,
                cfg,
                stamp,
                "assessment",
                "Improvement review",
                {"notes": notes, "revision": state["mandate"]["revision"]},
            )
    return {
        "progress": weeks,
        "effort": effort,
        "assessment": notes,
        "evaluations": [
            {"job": r["job"], "done": r["done"], "total": r["total"], "result": r["result"]}
            for r in results
        ],
    }


def panel(db, cfg, state):
    history = [
        {**dict(row), "data": json.loads(row["data"])}
        for row in db.execute(
            """SELECT id,created,kind,title,data FROM evolution_events
               WHERE project=? AND source=? AND kind!='plan' ORDER BY id DESC""",
            outcomes.location(cfg),
        )
    ]
    for event in history:
        if event["kind"] == "settings":
            event["data"].pop("tracking", None)
        if event["kind"] == "experiment":
            event["data"].pop("scope", None)
    return {**state, "history": history}

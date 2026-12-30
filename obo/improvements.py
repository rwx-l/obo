"""Periodic local Discovery review. No provider calls, file writes or adoption."""

import json
from datetime import datetime, timedelta

from . import automatic, benchmark, comparison, discovery, evaluation_watch, outcomes
from . import discovery_harness as harness
from .common import Problem, digest

STALE = "Discovery settings or evidence changed. Refresh Evolution."


def batch_signal(db, cfg, now):
    """Full scheduled scans that left exchanges waiting suggest a larger batch."""
    size = discovery.batch_size(cfg)
    if not cfg["connection"] or not 6 <= size < 24:
        return None
    # Use only comparable, successful requests at the exact configured limit.
    rows = db.execute(
        """SELECT id, json_extract(data,'$.overflow') AS overflow
           FROM discovery_executions WHERE scope=? AND operation='scan' AND state='complete'
           AND release IS NULL AND units=? AND started>=? ORDER BY id DESC LIMIT 20""",
        (
            outcomes.identity(cfg),
            size,
            (datetime.fromisoformat(now) - timedelta(days=30)).isoformat(),
        ),
    ).fetchall()
    if len(rows) < 2 or not any(r["overflow"] for r in rows):
        return None
    return {
        "signature": digest([outcomes.identity(cfg), [r["id"] for r in rows]]),
        "base": size,
        "size": min(24, 2 * size),
        "samples": len(rows),
        "splits": sum(bool(r["overflow"]) for r in rows),
    }


def discussion_usage(db, cfg, stamp):
    """How often would the next benchmark limit have changed a real request?"""
    current = harness.effective(cfg)["discussion_turns"]
    candidate = len(comparison.discussion_history(cfg))
    if current >= candidate:
        return None
    count, measured = discussion_sample(db, cfg, stamp, current, candidate)
    affected = [verdict for _, extra, verdict in measured if extra]
    return {
        "current": current,
        "candidate": candidate,
        "measured": len(measured),
        "affected": len(affected),
        "extra_turns": sum(extra for _, extra, _ in measured),
        "met": affected.count("met"),
        "missed": affected.count("missed"),
        "unknown": count - len(measured),
    }


def discussion_sample(db, cfg, stamp, current, candidate):
    since = (datetime.fromisoformat(stamp) - timedelta(days=30)).isoformat()
    rows = db.execute(
        """SELECT id, json_extract(data,'$.history_fit.limit'), json_extract(data,'$.history_fit.extra'),
                  json_extract(data,'$.verdict')
           FROM discovery_executions WHERE scope=? AND operation='discussion'
           AND state='complete' AND release IS NULL AND started BETWEEN ? AND ?
           ORDER BY id DESC LIMIT 20""",
        (outcomes.identity(cfg), since, stamp),
    ).fetchall()
    measured = [
        (key, extra, verdict)
        for key, limit, extra, verdict in rows
        if limit == candidate and type(extra) is int and 0 <= extra <= candidate - current
    ]
    return len(rows), measured


def context_probes(cfg):
    history = comparison.discussion_history(cfg)

    def discussion(config):
        examples, _ = comparison.CASES["Citation rule"]
        request, _ = comparison.example_request(config, "discussion", examples, history=history)
        return len(json.loads(request["messages"][1]["content"])["previous"])

    def matching(config):
        previous = {str(i): (category, category) for i, category in enumerate(discovery.CLASSES)}
        _, _, matches = discovery.request(config, benchmark.examples([0]), previous)
        return len(matches)

    return (
        ("discussion_turns", len(history), discussion, "discussion", "earlier turns"),
        ("previous_pattern_limit", len(discovery.CLASSES), matching, "scan", "matching hints"),
    )


def context_checks(cfg, usage, *, long_discussion=False):
    """Measure what reaches a synthetic request before suggesting a larger limit."""
    local = {**cfg, "connection": cfg["connection"] or {"model": "local"}}
    settings = harness.effective(cfg)
    for field, limit, measure, job, units in context_probes(cfg):
        if long_discussion != (job == "discussion" and limit == len(comparison.HISTORY)):
            continue
        if settings[field] >= limit:
            continue
        explore = job == "discussion" and automatic.experiments(cfg.get("schedule", {}))
        if explore and not (usage and usage["affected"]):
            continue
        proposed = harness.validate({**settings, field: limit})
        before = measure(local)
        after = measure({**local, "discovery": proposed})
        if after > before:
            item = {
                "goal": "capability",
                "key": field,
                "job": job,
                "title": f"{job.capitalize()} · Test more context",
                "evidence": f"The same synthetic request included {before} of {limit} {units} "
                f"with the current setting and {after} with the proposal.",
                "action": f"Compare {harness.LIMITS[field][0].lower()} at {settings[field]} and "
                f"{limit}. Keeping more context can increase usage and share more history.",
            }
            if not explore:
                item["settings"] = proposed
            yield item


def live_checks(db, cfg, stamp):
    """Compare only recent requests from this project's current Discovery configuration."""
    since = (datetime.fromisoformat(stamp) - timedelta(days=30)).isoformat()
    scope = outcomes.identity(cfg)
    for job in harness.OPERATIONS:
        rows = db.execute(
            """SELECT id,state,units,json_extract(data,'$.verdict') AS verdict
               FROM discovery_executions WHERE scope=? AND operation=? AND started>=?
               AND release IS NULL AND state!='running' ORDER BY id DESC LIMIT 20""",
            (scope, job, since),
        ).fetchall()
        for issue, ids, action in (
            (
                "missed goals",
                [r["id"] for r in rows if r["verdict"] == "missed"],
                (
                    "Compare the cited requests under Evidence. Check for a shared gap in the "
                    "prompt or selected examples before changing the harness."
                ),
            ),
            (
                "failed requests",
                [r["id"] for r in rows if r["state"] == "failed"],
                (
                    "Check the connection and request limits first. Retry one failed case "
                    "before changing the prompt."
                ),
            ),
        ):
            if len(ids) >= 2:
                item: dict[str, object] = {
                    "key": f"{job}-{issue}",
                    "examples": ids[:3],
                    "sample_size": len(rows),
                    "goal": "quality",
                    "job": job,
                    "title": f"{job.capitalize()} · {len(ids)} {issue}",
                    "evidence": f"Among the last {len(rows)} comparable requests in 30 days. "
                    "Latest examples " + ", ".join(f"#{n}" for n in ids[:3]) + ".",
                    "action": action,
                }
                if issue == "failed requests":
                    item["diagnostics"] = {
                        "operation": job,
                        "failed_requests": len(ids),
                        "total_requests": len(rows),
                        "failed_units": sum(r["units"] for r in rows if r["state"] == "failed"),
                        "total_units": sum(r["units"] for r in rows),
                    }
                elif job == "discussion":
                    # A review can suggest a guidance edit for the planner to test.
                    item["diagnostics"] = {
                        "operation": job,
                        "missed_goals": len(ids),
                        "total_requests": len(rows),
                    }
                yield item


def review(db, cfg, stamp):
    suggestions = list(live_checks(db, cfg, stamp))
    usage = discussion_usage(db, cfg, stamp)
    try:
        suggestions.extend(context_checks(cfg, usage))
    except Problem as exc:
        suggestions.append(
            {
                "key": "context-error",
                "goal": "quality",
                "title": "Synthetic request check failed",
                "evidence": str(exc),
                "action": "Inspect the affected request in the integrity report.",
            }
        )
    # Reading existing scores is independent of permission to start a model run.
    for row in evaluation_watch.results(db, cfg):
        result = row["result"]
        if not result or not result["regressions"]:
            continue
        item = {
            "goal": "quality",
            "key": row["job"] + "-regression",
            "job": row["job"],
            "title": f"{row['job'].capitalize()} · Lower benchmark scores",
            "evidence": "Declined against the previous version on the same cases · "
            + ", ".join(metric.replace("_", " ") for metric in result["regressions"]),
            "action": "Compare the previous and current versions on the same examples.",
        }
        if row["changes"] == ["settings"]:
            previous = row["previous"]["components"]["settings"]
            item["settings"] = harness.validate({**harness.effective(cfg), **previous})
            item["action"] = "Retest the previous settings to see whether the scores recover."
            # Prefer the measured alternative over a second guess for the same operation.
            suggestions = [
                s for s in suggestions if s.get("job") != row["job"] or "settings" not in s
            ]
        suggestions.append(item)

    if plan := batch_signal(db, cfg, stamp):
        suggestions.append(
            {
                "key": "batch",
                "goal": "cost",
                "job": "scan",
                "title": "Scan · Test larger batches",
                "evidence": f"{plan['splits']} of {plan['samples']} full requests left exchanges waiting.",
                "action": f"Compare limits of {plan['base']} and {plan['size']} on held-out scans.",
            }
        )
    return {
        "checked": stamp,
        "discussion_usage": usage,
        "version": comparison.snapshot(cfg)["version"],
        "suggestions": suggestions,
    }

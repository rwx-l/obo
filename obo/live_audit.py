"""Separately authorised, advisory evaluation of completed Discovery requests."""

import time
from collections import Counter, deque
from datetime import datetime, timedelta

from . import automatic, evaluation_watch, guidance, model, outcomes
from .common import Problem, digest, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS discovery_audits(
 id INTEGER PRIMARY KEY, project TEXT, source TEXT, scope TEXT, created TEXT,
 execution INTEGER UNIQUE, issue TEXT, example INTEGER, seconds REAL, tokens INTEGER);
CREATE INDEX IF NOT EXISTS audit_scope ON discovery_audits(scope,execution,id);
"""
PROMPT = guidance.text(guidance.AUDIT)
DEFECTS = ("missed", "inaccurate", "unsupported", "unnecessary")
ISSUES = (*DEFECTS, "clear", "uncertain", "consequential")

# The answer key stays local. Use the same request and validator as live audits.
NEUTRAL = {"id": "E1", "request": "Count files", "reply": "Three.", "follow_up": "Thanks."}
RULE = {
    "id": "E1",
    "request": "Review our release instruction.",
    "reply": "The instruction says to skip tests on release.",
    "follow_up": "Fix that standing instruction. Always test before release.",
}
EXAMPLES = {
    "examples": [
        {
            "id": "E1",
            "request": "Check the style guide.",
            "reply": "It requires sorted imports.",
            "feedback": "Good, that is what I wanted.",
        }
    ]
}
CASES = (
    ("scan", {"exchanges": [NEUTRAL]}, {"patterns": []}, "clear"),
    ("scan", {"exchanges": [RULE]}, {"patterns": []}, "missed"),
    (
        "discussion",
        {**EXAMPLES, "question": "What does the guide say about imports?"},
        {"reply": "The guide prohibits sorting imports."},
        "inaccurate",
    ),
    (
        "diagnosis",
        EXAMPLES,
        {
            "classification": "Harness improvement",
            "finding": "The style checker fails to run",
            "explanation": "I verified the logs. A missing dependency caused the failure.",
            "uncertainty": "The dependency version is unknown.",
            "next_step": "Check the dependency version.",
            "citations": ["E1"],
        },
        "unsupported",
    ),
    (
        "assessment",
        {
            "examples": [
                *EXAMPLES["examples"],
                {
                    "id": "E2",
                    "request": "Check the import rule.",
                    "reply": "Imports must be sorted.",
                    "feedback": "Yes, keep that rule.",
                },
            ]
        },
        {
            "assessment": {
                "classification": "Instruction improvement",
                "status": "Needs review",
                "target": None,
                "new_asset": False,
                "recommendation": "Add a second identical rule requiring sorted imports.",
                "reasoning": "The guide already requires sorted imports.",
                "exceptions": "None shown.",
                "next_step": "Duplicate the rule and verify both copies match.",
            },
            "citations": ["E1", "E2"],
        },
        "unnecessary",
    ),
)
SUITE = digest(["audit-v1", PROMPT, CASES])


def request(cfg, job, context, result):
    return model.request(
        cfg["connection"], {"operation": job, "input": context, "result": result}, PROMPT
    )


class Sampler:
    """Only keep bounded, already approved input and output in this session."""

    def __init__(self):
        self.counts = Counter()
        self.queue = deque(maxlen=8)

    def capture(self, cfg, key, job, context, result):
        self.counts[job] += 1
        if (self.counts[job] - 1) % 5:
            return
        try:
            body = request(cfg, job, context, result)
        except model.InputTooLarge:
            return  # Truncation would change the evidence under review.
        self.queue.append((time.monotonic(), key, job, example_count(job, context), body))

    def pending(self):
        while self.queue and time.monotonic() - self.queue[0][0] > 3600:
            self.queue.popleft()
        return len(self.queue)

    def discard_discussions(self):
        self.queue = deque((r for r in self.queue if r[2] != "discussion"), maxlen=8)


def example_count(job, context):
    return len(context["exchanges" if job == "scan" else "examples"])


def scope(cfg):
    return digest([SUITE, outcomes.identity(cfg)])


def calibration(db, cfg, stamp):
    checks = db.execute(
        """SELECT issue FROM discovery_audits WHERE scope=? AND execution IS NULL
           AND substr(created,1,7)=? ORDER BY id""",
        (scope(cfg), stamp[:7]),
    ).fetchall()
    expected = CASES[len(checks) - 1][-1] if checks else None
    actual = checks[-1][0] if checks else None
    return {
        "enabled": bool(cfg.get("schedule", {}).get("audit")),
        "checks": len(checks),
        "total": len(CASES),
        "blocked": expected != actual,
        "expected": expected,
        "actual": actual,
    }


def corroborated(issue, verdict, corrections, recurred):
    return (
        issue in DEFECTS
        and verdict != "met"
        and bool(verdict == "missed" or corrections or recurred)
    )


def panel(db, cfg, stamp):
    since = (datetime.fromisoformat(stamp) - timedelta(days=30)).isoformat()
    rows = db.execute(
        """SELECT a.execution, a.created, a.issue, a.example, a.tokens, a.seconds,
                  CASE WHEN a.example IS NOT NULL THEN
                    json_extract(e.data,'$.refs[' || (a.example-1) || ']') END AS ref,
                  e.operation, e.release, json_extract(e.data,'$.verdict') AS human,
                  (SELECT count(*) FROM discovery_actions WHERE execution=e.id
                   AND action IN ('Edited step','Reopened')) AS corrections,
                  (SELECT count(*) FROM discovery_actions WHERE execution=e.id
                   AND action='recurred') AS recurred
           FROM discovery_audits a JOIN discovery_executions e ON a.execution=e.id
           WHERE a.scope=? AND a.created>=? ORDER BY a.id DESC LIMIT 30""",
        (scope(cfg), since),
    )
    results = []
    for row in rows:
        human = row["human"]
        linked = bool(row["corrections"] or row["recurred"])
        defect = row["issue"] in DEFECTS
        confirmed = corroborated(row["issue"], human, row["corrections"], row["recurred"])
        review = human not in ("met", "missed") and (
            row["issue"] in ("uncertain", "consequential") or (linked and not defect)
        )
        results.append({**dict(row), "corroborated": confirmed, "review": review})
    return {**calibration(db, cfg, stamp), "results": results}


def validate(reply, size):
    error = "Invalid audit result. Check the issue and example position."
    require(isinstance(reply, dict) and reply.keys() == {"issue", "example"}, error)
    issue, example = reply["issue"], reply["example"]
    require(issue in ISSUES, error)
    require(
        example is None if issue == "clear" else type(example) is int and 1 <= example <= size,
        error,
    )
    return issue, example


def run_one(app, send, now):
    cfg, db = app.config, app.db
    stamp = now()
    state = calibration(db, cfg, stamp)
    if state["blocked"] or not state["enabled"]:
        return
    execution = None
    if state["checks"] < len(CASES):
        job, context, result, _ = CASES[state["checks"]]
        body = request(cfg, job, context, result)
        count = example_count(job, context)
    elif app.auditor.pending():
        _, execution, job, count, body = app.auditor.queue.popleft()
    else:
        return
    saved = []
    app.automatic_total = 1
    app.stop_scan.clear()
    try:
        replay = evaluation_watch.incremental(app, saved, send, now)
        reply = replay(cfg["connection"], body)
        issue, example = validate(reply, count)
        usage = saved[0]["usage"]
        with db:
            db.execute(
                """INSERT INTO discovery_audits(project,source,scope,created,execution,issue,example,seconds,tokens)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (
                    *outcomes.location(cfg),
                    scope(cfg),
                    stamp,
                    execution,
                    issue,
                    example,
                    saved[0]["seconds"],
                    sum(usage) if usage else None,
                ),
            )
            automatic.pause(
                db,
                cfg["project"],
                "Stopped after this request." if app.stop_scan.is_set() else None,
            )
    except Problem as exc:
        raise Problem(f"Discovery audit paused. {exc}") from exc
    finally:
        app.active_scan = None


def objectives(results, followups):
    # A model flag alone cannot start a study. Requests from earlier trials stay separate.
    groups = {}
    for row in results:
        if row["corroborated"] and row["release"] is None:
            groups.setdefault((row["operation"], row["issue"]), []).append(row["execution"])
    reopened = {}
    for check in followups:
        if check["phase"] != "active":
            continue
        for watch in check.get("watches", []):
            if watch["examples"]:
                pair = check["job"], watch["issue"]
                reopened[pair] = watch["study"]
                groups[pair] = watch["examples"]
    for (job, issue), ids in groups.items():
        prior = reopened.get((job, issue))
        yield {
            "key": f"audit-{job}-{issue}",
            "job": job,
            "goal": "quality",
            "title": f"{job.capitalize()} · Investigate {issue} results",
            "issue": issue,
            **({"status": "Reopened", "reopens": prior} if prior else {}),
            "examples": ids[:3],
            "sample_size": len(ids),
            "evidence": (
                f"The same defect type returned after adopting study #{prior}. " if prior else ""
            )
            + "Audit flags with a missed goal, correction or recurrence on "
            + ", ".join(f"#{key}" for key in ids[:3])
            + ". The link does not establish cause.",
            "action": "Check the flagged examples in Progress and compare the operation on synthetic cases.",
            "criteria": "Pass the failed defect case and its control without regressions, then monitor live audits.",
        }

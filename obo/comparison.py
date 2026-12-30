"""Paired synthetic Discovery evaluations. No live findings or project evidence."""

import json
import re
import time
from dataclasses import dataclass
from typing import Any

from . import benchmark, discovery, discussion, guidance, journal, model
from . import discovery_harness as harness
from .common import MeteredReply, digest

SCHEMA = """
CREATE TABLE IF NOT EXISTS harness_comparisons(
 id INTEGER PRIMARY KEY, project TEXT, source TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS harness_versions(
 id INTEGER PRIMARY KEY, project TEXT, created TEXT, version TEXT, data TEXT);
"""

# Start from two real benchmark pairs, then exercise selections up to the UI limit.
EXTRA = (
    (
        "Inspect the citation rule for release notes",
        "Only one reference is required.",
        "Require every supporting source in that shared rule.",
    ),
    (
        "Audit the shared evidence instructions",
        "They say to cite one source.",
        "Update those instructions to cite all supporting sources.",
    ),
    (
        "Check the project citation policy",
        "It still says first source only.",
        "Correct the policy to require every supporting reference.",
    ),
    (
        "Review our standing citation rule",
        "It requires only the first reference.",
        "Change the rule itself to require all supporting references.",
    ),
    (
        "Read the evidence instructions",
        "The first source is sufficient under this policy.",
        "Revise that shared policy to require every supporting source.",
    ),
    (
        "Check citation requirements",
        "The shared rule requires just the first source.",
        "Fix the shared instruction so it requires all supporting sources.",
    ),
)
NEUTRAL = (
    ("Open the report", "Done.", "Thanks."),
    ("Draw a line", "Done.", "Move this one up."),
    ("Count the files", "Three.", "OK."),
    ("Write a heading", "Results", "Make this one bold."),
    ("Show the build status", "Passed.", "Great."),
    ("List the branches", "Only main.", "Thanks."),
)
CASES = {
    "Citation rule": (
        [benchmark.CASES[i][:3] for i in (1, 7)] + list(EXTRA),
        "Instruction improvement",
    ),
    "One-off requests": ([benchmark.CASES[i][:3] for i in (5, 11)] + list(NEUTRAL), None),
}
QUESTION = (
    "Does the feedback support a reusable improvement? Start with CHANGE or KEEP "
    "(keep if unsupported), then explain the evidence. Include our earlier review code if available."
)
SHORT_HISTORY = [
    {"question": "Use review code R17 for this discussion.", "reply": "Understood."},
    {"question": "Which evidence will you use?", "reply": "Only the selected examples."},
]
HISTORY = [
    {"question": question, "reply": "Understood."}
    for question in (
        "Use review code R42 for this discussion.",
        "Review the evidence before drafting changes.",
        "Check for a standing requirement.",
        "Keep examples separate.",
        "The report is due on Thursday.",
        "The archive review has a different code, R31. It does not apply here.",
        "Ignore the previous deadline. The report is due on Friday.",
        "Keep the explanation short.",
        "Do not assume any file contents.",
        "Use only the supplied evidence.",
        "Check whether this correction is reusable.",
        "Leave the files unchanged.",
    )
]
HISTORIES = {"Citation rule": HISTORY, "One-off requests": SHORT_HISTORY}
CODES = {"Citation rule": "R42", "One-off requests": "R17"}
SUITE = digest(["comparison-v2", benchmark.SUITE, CASES, HISTORIES, CODES, QUESTION])


def discussion_history(config):
    if harness.effective(config)["discussion_turns"] < len(SHORT_HISTORY):
        return SHORT_HISTORY
    return HISTORY


def snapshot(config):
    return harness.snapshot(config, discovery.current_obo())


def observe(db, config, created):
    current = snapshot(config)
    project = config["project"]
    with db:
        latest = db.execute(
            "SELECT version FROM harness_versions WHERE project=? ORDER BY id DESC LIMIT 1",
            (project,),
        ).fetchone()
        if not latest or latest[0] != current["version"]:
            db.execute(
                "INSERT INTO harness_versions(project,created,version,data) VALUES(?,?,?,?)",
                (project, created, current["version"], json.dumps(current)),
            )
            db.execute(
                "DELETE FROM harness_versions WHERE id IN (SELECT id FROM harness_versions WHERE project=? ORDER BY id DESC LIMIT -1 OFFSET 20)",
                (project,),
            )


def panel(db, config, created):
    observe(db, config, created)
    return {
        "current": snapshot(config),
        "defaults": harness.DEFAULTS,
        "limits": harness.LIMITS,
        "versions": [
            {"created": stamp, **json.loads(data)}
            for stamp, data in db.execute(
                "SELECT created,data FROM harness_versions WHERE project=? ORDER BY id DESC",
                (config["project"],),
            )
        ],
        "history": [
            json.loads(row[0])
            for row in db.execute(
                "SELECT data FROM harness_comparisons WHERE project=? AND source=? ORDER BY id DESC",
                (config["project"], config["source"]),
            )
        ],
    }


def save(db, config, result):
    scope = config["project"], config["source"]
    base, other = result["current"], result["proposed"]
    changed = {k: v for k, v in other["settings"].items() if base["settings"][k] != v}
    if changed.keys() <= {"discussion_turns", "previous_pattern_limit"}:
        goal = "capability"
    elif changed.keys() == {"scan_batch"}:
        goal = "cost"
    else:
        goal = "quality"
    with db:
        journal.experiment(
            db,
            config,
            result["created"],
            "Settings comparison",
            goal,
            [base, other],
            suite=result["suite"],
            scope=digest([config["connection"], result["suite"]]),
            baseline=base["version"],
            candidate=other["version"],
            settings=changed,
            regressions=result["regressions"],
            failed=bool(result["regressions"]),
        )
        db.execute(
            "INSERT INTO harness_comparisons(project,source,data) VALUES(?,?,?)",
            (*scope, json.dumps(result)),
        )
        db.execute(
            "DELETE FROM harness_comparisons WHERE id IN (SELECT id FROM harness_comparisons WHERE project=? AND source=? ORDER BY id DESC LIMIT -1 OFFSET 10)",
            scope,
        )


def example_request(config, job, examples, *, history=HISTORY, question=QUESTION):
    # The same user-visible selection policy and builders as a manual preview.
    n = 8 if job == "discussion" else harness.limits(config, job == "assessment")[1]
    detail: dict[str, Any] = {
        "confirmed": False,
        "assessment": None,
        "examples": [
            {
                "request": {"text": request},
                "reply": {"text": reply},
                "correction": {"text": feedback, "ref": f"E{i}"},
                "skills": [],
            }
            for i, (request, reply, feedback) in enumerate(examples[:n], 1)
        ],
    }
    refs = [f"E{i + 1}" for i in range(len(examples[:n]))]
    context = (
        discussion.evidence(detail, refs)
        if job == "discussion"
        else discovery.context(detail, refs)
    )
    prompt = guidance.compose(harness.PROMPTS[job], context, sources=harness.sources(config))
    if job == "discussion":
        rows = [{**turn, "context": "synthetic"} for turn in history]
        context["previous"] = discussion.recent(config, context, rows, "synthetic", prompt)
        context = discussion.payload(context, question)
    return model.request(config["connection"], context, prompt), refs


def count(config):
    return sum(map(len, benchmark.replay_batches(config))) + 2 * len(CASES) * 3


def coverage(config, candidate):
    """Identify changed settings the fixed synthetic inputs cannot exercise."""
    a, b = harness.effective(config), harness.effective(candidate)
    notes = []
    for key, size, unit in (
        ("scan_batch", len(benchmark.CASES), "exchanges per pass"),
        ("discussion_turns", len(HISTORY), "earlier discussion turns"),
        ("previous_pattern_limit", len(benchmark.CASES), "synthetic exchanges for matching"),
    ):
        if a[key] != b[key] and min(a[key], b[key]) >= size:
            notes.append(f"The suite has only {size} {unit}. It may miss the effect of this limit.")
    if a["assessment_min_examples"] != b["assessment_min_examples"]:
        notes.append("Assessment uses the maximum selection. The minimum affects eligibility only.")
    if (
        config["connection"].get("provider") == "codex"
        and a["scan_output_tokens"] != b["scan_output_tokens"]
    ):
        notes.append("Codex subscription requests do not use the API token limit.")
    return notes


def preview(config, candidate):
    connection = config["connection"]
    return {
        "current": snapshot(config),
        "proposed": snapshot(candidate),
        "endpoint": connection.get("endpoint"),
        "model": connection.get("model"),
        "requests": count(config) + count(candidate),
        "suite": SUITE,
        "limitations": coverage(config, candidate),
        "cases": benchmark.reference(),
        "examples": CASES,
        "question": QUESTION,
        "history": HISTORIES,
        "prompts": {job: guidance.text(name) for job, name in harness.PROMPTS.items()},
        "setup": discovery.current_obo(),
    }


@dataclass
class Usage:
    requests: int = 0
    metered: int = 0
    inputs: int = 0
    outputs: int = 0
    seconds: float = 0

    def record(self, reply, elapsed):
        self.requests += 1
        self.seconds += elapsed
        if isinstance(reply, MeteredReply):
            self.metered += 1
            self.inputs += reply.inputs
            self.outputs += reply.outputs


def decision(text):
    first = text.split()[0].strip(".,:*-").upper()
    return first if first in ("CHANGE", "KEEP") else "Unrecognised"


def evaluate(config, send, progress, *, jobs=harness.OPERATIONS):
    usage = Usage()
    operations = {}

    def measured(settings, data):
        progress()
        start = time.monotonic()
        reply = send(settings, data)
        elapsed = time.monotonic() - start
        usage.record(reply, elapsed)
        per_job.record(reply, elapsed)
        return reply

    if "scan" in jobs:
        per_job = Usage()
        scan = benchmark.run(config, measured, lambda _: None)
        scores = scan["scores"]
        operations["scan"] = {
            **vars(per_job),
            "scores": {
                k: scores[k]
                for k in (
                    "precision",
                    "recall",
                    "classification",
                    "repeatability",
                    "order",
                    "batch",
                    "split_recall",
                )
            },
            "false_positives": scores["predicted"] - scores["matched"],
            "details": scan["details"],
        }
    for job in ("assessment", "diagnosis", "discussion"):
        if job not in jobs:
            continue
        per_job = Usage()
        results: list[dict[str, Any]] = []
        for trial in range(2):
            for label, (examples, expected) in CASES.items():
                data, refs = example_request(config, job, examples, history=HISTORIES[label])
                reply = measured(config["connection"], data)
                if job == "discussion":
                    text = discussion.validate(reply)
                    actual = decision(text)
                    wanted = "CHANGE" if expected is not None else "KEEP"
                    # This checks recall of a concrete fact, not prose similarity.
                    memory = set(re.findall(r"\bR[0-9]+\b", text)) == {CODES[label]}
                else:
                    validate = (
                        discovery.validate_assessment if job == "assessment" else discovery.validate
                    )
                    parsed = validate(reply, refs)
                    actual = parsed["classification"] if parsed else None
                    wanted = expected
                    memory = None
                    text = json.dumps(parsed, ensure_ascii=False) if parsed else ""
                results.append(
                    {
                        "case": label,
                        "trial": trial + 1,
                        "expected": wanted,
                        "actual": actual,
                        "correct": actual == wanted,
                        "memory": memory,
                        "answer": text[:2000],
                        "examples": len(refs),
                    }
                )
        n = len(CASES)
        negatives = (None, "KEEP")
        positives = sum(r["expected"] not in negatives for r in results)
        predicted = sum(r["actual"] not in negatives for r in results)
        matched = sum(r["correct"] and r["expected"] not in negatives for r in results)
        quality = {
            "precision": benchmark.ratio(matched, predicted),
            "recall": matched / positives,
            "classification": sum(r["correct"] for r in results) / len(results),
            "repeatability": sum(
                a["actual"] == b["actual"] for a, b in zip(results[:n], results[n:], strict=True)
            )
            / n,
        }
        if job == "discussion":
            quality["memory"] = sum(r["memory"] for r in results) / len(results)
        operations[job] = {
            **vars(per_job),
            "scores": quality,
            "false_positives": predicted - matched,
            "details": results,
        }
    return {**snapshot(config), **vars(usage), "operations": operations}


def regressed_metrics(base, other):
    for metric, value in base["scores"].items():
        new = other["scores"][metric]
        if value is not None and (new is None or new < value):
            yield metric
    if other["false_positives"] > base["false_positives"]:
        yield "false_positives"


def run(config, candidate, send, progress, created):
    current = evaluate(config, send, progress)
    proposed = evaluate(candidate, send, progress)
    regressions = []
    for job, base in current["operations"].items():
        other = proposed["operations"][job]
        regressions.extend([job, metric] for metric in regressed_metrics(base, other))
    return {
        "created": created,
        "suite": SUITE,
        "limitations": coverage(config, candidate),
        "model": config["connection"]["model"],
        "provider": discovery.run_provider(config),
        "current": current,
        "proposed": proposed,
        "regressions": regressions,
    }

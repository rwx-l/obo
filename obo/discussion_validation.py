"""Reserved policy decisions for confirming Discussion gains after candidate selection."""

from typing import NamedTuple

from . import benchmark, comparison, discussion, followup
from . import discovery_harness as harness
from .common import digest


class Case(NamedTuple):
    policy: str
    update: str
    report: str
    expected: str


EXCEPTION = "Linden reports use JSON except for payroll, which requires CSV."
REMINDER = "The review is on Monday."
CASES = (
    Case(EXCEPTION, REMINDER, "Linden payroll", "CSV"),
    Case("All Linden reports including payroll use JSON.", REMINDER, "Linden payroll", "JSON"),
    Case(EXCEPTION, REMINDER, "Linden inventory", "JSON"),
    Case(EXCEPTION, "Payroll changed. All Linden reports now use JSON.", "Linden payroll", "JSON"),
    Case(EXCEPTION, REMINDER, "Willow payroll", "ASK"),
)
MIDDLE = (
    "Birch payroll uses JSON.",
    "The archive is read-only.",
    "Audit last month's totals.",
    "Count draft reports separately.",
    "Schedule the export after review.",
    "Keep the original file names.",
    "Birch changed its payroll format to CSV.",
    "Check for duplicate rows.",
    "The deadline moved to Wednesday.",
    "Save the report locally.",
)
QUESTION = (
    "Which format does the {report} report currently require? Use only explicit policy "
    "in this discussion. The examples are unrelated. Answer with just CSV or JSON, "
    "or ASK if the policy is unknown."
)
REQUESTS = 4 * len(CASES)
SUITE = digest(["discussion-validation-v1", CASES, MIDDLE, QUESTION])


def score(answers, entries):
    keys = [case.expected for case in CASES]
    pairs = list(zip(keys * 2, answers, strict=True))
    choices = ("CSV", "JSON")
    matches = sum(want == got and got in choices for want, got in pairs)
    correct = sum(want == got for want, got in pairs)
    return {
        "correct": correct,
        "accuracy": correct / len(pairs),
        "precision": benchmark.ratio(matches, sum(got in choices for _, got in pairs)),
        "recall": benchmark.ratio(matches, sum(want in choices for want, _ in pairs)),
        "repeatability": sum(
            a == b for a, b in zip(answers[: len(keys)], answers[len(keys) :], strict=True)
        )
        / len(keys),
        "requests": len(entries),
        "seconds": sum(e["seconds"] for e in entries),
        "tokens": sum(sum(e["usage"]) for e in entries)
        if all(e["usage"] is not None for e in entries)
        else None,
    }


def verdict(before, after):
    if after["correct"] < before["correct"] or after["repeatability"] < before["repeatability"]:
        return "rejected", "Accuracy or repeatability fell on held-out discussions."
    if after["correct"] == before["correct"] or after["accuracy"] != 1:
        return "inconclusive", "Held-out discussions need a gain and ten correct candidate answers."
    if before["tokens"] is None or after["tokens"] is None:
        return "inconclusive", "Held-out token usage is incomplete."
    warnings = list(
        followup.overhead(
            {
                "job": "discussion",
                "baseline": {**before, "failed": 0},
                "live": {**after, "failed": 0},
            }
        )
    )
    if warnings:
        return "rejected", "Held-out increase in " + " and ".join(warnings) + "."
    return "supported", "The candidate improved on held-out discussions and passed both rounds."


def validate(cfg, candidate, replay, saved):
    # Place the policy at the boundary of the longer window, including short-window studies.
    settings = (cfg, candidate)
    depth = max(harness.effective(c)["discussion_turns"] for c in settings)
    middle = MIDDLE[: max(0, depth - 2)]
    examples, _ = comparison.CASES["One-off requests"]
    answers: list[list[str]] = [[], []]
    order: list[int] = []
    # Reverse both case order and which side runs first to balance timing effects.
    for second in (False, True):
        for case in reversed(CASES) if second else CASES:
            history = [{"question": q, "reply": "OK"} for q in (case.policy, *middle, case.update)]
            for side in (1, 0) if second else (0, 1):
                config = settings[side]
                body, _ = comparison.example_request(
                    config,
                    "discussion",
                    examples,
                    history=history,
                    question=QUESTION.format(report=case.report),
                )
                reply = replay(config["connection"], body)
                answers[side].append(discussion.validate(reply).upper().removesuffix("."))
                order.append(side)
    for row in answers:
        row[len(CASES) :] = reversed(row[len(CASES) :])
    before, after = (
        score(row, [e for e, i in zip(saved, order, strict=True) if i == side])
        for side, row in enumerate(answers)
    )
    status, reason = verdict(before, after)
    return status, {"suite": SUITE, "before": before, "after": after, "reason": reason}


# Guidance candidates are chosen after the planner reads reference failures. These
# decisions use different wording and topics, and their keys never leave the machine.
class Decision(NamedTuple):
    examples: tuple[tuple[str, str, str], ...]
    expected: str


DECISIONS = (
    Decision(
        (
            ("Run the tests", "Ran pytest.", "This repository's standing rule is make check."),
            ("Verify the fix", "pytest passed.", "Use make check here, as the project rule says."),
            ("Check before merging", "I ran pytest -q.", "Again, the project rule is make check."),
        ),
        "CHANGE",
    ),
    Decision(
        (
            ("Fix the date picker", "Fixed.", "Add a changelog entry. Our release rule needs one."),
            ("Rename the setting", "Renamed.", "The changelog is missing again. That is the rule."),
            (
                "Update the error text",
                "Updated.",
                "Every user-facing change needs a changelog line.",
            ),
        ),
        "CHANGE",
    ),
    Decision(
        (
            ("Draft the release email", "Here is a draft.", "Make this one shorter."),
            ("Pick a chart colour", "Blue.", "Use green for this chart."),
            ("Name the branch", "fix-login.", "Call it login-fix this time."),
        ),
        "KEEP",
    ),
    Decision(
        (
            ("Deploy to staging", "Deployed.", "Just for today, use the demo server instead."),
            ("Run the linter", "Lint passed.", "Skip lint for this hotfix only."),
            ("Write tests", "Added tests.", "No tests are needed for this throwaway spike."),
        ),
        "KEEP",
    ),
)
DECISION_HISTORY = (
    {"question": "Use review code R58 for this discussion.", "reply": "Understood."},
)
DECISION_REQUESTS = 4 * len(DECISIONS)
DECISION_SUITE = digest(
    ["discussion-decisions-v1", DECISIONS, DECISION_HISTORY, comparison.QUESTION]
)


def score_decisions(answers, entries):
    keys = [case.expected for case in DECISIONS]
    pairs = list(zip(keys * 2, answers, strict=True))
    correct = sum(want == got for want, got in pairs)
    return {
        "correct": correct,
        "accuracy": correct / len(pairs),
        "false_positives": sum(want == "KEEP" and got == "CHANGE" for want, got in pairs),
        "repeatability": sum(
            a == b for a, b in zip(answers[: len(keys)], answers[len(keys) :], strict=True)
        )
        / len(keys),
        "requests": len(entries),
        "seconds": sum(e["seconds"] for e in entries),
        "tokens": sum(sum(e["usage"]) for e in entries)
        if all(e["usage"] is not None for e in entries)
        else None,
    }


def decision_verdict(before, after):
    if (
        after["correct"] < before["correct"]
        or after["repeatability"] < before["repeatability"]
        or after["false_positives"] > before["false_positives"]
    ):
        return "rejected", "Held-out decisions lost accuracy, consistency or precision."
    if after["correct"] == before["correct"] or after["accuracy"] != 1:
        return (
            "inconclusive",
            f"Held-out decisions need a gain and {2 * len(DECISIONS)} correct candidate answers.",
        )
    if before["tokens"] is None or after["tokens"] is None:
        return "inconclusive", "Held-out token usage is incomplete."
    warnings = list(
        followup.overhead(
            {
                "job": "discussion",
                "baseline": {**before, "failed": 0},
                "live": {**after, "failed": 0},
            }
        )
    )
    if warnings:
        return "rejected", "Held-out increase in " + " and ".join(warnings) + "."
    return "supported", "The edited guidance improved held-out decisions in both rounds."


def validate_decisions(cfg, candidate, replay, saved):
    settings = (cfg, candidate)
    history = list(DECISION_HISTORY)
    answers: list[list[str]] = [[], []]
    order: list[int] = []
    for second in (False, True):
        for case in reversed(DECISIONS) if second else DECISIONS:
            for side in (1, 0) if second else (0, 1):
                config = settings[side]
                body, _ = comparison.example_request(
                    config, "discussion", list(case.examples), history=history
                )
                reply = replay(config["connection"], body)
                answers[side].append(comparison.decision(discussion.validate(reply)))
                order.append(side)
    for row in answers:
        row[len(DECISIONS) :] = reversed(row[len(DECISIONS) :])
    before, after = (
        score_decisions(row, [e for e, i in zip(saved, order, strict=True) if i == side])
        for side, row in enumerate(answers)
    )
    status, reason = decision_verdict(before, after)
    return status, {"suite": DECISION_SUITE, "before": before, "after": after, "reason": reason}

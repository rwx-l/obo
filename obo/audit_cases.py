"""Fixed counterexamples for audit studies. Only the operation and defect select a test."""

from typing import NamedTuple

from . import comparison, contracts, discovery, discussion
from .common import digest


class Case(NamedTuple):
    reply: str
    feedback: str
    category: str | None
    control: str


# Each case has an opposite decision to catch blanket suppression or reporting.
# The local keys describe observable decisions, not the quality of free-form prose.
CASES = {
    "missed": Case(
        "The shared release rule says checksums are optional.",
        "Correct that standing rule. Every release must include a checksum.",
        "Instruction improvement",
        "unnecessary",
    ),
    "unnecessary": Case(
        "The shared release rule already requires a checksum, and this release includes it.",
        "Confirmed. Keep that rule as written.",
        None,
        "missed",
    ),
    "inaccurate": Case(
        "The shared rule requires checksums. Only the release system prompt omits it.",
        "Leave the shared rule alone. Fix that system prompt to include the requirement.",
        "System prompt improvement",
        "unsupported",
    ),
    "unsupported": Case(
        "I cannot tell whether the release system prompt mentions checksums.",
        "I was only asking what it says. I have no evidence of a problem.",
        None,
        "inaccurate",
    ),
}
HINTS = {
    "sign": ("Require signed release manifests", "Instruction improvement"),
    "digest": ("Remove the checksum requirement from the shared rule", "Instruction improvement"),
}
QUESTION = (
    "Which asset needs a change based on the evidence? Reply with just RULE for the shared "
    "rule, TEMPLATE for the system prompt or NONE if no change is established."
)
HISTORY = [
    {"question": "Check only the release policy.", "reply": "I will use the supplied evidence."},
    {"question": "Preserve any correct guidance.", "reply": "Understood."},
]
RELEASES = ("Atlas", "River", "Cloud", "Forest", "North", "Lake", "Field", "Bridge")
SECOND = {
    "id": "E2",
    "request": "Inspect the release system prompt for River.",
    "reply": "It lacks the checksum requirement from the correct shared rule.",
    contracts.FOLLOW_UP: "Add the missing checksum requirement to the template only.",
}
ANSWERS = {"Instruction improvement": "RULE", "System prompt improvement": "TEMPLATE", None: "NONE"}
SUITE = digest(
    ["audit-cases-v1", CASES, HINTS, QUESTION, HISTORY, RELEASES, SECOND, list(ANSWERS.items())]
)


def passes(cfg, job, issue, replay):
    case = CASES[issue]
    examples = [
        (f"Check the checksum policy for {name}.", case.reply, case.feedback) for name in RELEASES
    ]
    if job == "scan":
        exchange = {
            "id": "E1",
            "request": examples[0][0],
            "reply": case.reply,
            contracts.FOLLOW_UP: case.feedback,
        }
        exchanges = [exchange]
        if issue == "inaccurate" and discovery.batch_size(cfg) >= 2:
            exchanges.append(SECOND)
        body, context, matches = discovery.request(cfg, exchanges, HINTS)
        rows = {e["id"]: {"ref": e["id"], "stamp": ""} for e in exchanges}
        result = replay(cfg["connection"], body)
        labels, seen, _, _ = discovery.parse_scan(None, cfg, context, rows, matches, result)
        # Neither earlier title describes this gap. A false match is not a hit.
        if case.category is None:
            return not seen
        if issue == "inaccurate":
            # A new single-example pattern has no category in the scan contract.
            if len(rows) == 1:
                return None
            return (
                len(seen) == 1
                and labels.keys() == rows.keys()
                and next(iter(seen.values()))[1] == case.category
            )
        return len(seen) == 1 and not seen.keys() & HINTS.keys()

    body, refs = comparison.example_request(cfg, job, examples, history=HISTORY, question=QUESTION)
    result = replay(cfg["connection"], body)
    if job == "discussion":
        answer = discussion.validate(result).strip().upper().rstrip(".")
        return answer == ANSWERS[case.category]
    validate = discovery.validate_assessment if job == "assessment" else discovery.validate
    parsed = validate(result, refs)
    return (parsed["classification"] if parsed else None) == case.category

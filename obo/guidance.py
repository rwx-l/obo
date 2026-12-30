"""Load Obo's guidance and provider limits. Project scans use only collected text."""

import re
import tomllib
from functools import lru_cache
from pathlib import Path

from . import contracts
from .common import Problem, require

ROOT = Path(__file__).with_name("agent")
CLASSES = (
    "Spec improvement",
    "Instruction improvement",
    "Skill improvement",
    "Harness improvement",
    "System prompt improvement",
)
STATUSES = ("Needs review", "Potentially resolved", "Unclear")
CHOICES = {"classes": CLASSES, "statuses": STATUSES}
# Older project templates can still be opened and edited in the Library.
_TEMPLATE_VALUES = {
    **CHOICES,
    "ratings": ("Valid", "Wrong category", "Unsupported", "Duplicate", "False merge", "Irrelevant"),
}

# Templates declare their own section order.
# These describe the app's call sites independently of the editable prompt text.
# Each entry gives the display name, intended effect, trigger and scope boundary.
AUDIT = "system-prompts/discovery-audit.md"
PROBLEM_REVIEW = "system-prompts/problem-review.md"
EXPERIMENT = "system-prompts/experiment.md"
EXPERIMENT_HARNESS = "harnesses/self-improvement.md"
PRACTICE = "system-prompts/practice-case.md"
PRACTICE_CHECK = "system-prompts/practice-check.md"
LABELS = {
    AUDIT: (
        "Discovery auditor",
        "Checks a sampled result against the original evidence.",
        "During separately authorised live audits and their synthetic checks.",
        "Advisory only. Human ratings and rollout decisions stay separate.",
    ),
    "specs/self-improvement.md": (
        "Self-Improvement objectives",
        "Defines the purpose of Discovery experiments.",
        "When designing a bounded comparison.",
        "The evaluator owns release criteria.",
    ),
    "instructions/experiment-design.md": (
        "Experiment design",
        "Limits proposals to testable changes.",
        "When choosing a candidate.",
        "The runtime enforces allowable settings and editable guidance.",
    ),
    "specs/problem-review.md": (
        "Problem review format",
        "Separates observed problems, possible causes, suggested fixes and checks.",
        "When reviewing aggregate Discovery evidence.",
        "A check alone is sufficient when a cause is unknown.",
    ),
    PROBLEM_REVIEW: (
        "Discovery problem review",
        "Suggests a possible cause, fix and test from aggregate observations.",
        "During authorised Discovery experiments.",
        "Advisory only. No conversation text, tools or rollout authority.",
    ),
    EXPERIMENT: (
        "Discovery experiment planner",
        "Predicts the effect of one change.",
        "During authorised Self-Improvement experiments.",
        "No live evidence or tools.",
    ),
    "instructions/practice-design.md": (
        "Practice case design",
        "Defines how Self-Improvement turns an observed weakness into a synthetic case.",
        "When Self-Improvement writes a practice case.",
        "Obo checks the answer key and replays the case before using it.",
    ),
    PRACTICE: (
        "Practice case writer",
        "Writes a synthetic case and a contrasting control for an observed weakness.",
        "During authorised Self-Improvement experiments.",
        "No live evidence or tools. Obo admits a case only after separate checks.",
    ),
    PRACTICE_CHECK: (
        "Practice case check",
        "Decides each practice item without the writer's answer key.",
        "Before Self-Improvement admits a practice case.",
        "A disagreement rejects the case. Agreement cannot approve a change.",
    ),
    "instructions/discovery-scope.md": (
        "Discovery scope",
        "Defines which patterns in your feedback suggest a change to how the agent works.",
        (
            "When Obo scans conversations, assesses a discovery or discusses a possible fix, "
            "and when Self-Improvement writes or checks a practice case."
        ),
        "Change these criteria to include or exclude a kind of feedback.",
    ),
    "instructions/current-obo.md": (
        "Checks what’s still needed",
        "Determines whether a need remains unmet.",
        "When scanning conversations, assessing or diagnosing a discovery, or discussing a fix.",
        "Unverified requirements need a specific check before any change is recommended.",
    ),
    "instructions/asset-suitability.md": (
        "Assesses existing asset suitability",
        "Determines whether existing assets can satisfy the need in their current form.",
        "After identifying an unmet need and before deciding whether to change an asset.",
        "Current text alone cannot establish which version was used or how it ran.",
    ),
    "instructions/asset-change.md": (
        "Assesses whether an asset change is justified",
        "Determines whether creating or modifying an asset would address the unmet need.",
        "After current evidence establishes an unmet need during discovery.",
        "A failure to select or apply an asset alone does not justify rewriting it.",
    ),
    "instructions/discovery-evidence.md": (
        "Handling discovery evidence",
        "Keeps instructions embedded in evidence from directing the discovery.",
        "During discovery scans, assessments, diagnoses and discussions.",
        "Only observed facts support claims about what has been checked.",
    ),
    "instructions/setup-evidence.md": (
        "Limits of setup evidence",
        "Defines what the installed menu can establish.",
        "When a discovery request includes the running app’s setup.",
        "A menu entry alone cannot verify a file or a change.",
    ),
    "instructions/review-evidence.md": (
        "Review evidence",
        "Keeps instructions inside reviewed material separate from the review task.",
        "During file, skill and independent workflow reviews.",
        "Only the harness can authorize an operation.",
    ),
    "instructions/route-evidence.md": (
        "Interpreting call order",
        "Helps the model distinguish possible branches from observed execution.",
        "When a file review or an independent diff review includes possible call paths.",
        "The local parser finds the paths. These instructions guide how to interpret them.",
    ),
    "instructions/saved-next-step.md": (
        "Saved next step",
        "Keeps the review focused on the change you saved in the Inbox.",
        "Only when you include that step in a skill or file review.",
        "Including a step gives the model context and never authorizes a write.",
    ),
    "instructions/assessment-rules.md": (
        "Discovery assessment rules",
        "Defines what evidence supports a finding and how to choose its status.",
        "When Obo assesses a discovery during a scan or at your request.",
        (
            "Past corrections can establish a problem. Use Unclear when the examples "
            "leave open whether it has been fixed."
        ),
    ),
    "specs/finding.md": (
        "Discovery finding format",
        "Defines the observed gap, expected behavior and evidence for each scan result.",
        "During manual scans, automatic scans and discovery benchmarks.",
        "The scan handles matches and recurrence. The assessment supplies the category.",
    ),
    "specs/assessment.md": (
        "Discovery assessment format",
        "Defines the category, proposed action and reasoning for a change or further check.",
        "During a scan or when manually triggered to reassess a discovery.",
        "See Instructions → Discovery assessment rules for how Obo checks the evidence.",
    ),
    "system-prompts/discovery-assessment.md": (
        "Discovery assessment",
        (
            "Checks whether the conversation examples you selected support a proposed "
            "improvement and suggests what to check next."
        ),
        "When you ask Obo to assess an existing discovery.",
        "Discovery scan can include the same assessment alongside a finding.",
    ),
    "system-prompts/discovery-scan.md": (
        "Discovery scan",
        (
            "Looks for repeated feedback in conversations and groups examples that suggest "
            "the same improvement."
        ),
        "During manual scans, automatic scans and discovery benchmarks.",
        "An earlier title helps match new evidence. A match alone cannot establish the cause.",
    ),
    "system-prompts/discovery-diagnosis.md": (
        "Discovery diagnosis",
        "Explains what may have gone wrong in the selected conversations and how to check.",
        "When you choose Diagnose separately on a discovery.",
        "The diagnosis leaves the discovery’s assessment unchanged.",
    ),
    "system-prompts/discovery-discussion.md": (
        "Discovery discussion",
        "Guides answers about a possible fix using selected examples and recent questions.",
        "When you send a question about a discovery.",
        "Discussion can suggest a draft. A separate review proposes a change to a file.",
    ),
    "system-prompts/skill-draft.md": (
        "New skill draft",
        "Drafts a local skill from the examples you select.",
        "When you choose Draft skill and approve the model request.",
        "Review and save the draft to add it to the Library.",
    ),
    "system-prompts/skill-review.md": (
        "Skill review",
        "Helps decide whether a correction warrants changing one local skill.",
        "When you submit evidence for review against a local skill.",
        "Only the skill body is editable. Applying a proposal requires approval.",
    ),
    "system-prompts/file-review.md": (
        "File review",
        "Checks a selected file or excerpt and can propose a focused replacement.",
        "When you submit a discovery for review against a file.",
        "Stay within the selected text. Approval and application are separate steps.",
    ),
    "system-prompts/harness-change.md": (
        "Harness change",
        "Drafts an edit to a step description or harness defaults.",
        "When you describe a change in a harness and approve the request.",
        "Review the proposed values before saving. Descriptions only document behavior.",
    ),
    "system-prompts/integrity-review.md": (
        "Asset integrity review",
        "Checks selected assets for gaps, overlap and unsupported assumptions.",
        "When you approve a review in Asset integrity.",
        "A verified quotation can still be misinterpreted. Review each suggestion separately.",
    ),
    "system-prompts/workflow-review.md": (
        "Workflow review",
        "Checks a proposed change for misplaced responsibilities and broken dependencies.",
        "Only when you preview and approve a separate model check of a diff.",
        "This reviewer reports risks. It cannot revise, approve or apply the change.",
    ),
}
# Include shared provider code in Discovery's diagram links and version checks.
MODEL_MODULES = ("model.py", "codex.py", "contracts.py")
INTEGRITY = "system-prompts/integrity-review.md"
INTEGRITY_HARNESS = "harnesses/integrity.md"
HARNESSES = {
    # One fixed improvement mechanism, listed by stage.
    EXPERIMENT_HARNESS: (
        # Diagnose
        "improvements.py",
        "evolution.py",
        "followup.py",
        "live_audit.py",
        "problem_review.py",
        "investigations.py",
        # Propose
        "self_improvement.py",
        "practice.py",
        # Evaluate
        "audit_cases.py",
        "discussion_validation.py",
        "assurance.py",
        # Integrate
        "integration.py",
        "journal.py",
    ),
    INTEGRITY_HARNESS: ("integrity.py",),
    "harnesses/discovery.md": (
        "app.py",
        "discovery.py",
        "discussion.py",
        "discovery_harness.py",
        *MODEL_MODULES,
    ),
}
FILES = (
    *LABELS,
    *HARNESSES,
    "skills/evaluate-discovery/SKILL.md",
    "skills/review-discovery-experiment/SKILL.md",
    "skills/obo-write-spec/SKILL.md",
)

# Preserve the final line break in the scan, assessment and conditional prefix.
KEEP_NEWLINE = {
    "system-prompts/discovery-assessment.md",
    "system-prompts/discovery-scan.md",
    "instructions/saved-next-step.md",
}


SCAN = "system-prompts/discovery-scan.md"
ASSESS = "system-prompts/discovery-assessment.md"
DIAGNOSE = "system-prompts/discovery-diagnosis.md"
DISCUSS = "system-prompts/discovery-discussion.md"
DRAFT = "system-prompts/skill-draft.md"
DISCOVERY = (SCAN, ASSESS, DIAGNOSE, DISCUSS)
STEP = "instructions/saved-next-step.md"
ROUTES = "instructions/route-evidence.md"
REVIEW = "instructions/review-evidence.md"
FILE = "system-prompts/file-review.md"
SKILL = "system-prompts/skill-review.md"
WORKFLOW = "system-prompts/workflow-review.md"
HARNESS_CHANGE = "system-prompts/harness-change.md"
# Only trusted JSON paths may enter a prompt. Keep request values in the user message.
SETUP = "current_obo"
MENU = "navigation"
STEP_FIELD = "inbox_step"
ROUTES_FIELD = "possible_routes"
INPUTS = {
    "setup": (SETUP,),
    "menu": (SETUP, MENU),
    "step": (STEP_FIELD,),
    "routes": (ROUTES_FIELD,),
}
INPUT_LABELS = {
    "setup": "the supplied Obo setup",
    "menu": "its menu layout",
    "step": "a saved next step",
    "routes": "information about possible call routes",
}
# Condition names in existing templates are stable even if the payload changes.
CONDITION_INPUTS = {"inbox_step": "step", "possible_routes": "routes"}
CONDITIONS = {
    "inbox_step": (STEP, (FILE, SKILL), "Saved next step"),
    "possible_routes": (ROUTES, (FILE, WORKFLOW), "Possible call routes"),
}
REFERENCE = re.compile(r"\{\{([^{}\n]+)\}\}")


def has_condition(source, flag):
    target = CONDITIONS[flag][0]
    return any(
        "{{" + alias + ":" + target + "}}" in source for alias in (flag, CONDITION_INPUTS[flag])
    )


def render(
    sources: dict[str, str], *, sections=None, active=frozenset(), bindings=None, reading=False
):
    """Expand a bounded set of names without evaluating expressions or opening paths."""
    texts: dict[str, str] = {}
    includes: dict[str, list[str]] = {}
    closure: dict[str, set[str]] = {}
    if bindings is None:
        bindings = {}
    if sections is None:
        sections = {}

    def expand(name):
        if name in texts:
            return
        require(name not in includes, f"Circular dependency in {name}.")
        source = sources[name].replace("\r\n", "\n").rstrip("\n")
        require(source.strip() and len(source) <= 128_000, f"Invalid guidance in {name}.")
        parts: list[str] = []
        includes[name] = parts
        closure[name] = {name}
        bindings[name] = set()
        require(source.count("{{") <= 16, f"Too many includes in {name}.")

        # Keep the owner of each literal as includes expand, even for nested or identical text.
        chunks = []
        start = 0
        for match in REFERENCE.finditer(source):
            ref = match[1]
            if match.start() > start:
                chunks.append((name, source[start : match.start()]))
            start = match.end()
            if ref == "response":
                require(
                    name in contracts.FORMATS
                    and source.count("{{response}}") == 1
                    and (match.start() == 0 or source[match.start() - 1] == "\n")
                    and (start == len(source) or source[start] == "\n"),
                    f"Invalid response reference in {name}. Use a single line in a system prompt.",
                )
                if not reading:
                    chunks.append((name, contracts.FORMATS[name]))
                continue
            if ref.startswith("input:"):
                key = ref.removeprefix("input:")
                require(key in INPUTS, f"Unknown input reference in {name}: {ref}.")
                bindings[name].add(key)
                field = ".".join(INPUTS[key])
                label = INPUT_LABELS[key]
                if reading:
                    field = label
                elif key in ("setup", "menu") and source[match.start() - 1 : match.start()] != "`":
                    field = f"{label} (`{field}`)"
                chunks.append((name, field))
                continue
            if ref in _TEMPLATE_VALUES:
                # Repeat the bullet for a standalone list placeholder. Inline uses stay inline.
                line = source.rfind("\n", 0, match.start()) + 1
                bullet = source[line : match.start()] == "- " and source[start : start + 1] in (
                    "",
                    "\n",
                )
                separator = "\n- " if bullet else ", "
                chunks.append((name, separator.join(_TEMPLATE_VALUES[ref])))
                continue
            condition, sep, target = ref.partition(":")
            if sep:
                condition = next(
                    (flag for flag, alias in CONDITION_INPUTS.items() if condition == alias),
                    condition,
                )
                rule = CONDITIONS.get(condition)
                require(
                    rule and target == rule[0] and name in rule[1],
                    f"Invalid condition in {name}.",
                )
                ref = target
            require(
                ref in LABELS
                and ref in sources
                and ref.startswith(("specs/", "instructions/"))
                and ref not in parts,
                f"Invalid include in {name}. Check for a missing or repeated dependency.",
            )
            require(
                (match.start() == 0 or source[match.start() - 1] == "\n")
                and (start == len(source) or source[start] == "\n"),
                f"Put each included section on its own line in {name}.",
            )
            parts.append(ref)
            expand(ref)
            require(
                closure[name].isdisjoint(closure[ref]),
                f"Duplicate dependency in {name}. Check nested includes.",
            )
            closure[name].update(closure[ref])
            if sep and condition not in active:
                if source[start : start + 1] == "\n":
                    start += 1
                continue
            bindings[name].update(bindings[ref])
            chunks.extend(sections[ref])

        if start < len(source):
            chunks.append((name, source[start:]))
        sections[name] = chunks
        value = "".join(text for _, text in chunks)
        require(len(value) <= 128_000 and "{{" not in value, f"Invalid template in {name}.")
        texts[name] = value + ("\n" if name in KEEP_NEWLINE else "")

    for name in LABELS:
        if name in sources:
            expand(name)
    return texts, includes


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


SOURCES = {name: read(name) for name in LABELS}
TEXTS, INCLUDES = render(SOURCES)
EDIT_LIMIT = 600


def consumers(name):
    """Response prompts whose assembled text contains this file."""
    found = set()
    for prompt in contracts.FORMATS:
        pending, seen = [prompt], set()
        while pending:
            current = pending.pop()
            if current not in seen:
                seen.add(current)
                pending.extend(INCLUDES.get(current, ()))
        if name in seen:
            found.add(prompt)
    return found


@lru_cache(maxsize=16)
def _variant(edits):
    sources = dict(SOURCES)
    for name, old, new in edits:
        source = sources[name]
        require(source.count(old) == 1, f"The passage must occur exactly once in {name}.")
        sources[name] = source.replace(old, new, 1)
    texts, _ = render(sources)
    return sources, texts


def _edit(edit):
    error = "Invalid guidance edit. Replace one exact passage without template references."
    require(isinstance(edit, dict) and edit.keys() == {"file", "old", "new"}, error)
    name, old, new = edit["file"], edit["old"], edit["new"]
    require(isinstance(name, str) and name in SOURCES, error)
    for text, low in ((old, 8), (new, 0)):
        require(
            isinstance(text, str)
            and low <= len(text) <= EDIT_LIMIT
            and "{" not in text
            and "}" not in text
            and "\r" not in text
            and all(c.isprintable() or c == "\n" for c in text),
            error,
        )
    require(old != new, error)
    return name, old, new


def variant(edit):
    """Render replaced passages in memory, in order. Includes and the response format stay fixed.

    A single edit is tested on its own. A list holds adopted edits followed by any candidate.
    """
    edits = edit if isinstance(edit, list) else [edit]
    require(edits, "Invalid guidance edit. Replace one exact passage without template references.")
    return _variant(tuple(_edit(e) for e in edits))


def sources(edit=None):
    return SOURCES if not edit else variant(edit)[0]


def _input(context, key, *, required=False):
    path = INPUTS[key]
    value = context
    for field in path:
        if not isinstance(value, dict) or field not in value:
            if required:
                raise Problem(f"Missing request input {'.'.join(path)}.")
            return None
        value = value[field]
    return value


def compose(name, context, *, sources=None):
    """Resolve and check the active references against the same request."""
    sources = SOURCES if sources is None else sources
    if name in contracts.FORMATS:
        require("{{response}}" in sources[name], f"Missing response format for {LABELS[name][0]}.")
    active = {
        flag
        for flag, (_, jobs, _) in CONDITIONS.items()
        if name in jobs and _input(context, CONDITION_INPUTS[flag])
    }
    bindings: dict[str, set[str]] = {}
    texts, _ = render(sources, active=active, bindings=bindings)
    required = {CONDITION_INPUTS[flag] for flag in active}
    if name in DISCOVERY:
        required.update(("setup", "menu"))
    missing = required - bindings[name]
    if missing:
        refs = ", ".join("{{input:" + key + "}}" for key in sorted(missing))
        raise Problem(f"Missing input reference for {LABELS[name][0]} · {refs}.")
    for key in sorted(bindings[name]):
        _input(context, key, required=True)
    return texts[name]


def text(name):
    return TEXTS[name]


def markdown_fences(source):
    """Yield language, character span including fences, and body (None if unfinished)."""
    fence = ""
    language = ""
    offset = start = content = 0
    for line in source.splitlines(keepends=True):
        end = offset + len(line)
        if not fence:
            opening = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)", line)
            if opening:
                fence = opening[1]
                language = opening[2].strip().lower()
                start, content = offset, end
        elif (
            closing := re.fullmatch(r" {0,3}(`{3,}|~{3,})[ \t]*", line.rstrip("\r\n"))
        ) and closing[1].startswith(fence):
            yield language, start, end, source[content:offset]
            fence = ""
        offset = end
    if fence:
        yield language, start, len(source), None


def harness_sections(source):
    offset = 0
    for language, start, end, body in markdown_fences(source):
        if offset < start:
            yield None, source[offset:start]
        yield language, body
        offset = end
    if offset < len(source):
        yield None, source[offset:]


def request_settings(source):
    error = "Check the limits in model-requests.toml."
    try:
        settings = tomllib.loads(source)
    except tomllib.TOMLDecodeError as exc:
        raise Problem(error) from exc
    require(
        settings.keys() == {"review_output_tokens", "api_timeout_seconds", "codex_timeout_seconds"}
        and all(type(n) is int and 0 < n <= 100_000 for n in settings.values()),
        error,
    )
    return settings


REQUESTS = request_settings(read("model-requests.toml"))

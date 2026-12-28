"""Load Obo's own Markdown. Project scans render only the text already collected."""

import re
import tomllib
from pathlib import Path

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
# Older project templates can still be opened and edited in Agent Configuration.
_TEMPLATE_VALUES = {
    **CHOICES,
    "ratings": ("Valid", "Wrong category", "Unsupported", "Duplicate", "False merge", "Irrelevant"),
}

# Templates declare their own section order.
# These describe the app's call sites independently of the editable prompt text.
# Each entry gives the display name, intended effect, trigger and scope boundary.
LABELS = {
    "instructions/discovery-scope.md": (
        "Discovery scope",
        "Defines which patterns in your feedback suggest a change to how the agent works.",
        "When Obo scans conversations, assesses a discovery or discusses a possible fix.",
        "Change these criteria to include or exclude a kind of feedback.",
    ),
    "instructions/current-obo.md": (
        "Current Obo setup",
        "Helps the model check whether Obo already meets a request before suggesting a fix.",
        "When discovery prompts compare past feedback with the running app’s setup.",
        "These checks cannot establish what another checkout contains.",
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
    "instructions/registration.md": (
        "How Obo manages skills",
        (
            "Explains when to register a folder so Obo can manage its skills and when to link "
            "a shared skill so a project can use it."
        ),
        (
            "Obo includes this guidance when scanning conversations, assessing or diagnosing "
            "a finding, and answering questions about it."
        ),
        (
            "Editing this text changes the advice the model can give. Registration and linking still "
            "require separate actions."
        ),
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
    "specs/assessment.md": (
        "Discovery assessment format",
        (
            "Obo checks whether a pattern in your feedback calls for a change to how "
            "the agent works. These fields describe the problem and the proposed change."
        ),
        "During a scan or when you ask Obo to reassess a discovery.",
        "See Instructions → Discovery assessment rules for how Obo checks the evidence.",
    ),
    "system-prompts/discovery-assessment.md": (
        "Discovery assessment",
        (
            "Checks whether the conversation examples you selected support a proposed "
            "improvement and suggests what to check next."
        ),
        "When you ask Obo to assess an existing discovery.",
        "Discovery scan handles new conversations. Both prompts use the same rules and format.",
    ),
    "system-prompts/discovery-scan.md": (
        "Discovery scan",
        (
            "Looks for repeated feedback in conversations and groups examples that suggest "
            "the same improvement."
        ),
        "During manual scans, automatic scans and discovery benchmarks.",
        (
            "A new example can match an earlier discovery. A new pattern seen only once "
            "gets a category first."
        ),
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
        "Writes a proposed SKILL.md from the examples you select and recommends a destination.",
        "When you choose Draft skill and approve the model request.",
        "The draft stays in Obo until you separately review and install it.",
    ),
    "system-prompts/skill-review.md": (
        "Skill review",
        "Helps decide whether a correction warrants changing one registered skill.",
        "When you submit evidence for review against a registered skill.",
        "Only the skill body is editable. Applying a proposal requires approval.",
    ),
    "system-prompts/file-review.md": (
        "File review",
        "Checks a selected file or excerpt and can propose a focused replacement.",
        "When you submit a discovery for review against a file.",
        "Stay within the selected text. Approval and application are separate steps.",
    ),
    "system-prompts/workflow-review.md": (
        "Workflow review",
        "Checks a proposed change for misplaced responsibilities and broken dependencies.",
        "Only when you preview and approve a separate model check of a diff.",
        "This reviewer reports risks. It cannot revise, approve or apply the change.",
    ),
}
HARNESSES = {
    "harnesses/model-requests.md": (
        "app.py",
        "codex.py",
        "discovery.py",
        "discussion.py",
        "model.py",
    ),
    "harnesses/discovery-benchmark.md": ("benchmark.py",),
    "harnesses/interactive-codex.md": ("terminal.py",),
}
FILES = (*LABELS, *HARNESSES, "skills/evaluate-discovery/SKILL.md")

# Preserve the final line break in the scan, assessment and conditional prefix.
KEEP_NEWLINE = {
    "system-prompts/discovery-assessment.md",
    "system-prompts/discovery-scan.md",
    "instructions/saved-next-step.md",
}


STEP = "instructions/saved-next-step.md"
ROUTES = "instructions/route-evidence.md"
REVIEW = "instructions/review-evidence.md"
FILE = "system-prompts/file-review.md"
SKILL = "system-prompts/skill-review.md"
WORKFLOW = "system-prompts/workflow-review.md"
CONDITIONS = {
    "inbox_step": (STEP, (FILE, SKILL), "Saved next step"),
    "possible_routes": (ROUTES, (FILE, WORKFLOW), "Possible call routes"),
}
REFERENCE = re.compile(r"\{\{([^{}\n]+)\}\}")


def render(sources: dict[str, str], *, sections=None, active=frozenset()):
    """Expand a bounded set of names without evaluating expressions or opening paths."""
    texts: dict[str, str] = {}
    includes: dict[str, list[str]] = {}
    closure: dict[str, set[str]] = {}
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
        require(source.count("{{") <= 16, f"Too many includes in {name}.")

        # Keep the owner of each literal as includes expand, even for nested or identical text.
        chunks = []
        start = 0
        for match in REFERENCE.finditer(source):
            ref = match[1]
            if match.start() > start:
                chunks.append((name, source[start : match.start()]))
            start = match.end()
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
TEXTS, _ = render(SOURCES)


def compose(name, context):
    """Only harness-supplied fields can activate sections. Never interpolate their values."""
    active = {
        flag for flag, (_, jobs, _) in CONDITIONS.items() if name in jobs and context.get(flag)
    }
    return render(SOURCES, active=active)[0][name] if active else TEXTS[name]


def text(name):
    return TEXTS[name]


def settings(name, *fields):
    source = read(name)
    block = re.search(r"^```toml\n(.*?)^```$", source, re.MULTILINE | re.DOTALL)
    if block is None:
        raise Problem(f"Missing settings in {name}.")
    settings = tomllib.loads(block[1])
    require(
        settings.keys() == set(fields)
        and all(type(n) is int and 0 < n <= 100_000 for n in settings.values()),
        f"Invalid settings in {name}.",
    )
    return settings


REQUESTS = settings(
    "harnesses/model-requests.md",
    "scan_batch",
    "scan_output_tokens",
    "review_output_tokens",
    "discussion_turns",
    "api_timeout_seconds",
    "codex_timeout_seconds",
)
TERMINAL = settings("harnesses/interactive-codex.md", "scrollback_lines", "spawn_timeout_ms")

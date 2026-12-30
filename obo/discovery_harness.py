"""Trusted Discovery defaults and bounded, project-specific runtime settings."""

import tomllib

from . import guidance
from .common import Problem, digest, require

DOCUMENT = "harnesses/discovery.md"
LIMITS = {
    "scan_batch": ("Exchanges per scan", 1, 64),
    "scan_output_tokens": ("Scan reply tokens (API)", 256, 32000),
    "previous_pattern_limit": ("Earlier patterns", 0, 128),
    "discussion_turns": ("Discussion turns kept", 0, 32),
    "assessment_min_examples": ("Minimum assessment examples", 2, 8),
    "assessment_max_examples": ("Maximum assessment examples", 2, 8),
    "diagnosis_max_examples": ("Maximum diagnosis examples", 1, 8),
}
OPERATIONS = ("scan", "assessment", "diagnosis", "discussion")


def validate(settings):
    require(
        isinstance(settings, dict) and settings.keys() == LIMITS.keys(),
        "Use exactly the Discovery settings shown.",
    )
    for key, (label, low, high) in LIMITS.items():
        value = settings[key]
        require(
            type(value) is int and low <= value <= high,
            f"{label} must be a whole number from {low} to {high}.",
        )
    require(
        settings["assessment_min_examples"] <= settings["assessment_max_examples"],
        "The assessment minimum exceeds the maximum.",
    )
    return dict(settings)


def parse(source):
    blocks = [body for kind, body in guidance.harness_sections(source) if kind == "toml"]
    require(len(blocks) == 1 and blocks[0], "Use one complete Discovery settings block.")
    try:
        values = tomllib.loads(blocks[0])
    except tomllib.TOMLDecodeError as exc:
        raise Problem("Check the Discovery settings TOML.") from exc
    # Each route has its own response contract. A document cannot redirect a job
    # to an arbitrary template, file or model.
    prompts = values.pop("prompts", None)
    require(
        prompts == dict(zip(OPERATIONS, guidance.DISCOVERY, strict=True)),
        "Match each Discovery operation to its corresponding system prompt.",
    )
    return validate(values), prompts


SOURCE = guidance.read(DOCUMENT)
DEFAULTS, PROMPTS = parse(SOURCE)
DEPENDENCIES = list(PROMPTS.values())
PROMPT_VERSIONS = {job: digest(guidance.text(name)) for job, name in PROMPTS.items()}
# Freeze the implementation identity alongside the loaded defaults. Editing a
# checkout cannot change the running app's identity until the app reloads.
IMPLEMENTATION = digest(
    {
        name: digest((guidance.ROOT.parent / name).read_bytes())
        for name in guidance.HARNESSES[DOCUMENT]
    }
)


def effective(config):
    return config.get("discovery", DEFAULTS)


def editable(job):
    """Guidance that reaches only this operation's request. Shared text needs other tests."""
    target = PROMPTS[job]
    return [name for name in guidance.SOURCES if guidance.consumers(name) == {target}]


def check_edit(job, edit, adopted=None):
    require(
        isinstance(edit, dict) and edit.get("file") in editable(job),
        f"A {job} guidance edit can change only text used by that operation alone.",
    )
    # A candidate replaces text in the guidance now in use, after any adopted edits.
    guidance.variant([*(adopted or []), edit])
    return {k: edit[k] for k in ("file", "old", "new")}


def sources(config):
    """Installed guidance plus, in order, edits Self-Improvement adopted or is testing."""
    return guidance.sources(config.get("guidance"))


def adopted(config):
    """Guidance edits saved in this configuration. A candidate config may add one more."""
    edits = config.get("guidance") or []
    return edits if isinstance(edits, list) else [edits]


def prompt_versions(config):
    edit = config.get("guidance")
    if not edit:
        return PROMPT_VERSIONS
    texts = guidance.variant(edit)[1]
    return {job: digest(texts[name]) for job, name in PROMPTS.items()}


def snapshot(config, setup):
    values = effective(config)
    prompts = prompt_versions(config)
    dependencies = digest([SOURCE, IMPLEMENTATION, PROMPTS, prompts, guidance.REQUESTS, setup])
    return {
        "version": digest([dependencies, values]),
        "dependencies": dependencies,
        "settings": values,
        "prompts": prompts,
    }


def limits(config, assess):
    values = effective(config)
    if assess:
        return values["assessment_min_examples"], values["assessment_max_examples"]
    return 1, values["diagnosis_max_examples"]

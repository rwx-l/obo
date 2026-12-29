"""Local draft checks and input for a separately approved, read-only review."""

import difflib
import os
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import composition, folders, guidance, libraries, model, review_files, routes, skills
from .common import Problem, digest, directory, require

HARNESS_ROLES = {
    guidance.EXPERIMENT_HARNESS: (
        "Self-Improvement",
        "Tests Discovery settings against the current version.",
        "On local checks and authorised scheduled experiments.",
        "Only a separately delegated passing batch trial can affect scheduled scans.",
    ),
    guidance.IMPROVEMENTS: (
        "Continuous improvement",
        "Looks for recurring problems and tests alternative Discovery settings locally.",
        "On project activation and every five minutes while Obo is open.",
        "Prepares suggestions. Model requests, file edits and deployment remain separate.",
    ),
    guidance.INTEGRITY_HARNESS: (
        "Asset integrity",
        "Audits Library assets, dependencies and prompt contracts.",
        "On Library scans and separately approved semantic reviews.",
        "Reports evidence and suggested checks. Never edits or removes assets.",
    ),
    "harnesses/discovery.md": (
        "Discovery",
        "Selects evidence and prompts for scans, assessments, diagnoses and discussions.",
        "When scanning conversations or reviewing an existing discovery.",
        "Obo checks approvals, evidence, citations and results. Diagrams document the flow.",
    ),
    "skills/review-discovery-experiment/SKILL.md": (
        "Review a Discovery experiment",
        "Compares the prediction, measured effect and live outcomes.",
        "When reviewing a Self-Improvement study in Evolution.",
        "Advisory only. The scheduler enforces rollout permissions.",
    ),
    "skills/evaluate-discovery/SKILL.md": (
        "Evaluate discovery changes",
        "Guides comparisons of discovery quality, speed and repeatability.",
        "Intended for evaluating changes to a model, prompt or filter.",
        "Obo cannot tell from this file whether an agent used the skill.",
    ),
    "skills/obo-write-spec/SKILL.md": (
        "Write an Obo response spec",
        "Defines the Markdown template shared by response specs and their Library tables.",
        "When creating or revising the fields, choices or presentation of an Obo response.",
        "The response contract and validator determine which values Obo accepts.",
    ),
}


def document(config, path):
    for root in (config["project"], *config["worktrees"]):
        base = Path(root) / "obo/agent"
        if path.is_relative_to(base):
            name = path.relative_to(base).as_posix()
            if name in guidance.FILES:
                return name
    return None


def role(name):
    if not name:
        return None
    title, effect, when, boundary = (guidance.LABELS | HARNESS_ROLES)[name]
    return {"title": title, "effect": effect, "when": when, "boundary": boundary}


def neighbors(app, path, name):
    """Only compare known Obo documents or nearby project prompt documents."""
    if name in guidance.LABELS:
        base = path.parents[1]
        return {key: base / key for key in guidance.LABELS if key != name}
    if path.parent.name.lower() not in {"prompts", "system-prompts", "system_prompts"}:
        return {}
    if not any(
        path.is_relative_to(root) for root in (app.config["project"], *app.config["worktrees"])
    ):
        return {}
    candidates = {}
    with directory(path.parent) as fd, os.scandir(fd) as entries:
        for entry in entries:
            other = path.parent / entry.name
            if (
                other != path
                and not entry.name.startswith(".")
                and entry.name.isprintable()
                and other.suffix.lower() in {".md", ".txt", ".prompt", ".jinja", ".j2"}
                and entry.is_file(follow_symlinks=False)
            ):
                candidates[entry.name] = other
                if len(candidates) > 40:
                    break
    return candidates


def nearby(app, path, name):
    sources = {}
    limited = False
    budget = 512_000
    try:
        candidates = neighbors(app, path, name)
    except folders.UNAVAILABLE:
        return {}, True
    for key, other in sorted(candidates.items()):
        if any(other.is_relative_to(folder) for folder in (app.home, app.config["source"])):
            continue
        if len(sources) >= 40:
            limited = True
            break
        try:
            identity = libraries.directory_identity(other.parent)
            with directory(other.parent) as fd:
                text = skills.contents(fd, other.name, identity=identity)[0]
        except folders.UNAVAILABLE:
            limited = True
            continue
        if len(text) > budget:
            limited = True
            continue
        budget -= len(text)
        sources[key] = text
    return sources, limited


def phrases(text):
    # Ignore case, punctuation and line wrapping. Keep whole words.
    words = re.findall(r"\w+", text.casefold())
    for i in range(len(words) - 7):
        yield tuple(words[i : i + 8])
    # Short complete directives can also migrate between steps.
    for line in text.splitlines():
        words = re.findall(r"\w+", line.casefold())
        if 4 <= len(words) < 8:
            yield tuple(words)


def overlaps(before, after, sources):
    original = Counter(phrases(before))
    added = Counter(phrases(after)) - original
    if not added:
        return
    for key, text in {"": before, **sources}.items():
        match = next((p for p in phrases(text) if p in added), None)
        if match:
            label = guidance.LABELS[key][0] if key in guidance.LABELS else key or "this file"
            yield f"New text repeats wording from {label} (“{' '.join(match)}…”). Check which step should own it."


@dataclass
class Check:
    before: str
    after: str
    report: dict[str, Any]
    sources: dict[str, str]
    view: routes.View | None
    diagrams: dict[str, list[str]]

    def confirm(self, acknowledgment):
        require(not self.report["errors"], "Fix prompt assembly errors before saving.")
        require(
            not acknowledgment or acknowledgment == self.report["signature"],
            "Workflow warnings changed. Review the diff again.",
        )
        require(
            not self.report["warnings"] or acknowledgment == self.report["signature"],
            "Review the workflow warnings before continuing.",
        )

    def request(self, settings, include, goal, diagram=False):
        require(
            type(include) is bool and isinstance(goal, str) and len(goal) <= 2000,
            "Enter a short description of the intended change.",
        )
        require(type(diagram) is bool, "Choose whether to include the diagram.")
        require(
            diagram or not self.report.get("diagramOnly"),
            "Only diagram text changed. Include the diagram to review this change.",
        )
        # Excerpt reviews must never send adjacent, unselected lines.
        patch = difflib.unified_diff(
            self.before.splitlines(keepends=True),
            self.after.splitlines(keepends=True),
            fromfile="original",
            tofile="proposed",
            n=3,
        )
        context = {
            "goal": goal.strip(),
            "workflow_scope": self.report["role"],
            "diff": "".join(line if line.endswith("\n") else line + "\n" for line in patch),
        }
        if self.diagrams and diagram:
            context["authored_diagrams"] = self.diagrams
        if self.report["role"]:
            context["other_obo_steps"] = {
                title: effect
                for title, effect, _, _ in guidance.LABELS.values()
                if title != self.report["role"]["title"]
            }
        if self.view and self.view.paths:
            context[guidance.ROUTES_FIELD] = self.view.context()
        if include:
            context["nearby_documents"] = [
                {
                    "scope": role(key) if key in guidance.LABELS else None,
                    "route_ids": [
                        code for code, value in self.view.related.items() if value == text
                    ]
                    if self.view
                    else [],
                    "text": text,
                }
                for key, text in self.sources.items()
            ]
        return model.request(settings, context, guidance.compose(guidance.WORKFLOW, context))


def check(app, path, before, after, bounds=None, view=None, *, harness=False):
    name = document(app.config, path)
    sources, limited = nearby(app, path, name)
    warnings = []
    errors = []
    evaluations = []
    if name in guidance.LABELS:
        # Keep the checkout's exact names, including files with identical text.
        candidate = {**sources, name: after}
        try:
            evaluations, errors = composition.evaluate(
                candidate, name, before, show_prompt=not bounds, warnings=warnings
            )
        except Problem as exc:
            errors = [str(exc)]
            warnings.append(f"{exc} Check template references before using this change.")
    elif path.suffix.lower() in {".md", ".txt", ".prompt"} and len(after) <= 256_000:
        # Unknown external templates have no Obo contract. Flag new literal
        # contradictions as reviewable warnings rather than blocking the edit.
        previous = set(composition.conflicts(before))
        warnings.extend(issue for issue in composition.conflicts(after) if issue not in previous)
    if view and view.changed:
        warnings.append(
            "The draft changes which prompts Obo can trace or when they run. Check the proposed call order before continuing."
        )
    if view and view.paths:
        labels = {s["id"]: s["name"] for route in view.paths for s in route["steps"]}
        # Prioritize actual workflow peers, including across prompt directories.
        linked = {f"{labels[code]} ({code})": value for code, value in view.related.items()}
        merged = {}
        budget = 512_000
        for key, value in [*linked.items(), *sources.items()]:
            if value in merged.values():
                continue
            if len(merged) >= 40 or len(value) > budget:
                limited = True
                continue
            merged[key] = value
            budget -= len(value)
        sources = merged
    if name in guidance.LABELS:
        tokens = r"\{\{([^{}\n]+)\}\}"
        for ref in sorted(set(re.findall(tokens, before)) - set(re.findall(tokens, after))):
            label = guidance.LABELS[ref][0] if ref in guidance.LABELS else ref
            warnings.append(f"Removed reference to {label}. Check what the model will lose.")
    if max(len(before), len(after)) <= 256_000:
        warnings.extend(overlaps(before, after, sources))
    else:
        limited = True
    report = {
        "role": role(name),
        "routes": view.paths if view else None,
        "partialRoutes": bool(view and view.limited),
        "warnings": warnings,
        "errors": errors,
        "evaluations": evaluations,
        "neighbors": len(sources),
        "limited": limited,
        "subscription": app.config.get("connection", {}).get("provider") == "codex",
        "enabled": bool(app.config.get("connection")),
    }
    original_file, proposed_file = before, after
    # Limit optional disclosure to the reviewed range, even if a line diff would
    # align repeated lines with text outside it.
    start = trim = 0
    if bounds:
        lines = before.splitlines(keepends=True)
        prefix = "".join(lines[: bounds[0] - 1])
        suffix = "".join(lines[bounds[1] :])
        require(
            after.startswith(prefix) and after.endswith(suffix),
            "The change is outside the selected lines.",
        )
        start, trim = len(prefix), len(suffix)
    diagrams = {}
    if harness:
        original = review_files.review_parts(before, start, len(before) - trim)
        proposed = review_files.review_parts(after, start, len(after) - trim)
        if len(original) > 1 or len(proposed) > 1:
            report["hasDiagram"] = True
            if original[1::2] == proposed[1::2]:
                diagrams = {"unchanged": original[1::2]}
            else:
                diagrams = {"original": original[1::2], "proposed": proposed[1::2]}
                report["diagramOnly"] = "".join(original[::2]) == "".join(proposed[::2])
        before = review_files.without_diagrams(original)
        after = review_files.without_diagrams(proposed)
    else:
        before = before[start : len(before) - trim]
        after = after[start : len(after) - trim]
    report["signature"] = digest(
        [
            str(path),
            original_file,
            proposed_file,
            report,
            sources,
            bounds,
            view.evidence if view else None,
        ]
    )
    return Check(before, after, report, sources, view, diagrams)


def validate(reply):
    require(
        isinstance(reply, dict)
        and set(reply) == {"risks", "check"}
        and isinstance(reply["risks"], list)
        and len(reply["risks"]) <= 5
        and all(
            isinstance(s, str) and s.strip() and len(s) <= 600
            for s in [reply["check"], *reply["risks"]]
        ),
        "Invalid workflow review. No change was applied.",
    )
    return reply

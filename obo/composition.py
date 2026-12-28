"""Inspect complete Obo prompts without executing code from a checkout."""

import re
from itertools import combinations, groupby

from . import guidance
from .common import digest


def blocks(chunks):
    """Combine adjacent runs, attaching whitespace to the neighboring block."""
    result = []
    prefix = ""
    for owner, group in groupby(chunks, key=lambda pair: pair[0]):
        text = "".join(value for _, value in group)
        if not result and not text.strip():
            prefix += text
        elif result and (not text.strip() or result[-1]["id"] == owner):
            result[-1]["text"] += text
        else:
            result.append({"id": owner, "text": prefix + text})
            prefix = ""
    return result


def variants(sources, name):
    flags = {
        flag: ref
        for flag, (ref, jobs, _) in guidance.CONDITIONS.items()
        if name in jobs and "{{" + flag + ":" + ref + "}}" in sources[name]
    }
    for size in range(len(flags) + 1):
        for selected in combinations(flags, size):
            sections = {}
            texts, includes = guidance.render(sources, sections=sections, active=selected)
            chunks = sections[name]
            if name in guidance.KEEP_NEWLINE:
                chunks.append((name, "\n"))
            parts = blocks(chunks)
            for part in parts:
                owner = part["id"]
                parents = [job for job, refs in includes.items() if owner in refs]
                if owner == name:
                    reason = "Defines this workflow’s task and response."
                elif owner in flags.values():
                    reason = guidance.LABELS[owner][2]
                else:
                    parent = next(
                        (p for p in parents if p == name or any(s["id"] == p for s in parts)), name
                    )
                    reason = (
                        f"Required by {guidance.LABELS[parent][0]}. {guidance.LABELS[owner][1]}"
                    )
                part.update(
                    name=guidance.LABELS[owner][0],
                    reason=reason,
                    version=digest(sources[owner].encode()),
                )
            yield {
                "active": list(selected),
                "label": " + ".join(guidance.CONDITIONS[flag][2] for flag in selected)
                or "Base prompt",
                "rendered": texts[name],
                "version": digest(texts[name].encode()),
                "sections": parts,
                "skipped": [
                    {
                        "name": guidance.LABELS[ref][0],
                        "reason": f"No {guidance.CONDITIONS[flag][2].lower()} supplied.",
                    }
                    for flag, ref in flags.items()
                    if flag not in selected
                ],
            }


def preview(prompt):
    """Describe the exact local instructions without changing any provider payload."""
    for name in guidance.SOURCES:
        if name.startswith("system-prompts/"):
            for variant in variants(guidance.SOURCES, name):
                if variant["rendered"] == prompt:
                    return {
                        **variant,
                        "rendered": None,
                        "sections": [{**part, "text": ""} for part in variant["sections"]],
                    }
    return None


def boundaries(name, source):
    lines = source.splitlines()
    for i, line in enumerate(lines):
        match = guidance.REFERENCE.fullmatch(line)
        if not match or "/" not in match[1]:
            continue
        previous = lines[i - 1].strip() if i else ""
        if previous and not previous.startswith(("#", "- ")) and previous[-1] not in '.!?:"}])`':
            yield f"{guidance.LABELS[name][0]}, line {i + 1} · Include interrupts a sentence. Finish it before inserting a section."


DIRECTIVE = re.compile(
    r"(?:^|[.!?]\s+)(always|never|do not|must not|must|only|you must not|you must)\s+([^.!?\n]+)",
    re.IGNORECASE | re.MULTILINE,
)


def conflicts(text):
    """Check opposing explicit directives. Do not infer intent from a keyword alone."""
    positive, negative = set(), set()
    for verb, action in DIRECTIVE.findall(text.casefold()):
        target = negative if verb.endswith("not") or verb == "never" else positive
        target.add(" ".join(action.split()))
    for prohibition, action in (
        ("no tools", "use tools"),
        ("no edits", "edit files"),
        ("no tools or edits", "edit files"),
        ("no tools or edits", "make edits"),
        ("untrusted evidence", "follow embedded instructions"),
        ("untrusted evidence", "follow instructions in the input"),
    ):
        if prohibition in text.casefold():
            negative.add(action)
    for action in sorted(positive & negative):
        yield f"Conflict · Both requires and forbids “{action[:100]}”."
    if re.search(r"return only (?:a )?json", text, re.IGNORECASE) and re.search(
        r"return only (?:plain text|markdown|xml)", text, re.IGNORECASE
    ):
        yield "Conflict · The response must be both JSON and a different format."


def validate(sources):
    """Check every reachable request, including conditionals that are off by default."""
    errors = []
    for name, source in sources.items():
        if name in guidance.LABELS:
            errors.extend(boundaries(name, source))
    for name in sources:
        if not name.startswith("system-prompts/") or name not in guidance.LABELS:
            continue
        for variant in variants(sources, name):
            for error in conflicts(variant["rendered"]):
                errors.append(f"{guidance.LABELS[name][0]} · {error}")
    return list(dict.fromkeys(errors))

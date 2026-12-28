"""Inspect complete Obo prompts without executing code from a checkout."""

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

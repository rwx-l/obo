"""Evidence for Library maintenance. Never run code found in a project."""

from pathlib import Path

from . import (
    architecture,
    composition,
    configuration,
    contracts,
    folders,
    guidance,
    harness_detection,
    model,
    routes,
    semantics,
    skills,
)
from . import discovery_harness as harness
from .common import Problem, digest, require
from .configuration import HARNESS, PROMPT, SKILL


def closure(sources, root):
    """Isolate each request so one broken include cannot mask unrelated failures."""
    pending = [root]
    selected = {}
    while pending:
        name = pending.pop()
        if name in selected or name not in sources or name not in guidance.LABELS:
            continue
        selected[name] = sources[name]
        pending.extend(m[1].split(":")[-1] for m in guidance.REFERENCE.finditer(sources[name]))
    return selected


def contract_failures(sources, prompts):
    """Confirmed request-contract failures for these prompts. Integrate requires none."""
    failures = []
    for job in prompts:
        selected = closure(sources, job)
        try:
            for variant in composition.variants(selected, job):
                failures.extend(
                    f"{guidance.LABELS[job][0]} · {error}"
                    for error in composition.exercise(job, variant, selected)
                )
        except Problem as exc:
            failures.append(f"{guidance.LABELS[job][0]} · {exc}")
    return list(dict.fromkeys(failures))


def simulate_removal(job, sources, ref):
    # Drop only the include in an isolated copy. Other requests keep their original inputs.
    candidate = {name: text.replace("{{" + ref + "}}", "") for name, text in sources.items()}
    try:
        cases = list(composition.variants(candidate, job))
        if not any(list(composition.exercise(job, case, candidate)) for case in cases):
            return f"{len(cases)} variant{'s' if len(cases) != 1 else ''} passed without {ref}."
    except Problem:
        pass
    return f"Local request checks failed without {ref}."


def requests(config, add):
    count = 0
    for folder, sources in config.bundles.items():
        for name in sorted(sources.keys() & guidance.LABELS.keys()):
            owner = config.prompt_keys[folder / name, ""]
            for issue in composition.spec_gaps(name, sources[name]):
                add(
                    owner,
                    "Suspected",
                    "Response spec drift",
                    issue,
                    "Compare the topic with the response fields and validator.",
                )
            for match in guidance.REFERENCE.finditer(sources[name]):
                ref = match[1].split(":")[-1]
                if ref.startswith(("specs/", "instructions/")) and ref not in sources:
                    add(
                        owner,
                        "Confirmed",
                        "Invalid include",
                        ref[:160],
                        "Restore the referenced section or fix its name in this checkout.",
                    )
        for job in composition.CONTRACTS:
            key = config.prompt_keys.get((folder / job, ""))
            if not key:
                continue
            selected = closure(sources, job)
            for flag, (_, jobs, label) in guidance.CONDITIONS.items():
                if job in jobs and not guidance.has_condition(sources[job], flag):
                    add(
                        key,
                        "Confirmed",
                        "Missing condition",
                        label,
                        "Restore the conditional include.",
                    )
            try:
                for variant in composition.variants(selected, job):
                    count += 1
                    for error in composition.exercise(job, variant, selected):
                        add(
                            key,
                            "Confirmed",
                            "Request contract",
                            error,
                            "Check the prompt and required sections.",
                            case=variant["label"],
                        )
                    for error in composition.conflicts(variant["rendered"]):
                        add(
                            key,
                            "Suspected",
                            "Conflicting directives",
                            error,
                            "Check which rule applies in this request.",
                            case=variant["label"],
                        )
                _, includes = guidance.render(selected)
                for ref in sorted(composition.extra_sections(job, includes)):
                    add(
                        key,
                        "Suspected",
                        "Additional responsibility",
                        simulate_removal(job, selected, ref),
                        "Check the impact on model behavior before removing this section.",
                        config.prompt_keys[folder / ref, ""],
                    )
            except Problem as exc:
                add(
                    key, "Confirmed", "Assembly failed", str(exc), "Repair the template and rescan."
                )
    return count


def audit(config, app):
    findings = {}

    def add(asset, status, check, evidence, action, related=None, *, case=None):
        row = findings.setdefault(
            (asset, check, evidence, related),
            {
                "asset": asset,
                "status": status,
                "check": check,
                "evidence": evidence,
                "action": action,
                "related": related,
                "cases": [],
            },
        )
        if case:
            row["cases"].append(case)

    variants = requests(config, add)
    inspect_assets(config, app, add)
    return {"findings": list(findings.values()), "variants": variants}


def operation_names(config, app, target):
    if isinstance(target, str):
        path = Path(config.items[target]["absolute"])
        try:
            text = config.read_item(app, target)[0]
        except folders.UNAVAILABLE:
            return None
    else:
        path, signature = target
        text = next(
            (
                source
                for modules in config.modules.values()
                if (source := modules.get(path.name)) and digest(source.encode()) == signature
            ),
            None,
        )
        if text is None:
            return None
    lang = semantics.LANGUAGES.get(path.suffix.lower())
    if lang is None or len(text) > harness_detection.MAX_CHARS:
        return None
    tree = semantics.Parser(semantics.grammar(lang)).parse(text.encode())
    if tree.root_node.has_error:
        return None
    return {
        semantics.name_of(n)
        for n in routes.nodes(tree.root_node)
        if semantics.is_operation(n, lang)
    }


def check_harness(config, app, item, text, add, linked, operations):
    key = item["id"]
    if item.get("discoveryHarness"):
        try:
            harness.parse(text)
        except Problem as exc:
            add(
                key,
                "Confirmed",
                "Harness settings",
                str(exc),
                "Check the defaults and prompt mappings.",
            )
        for name in harness.DEPENDENCIES:
            if (Path(item["absolute"]).parents[1] / name, "") not in config.prompt_keys:
                add(
                    key, "Unknown", "Unresolved prompt", name, "Check the checkout and scan limits."
                )
    for position, flow in enumerate(architecture.diagrams(config, app, item, text), 1):
        label = flow.get("title") or f"Diagram {position}"
        if "error" in flow:
            add(
                key,
                "Unknown",
                "Diagram unavailable",
                f"{label} · {flow['error']}",
                "Check the diagram syntax and dependencies.",
            )
        if flow.get("changed"):
            add(
                key,
                "Suspected",
                "Implementation drift",
                f"{label} · Linked sources changed since this diagram was first observed.",
                "Compare the steps against their implementations.",
            )
        for node in flow.get("nodes", []):
            where = f"{label} · {node['label']}"
            if node.get("missingAsset"):
                add(
                    key,
                    "Unknown",
                    "Unresolved asset",
                    where,
                    "Check the diagram link against this inventory.",
                )
            if node.get("assetId"):
                linked.add(node["assetId"])
            if node.get("linked"):
                target, symbol = config.steps[node["step"]][3]
                if target not in operations:
                    operations[target] = operation_names(config, app, target)
                if symbol not in (operations[target] or set()):
                    add(
                        key,
                        "Unknown",
                        "Unresolved operation",
                        f"{where} · {symbol}",
                        "Check that the referenced symbol exists and can be parsed.",
                    )
            if node.get("linked") is False:
                add(
                    key,
                    "Unknown",
                    "Unresolved operation",
                    where,
                    "Check the module reference and scan coverage.",
                )


def called_prompts(config, runners):
    # Use inventory keys only. Never let a literal in a runner open a file.
    assets = {
        (Path(i["absolute"]), i["symbol"]): key
        for key, i in config.items.items()
        if i["classification"] == PROMPT and i["origin"] != "Obo built-in"
    }
    for root in config.roots:
        nested = [r for r in config.roots if r != root and r.is_relative_to(root)]

        def local(path, root=root, nested=nested):
            return path.is_relative_to(root) and not any(path.is_relative_to(r) for r in nested)

        documents = {path for path, symbol in assets if not symbol and local(path)}
        definitions = {k: config.parts[assets[k]] for k in assets if k[1] and local(k[0])}
        if not documents and not definitions:
            continue
        for path, source in runners.items():
            if not local(path):
                continue
            trace = routes.Trace(root, path, source, documents, definitions)
            try:
                for state in trace.run():
                    for ref, _ in state.steps:
                        if ref and ref.key in assets:
                            yield assets[ref.key]
            except RecursionError:
                continue


def inspect_assets(config, app, add):
    seen = {}
    linked = set()
    operations = {}
    runners = {}
    for key, item in sorted(config.items.items()):
        path = Path(item["absolute"])
        kind = item["classification"]
        part = config.parts.get(key)
        try:
            text = part.source if part else config.read_item(app, key)[0]
        except folders.UNAVAILABLE:
            add(
                key,
                "Unknown",
                "Source unavailable",
                "Could not verify this version.",
                "Refresh the Library.",
            )
            continue
        if kind == HARNESS:
            check_harness(config, app, item, text, add, linked, operations)
            if path.suffix in configuration.CODE and len(text) <= harness_detection.MAX_CHARS:
                runners[path] = text
        if kind == SKILL:
            try:
                _, text, _ = skills.split(text)
            except Problem as exc:
                add(
                    key,
                    "Confirmed",
                    "Skill metadata",
                    str(exc),
                    "Supply a skill name and description in the frontmatter.",
                )
        if not text.strip():
            add(
                key,
                "Confirmed",
                "Empty asset",
                "No body text.",
                "Restore the intended content or check whether the asset is still needed.",
            )
            continue
        if item["symbol"] and part and part.text is None:
            add(
                key,
                "Unknown",
                "Dynamic prompt",
                "The local parser could not assemble this definition.",
                "Check the value at the model call.",
            )
        if kind == HARNESS and path.suffix != ".md":
            continue
        if not part or item["symbol"]:
            for error in composition.conflicts(part.text if part and part.text else text):
                add(
                    key,
                    "Suspected",
                    "Conflicting directives",
                    error,
                    "Check conditions and exceptions before consolidating.",
                )
        if part and not item["symbol"]:
            for error in composition.boundaries(path.relative_to(path.parents[1]).as_posix(), text):
                add(key, "Suspected", "Interrupted sentence", error, "Check the include location.")
        body = part.text if item["symbol"] and part and part.text else text
        signature = (item["origin"] == "Obo built-in", digest(" ".join(body.split()).encode()))
        if other := seen.get(signature):
            add(
                key,
                "Suspected",
                "Repeated content",
                "Bodies match after normalizing whitespace.",
                "Check both scopes and consumers before consolidating.",
                other,
            )
        else:
            seen[signature] = key

    for folder, sources in config.bundles.items():
        reachable = set()
        for job in composition.CONTRACTS:
            reachable.update(closure(sources, job))
        for name in sorted((sources.keys() & guidance.LABELS.keys()) - reachable):
            key = config.prompt_keys[folder / name, ""]
            add(
                key,
                "Unknown",
                "No known consumer",
                "No inventoried Obo request includes this section.",
                "Check removed includes, other callers and scan coverage.",
            )
    linked.update(called_prompts(config, runners))
    for key, item in config.items.items():
        if (
            item["classification"] == PROMPT
            and not item.get("role")
            and not item["workflows"]
            and key not in linked
        ):
            add(
                key,
                "Unknown",
                "No known consumer",
                "No inclusion, diagram link or supported runner call was found. Other callers may exist.",
                "Check the entry point and usage before considering removal.",
            )


def request(app, selection):
    context = configuration.discovery_assets(app, selection, integrity=True)
    require(
        context and any(i.get("text", "").strip() for i in context["items"]),
        "Select asset text or lines to review.",
    )
    prompt = guidance.compose(guidance.INTEGRITY, context)
    return model.request(app.config["connection"], context, prompt), context


def validate(reply, context, selection):
    error = "Invalid integrity review or unsupported quotation. No changes were made."

    def valid(value):
        return isinstance(value, str) and value.strip() and len(value) <= 600

    require(
        isinstance(reply, dict)
        and set(reply) == {"limits", "findings"}
        and valid(reply["limits"])
        and isinstance(reply["findings"], list)
        and len(reply["findings"]) <= 8,
        error,
    )
    sources = {
        item["id"]: (choice["id"], item.get("text", ""))
        for item, choice in zip(context["items"], selection, strict=True)
    }
    findings = []
    for finding in reply["findings"]:
        require(
            isinstance(finding, dict)
            and set(finding) == {"check", "asset", "quote", "reason", "action"}
            and all(valid(v) for v in finding.values())
            and finding["check"] in contracts.INTEGRITY_CHECKS
            and finding["asset"] in sources,
            error,
        )
        key, text = sources[finding["asset"]]
        require(finding["quote"] in text and "[Diagram omitted]" not in finding["quote"], error)
        findings.append(
            {
                "asset": key,
                "status": "Suspected",
                "check": finding["check"],
                "evidence": finding["quote"],
                "reason": finding["reason"],
                "action": finding["action"],
                "related": None,
                "cases": [],
            }
        )
    return {"findings": findings, "limits": reply["limits"]}

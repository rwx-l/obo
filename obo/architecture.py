"""Read diagram metadata locally. No path from Markdown is opened or executed."""

import os
import re
from pathlib import Path
from typing import Any

from tree_sitter import Parser

from . import contracts, discovery, folders, guidance, harness_detection, routes
from . import discovery_harness as harness
from .common import Problem, digest, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS diagram_baselines(
 project TEXT, source TEXT, asset TEXT, diagram TEXT, implementation TEXT,
 PRIMARY KEY(project, source, asset));
"""

IDENT = r"[A-Za-z_][a-zA-Z_0-9-]{0,63}"
NODE = re.compile(rf'({IDENT})(?:\[(?:"([^"]{{1,100}})"|([^\[\]"]{{1,100}}))\])?')
META = re.compile(rf"%%\s+(asset|note|code|sample)\s+({IDENT})\s+(.{{1,500}})")
UNSUPPORTED = "Use a small top-down Mermaid flowchart with rectangular nodes and --> arrows."


def parse(block):
    """Support a bounded, acyclic subset. Render labels as plain text in React."""
    require(len(block) <= 16000, UNSUPPORTED)
    nodes: dict[str, dict[str, Any]] = {}
    edges = []
    metadata = []
    title = None
    header = False
    for line in block.splitlines():
        line = line.strip().removesuffix(";").strip()
        if not line:
            continue
        if line.startswith("%%"):
            if line.startswith("%% title "):
                title = line[9:89]
            elif match := META.fullmatch(line):
                metadata.append(match.groups())
            continue
        if not header:
            require(re.fullmatch(r"(?:flowchart|graph)\s+(?:TD|TB)", line), UNSUPPORTED)
            header = True
            continue
        previous = None
        for token in line.split("-->"):
            match = NODE.fullmatch(token.strip())
            if not match:
                raise Problem(UNSUPPORTED)
            key, quoted, label = match.groups()
            node = nodes.setdefault(key, {"id": key, "label": key})
            if quoted or label:
                node["label"] = quoted or label
            if previous is not None:
                edges.append([previous, key])
            previous = key
            require(len(nodes) <= 32 and len(edges) <= 48, UNSUPPORTED)
    require(nodes, UNSUPPORTED)
    for kind, key, value in metadata:
        require(key in nodes and kind not in nodes[key], "Check the diagram’s node references.")
        nodes[key][kind] = value
    rows = []
    remaining = set(nodes)
    while remaining:
        blocked = {b for a, b in edges if a in remaining}
        row = [key for key in nodes if key in remaining and key not in blocked]
        require(row, "This diagram contains a cycle. Open the Markdown to follow its arrows.")
        rows.append(row)
        remaining.difference_update(row)
    return {"title": title, "nodes": list(nodes.values()), "rows": rows, "edges": edges}


def functions(source):
    """Index unambiguous Python definitions and direct call expressions in source order."""
    root = Parser(routes.PYTHON).parse(source.encode()).root_node
    if root.has_error:
        return {}
    result = {}
    for node in routes.nodes(root):
        if node.type != "function_definition":
            continue
        name = routes.text(routes.child(node, "name"))
        if name in result:
            result[name] = None
            continue
        calls = []
        pending = [routes.child(node, "body")]
        while pending and len(calls) < 41:
            item = pending.pop()
            if item.type in ("function_definition", "class_definition", "lambda"):
                continue
            if item.type == "call":
                callee = routes.child(item, "function")
                if callee.end_byte - callee.start_byte <= 90:
                    label = routes.text(callee)
                    if re.fullmatch(r"[a-zA-Z_]\w*(?:\.\w+)*", label):
                        calls.append({"name": label, "line": item.start_point.row + 1})
            pending.extend(reversed(item.named_children))
        result[name] = {
            "line": node.start_point.row + 1,
            "end": node.end_point.row + 1,
            "calls": calls[:40],
            "limited": len(calls) > 40,
        }
    return result


def scan_sample():
    # Use the running app's builder with synthetic evidence.
    example = {
        "id": "E1",
        "request": "Run tests",
        "reply": "Used pip",
        contracts.FOLLOW_UP: "Use uv",
    }
    _, context, _ = discovery.request(
        {"connection": {"model": "preview"}}, [example], {"p": ("Example", None)}
    )
    return context


def diagrams(config, app, item, text):
    path = Path(item["absolute"])
    if path.suffix.lower() != ".md" or item["classification"] != "Harness improvement":
        return []
    flows = []
    index = {}
    for kind, block in guidance.harness_sections(text):
        if kind == "mermaid":
            if block is None:
                flows.append({"error": "Close the Mermaid block to preview the diagram."})
            else:
                flows.append(describe(config, app, item, path, block, len(flows), index))
            if len(flows) == 4:
                break
    return flows


def describe(config, app, item, path, block, position, index):
    try:
        flow = parse(block)
    except Problem as exc:
        return {"error": str(exc)}

    installed = item["origin"] == "Obo built-in"
    roots = [guidance.ROOT] if installed else config.roots

    def scope(file):
        return max(
            (r for r in roots if file.is_relative_to(r)), key=lambda r: len(r.parts), default=None
        )

    root = scope(path)
    assets = {}
    for entry in config.items.values():
        if (entry["origin"] == "Obo built-in") == installed:
            key = Path(entry["absolute"]), entry["symbol"]
            assets.setdefault(key, []).append(entry)

    def resolve(ref):
        name, _, symbol = ref.partition("#")
        target = Path(os.path.normpath(path.parent / name))
        matches = assets.get((target, symbol), [])
        if root and not Path(name).is_absolute() and scope(target) == root and len(matches) == 1:
            return matches[0]
        return None

    modules = config.modules.get(path, {})
    builtin_discovery = path.name == "discovery.md" and (
        installed or (root and path == root / "obo/agent" / harness.DOCUMENT)
    )
    if builtin_discovery:
        modules = {**config.modules.get(path.with_name("model-requests.md"), {}), **modules}
    observed = {name: digest(source.encode()) for name, source in modules.items()}
    pending = []
    for node in flow["nodes"]:
        if ref := node.pop("asset", None):
            if asset := resolve(ref):
                node["assetId"] = asset["id"]
                pending.append(asset["id"])
            else:
                node["missingAsset"] = ref
        if code := node.get("code"):
            module, _, symbol = code.partition("#")
            if module not in index:
                source = modules.get(module)
                # Ordinary projects can refer to a Python harness already in
                # their inventory. Never use a diagram path for a filesystem read.
                if (
                    source is None
                    and module.endswith(".py")
                    and (runner := resolve(module))
                    and runner["classification"] == "Harness improvement"
                ):
                    pending.append(runner["id"])
                    try:
                        source, _ = config.read_item(app, runner["id"])
                    except folders.UNAVAILABLE:
                        source = None
                index[module] = (
                    functions(source)
                    if source and len(source) <= harness_detection.MAX_CHARS
                    else {}
                )
            node["definition"] = index[module].get(symbol)
        if node.pop("sample", None) == "scan" and builtin_discovery:
            try:
                node["context"] = scan_sample()
            except Problem as exc:
                node["sampleError"] = str(exc)
    while pending:
        key = pending.pop()
        if key not in observed:
            linked = config.items[key]
            observed[key] = linked["sha256"]
            pending.extend(linked["includes"])
    # Keep the first observed implementation for this diagram until its text changes.
    args = (*config.context, item["id"] if not position else f"{item['id']}#{position}")
    db = app.db
    revision, signature = digest(block), digest(observed)
    with db:
        prior = db.execute(
            "SELECT diagram, implementation FROM diagram_baselines WHERE project=? AND source=? AND asset=?",
            args,
        ).fetchone()
        if not prior or prior["diagram"] != revision:
            db.execute(
                "INSERT OR REPLACE INTO diagram_baselines VALUES(?,?,?,?,?)",
                (*args, revision, signature),
            )
        elif prior["implementation"] != signature:
            flow["changed"] = True
    return flow

"""Read diagram metadata locally. No path from Markdown is opened or executed."""

import os
import re
from pathlib import Path
from typing import Any

from . import contracts, discovery, guidance, semantics
from . import discovery_harness as harness
from .common import Problem, digest, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS diagram_baselines(
 project TEXT, source TEXT, asset TEXT, diagram TEXT, implementation TEXT,
 PRIMARY KEY(project, source, asset));
"""

IDENT = r"[A-Za-z_][a-zA-Z_0-9-]{0,63}"
NODE = re.compile(rf'({IDENT})(?:\[(?:"([^"]{{1,100}})"|([^\[\]"]{{1,100}}))\])?')
META = re.compile(
    rf"%%\s+(asset|note|code|sample|{'|'.join(semantics.VIEWS)})\s+({IDENT})\s+(.{{1,500}})"
)
UNSUPPORTED = "This diagram uses an unsupported layout."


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
    for node in nodes.values():
        node["declarations"] = {view: node.pop(view) for view in semantics.VIEWS if view in node}
    rows = []
    remaining = set(nodes)
    while remaining:
        blocked = {b for a, b in edges if a in remaining}
        row = [key for key in nodes if key in remaining and key not in blocked]
        require(row, "This diagram contains a cycle. The order cannot be determined.")
        rows.append(row)
        remaining.difference_update(row)
    return {"title": title, "nodes": list(nodes.values()), "rows": rows, "edges": edges}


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
    for kind, block in guidance.harness_sections(text):
        if kind == "mermaid":
            if block is None:
                flows.append({"error": "Close the Mermaid block to preview the diagram."})
            else:
                flows.append(describe(config, app, item, path, block, len(flows)))
            if len(flows) == 4:
                break
    return flows


def describe(config, app, item, path, block, position):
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
    observed = {name: digest(source.encode()) for name, source in modules.items()}
    # Keep trusted inventory references local. The UI only gets an opaque step ID.
    targets = {name: (path.parents[2] / name, observed[name]) for name in modules}
    pending = []
    for node in flow["nodes"]:
        if ref := node.pop("asset", None):
            if asset := resolve(ref):
                node["assetId"] = asset["id"]
                pending.append(asset["id"])
            else:
                node["missingAsset"] = True
        link = None
        if code := node.pop("code", None):
            module, _, symbol = code.partition("#")
            if (
                module not in targets
                and (runner := resolve(module))
                and runner["classification"] == "Harness improvement"
            ):
                observed[runner["id"]] = runner["sha256"]
                targets[module] = runner["id"]
            if module in targets and symbol:
                link = (targets[module], symbol)
            node["linked"] = bool(link)
        step = digest([item["id"], item["sha256"], position, node["id"], observed])
        node["step"] = step
        config.steps[step] = (item["id"], position, node, link)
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

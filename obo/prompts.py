"""Read prompt definitions as data. Never import or execute project modules."""

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

from .common import Problem, require

Key = tuple[Path, str]


@dataclass
class Definition:
    name: str
    purpose: str
    lines: tuple[int, int] | None
    source: str
    text: str | None = None
    includes: list[Key] = field(default_factory=list)
    workflows: list[Key] = field(default_factory=list)
    sections: list[tuple[Key, str]] = field(default_factory=list)


def prompt_name(name):
    return bool(
        re.search(r"(?:^|_)(?:prompt|system_message|system_instructions)$", name, re.IGNORECASE)
    ) or name.endswith(("Prompt", "SystemMessage"))


def definitions(files: dict[Path, str]):
    """Resolve string literals, static concatenation and literal-list joins only."""
    nodes: dict[Key, ast.expr] = {}
    result: dict[Key, Definition] = {}
    roots: list[Key] = []
    imports: dict[Key, Key] = {}
    for path, text in files.items():
        if path.suffix != ".py":
            for m in re.finditer(
                r"""(?m)^[ \t]*(?:export\s+)?(?:const|let|var)\s+(\w+)[ \t]*(?::[ \t]*string[ \t]*)?=[ \t]*(`[^`]*`|"[^"\n]*"|'[^'\n]*')[ \t]*;?[ \t]*$""",
                text,
            ):
                name, value = m.groups()
                if prompt_name(name):
                    start = text.count("\n", 0, m.start()) + 1
                    result[path, name] = Definition(
                        name,
                        "Prompt literal in project source.",
                        (start, start + m[0].count("\n")),
                        m[0],
                        value[1:-1] if "${" not in value and "\\" not in value else None,
                    )
            continue
        try:
            tree = ast.parse(text)
        except (ValueError, SyntaxError, RecursionError):
            continue
        lines = text.splitlines()
        for statement in tree.body:
            if isinstance(statement, ast.ImportFrom) and statement.level <= 1:
                for item in statement.names:
                    module = statement.module or item.name
                    if "." not in module:
                        imports[path, item.asname or item.name] = (
                            path.with_name(module + ".py"),
                            item.name if statement.module is not None else "",
                        )
                continue
            if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
                target = statement.targets[0]
            elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
                target = statement.target
            else:
                continue
            if not isinstance(target, ast.Name) or statement.value is None:
                continue
            # Obo's Markdown loaders reference files already indexed as documents.
            if (
                path.parent.name == "obo"
                and isinstance(statement.value, ast.Call)
                and isinstance(func := statement.value.func, ast.Attribute)
                and func.attr == "text"
                and isinstance(func.value, ast.Name)
                and func.value.id == "guidance"
            ):
                continue
            name = target.id
            key = path, name
            nodes[key] = statement.value
            if prompt_name(name):
                roots.append(key)
            start = statement.lineno
            end = statement.end_lineno or start
            purpose = (
                "Prompt defined in project source."
                if prompt_name(name)
                else "Shared prompt instructions."
            )
            result[key] = Definition(name, purpose, (start, end), "\n".join(lines[start - 1 : end]))

    def render(node, owner, stack, budget):
        budget[0] -= 1
        require(budget[0] >= 0 and len(stack) <= 20, "Prompt too complex.")
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            value = [(owner, node.value)] if node.value else []
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            value = render(node.left, owner, stack, budget) + render(
                node.right, owner, stack, budget
            )
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "join"
            and len(node.args) == 1
            and not node.keywords
            and isinstance(node.args[0], ast.Name)
        ):
            seq = nodes.get((owner[0], node.args[0].id))
            if not isinstance(seq, (ast.List, ast.Tuple)) or len(seq.elts) > 100:
                raise Problem("Dynamic list.")
            sep = render(node.func.value, owner, stack, budget)
            require(sum(len(text) for _, text in sep) <= 32, "Long separator.")
            value = []
            for i, child in enumerate(seq.elts):
                if i:
                    value.extend(sep)
                value.extend(render(child, owner, stack, budget))
        else:
            if isinstance(node, ast.Name):
                ref = imports.get((owner[0], node.id), (owner[0], node.id))
            elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                module = imports.get((owner[0], node.value.id))
                if module is None or module[1]:
                    raise Problem("Unknown import.")
                ref = (module[0], node.attr)
            else:
                raise Problem("Dynamic prompt.")
            require(ref in nodes and ref not in stack, "Unresolved prompt.")
            value = render(nodes[ref], ref, stack | {ref}, budget)
            result[ref].sections = value
            result[ref].text = "".join(text for _, text in value)
            if ref not in result[owner].includes:
                result[owner].includes.append(ref)
        require(sum(len(text) for _, text in value) <= 128_000, "Long prompt.")
        return value

    for key in roots:
        try:
            result[key].sections = render(nodes[key], key, {key}, [256])
            result[key].text = "".join(text for _, text in result[key].sections)
        except (Problem, RecursionError):
            pass
    keep = link_workflows(result, roots)
    return {key: value for key, value in result.items() if key in keep or key not in nodes}


def link_workflows(result, roots):
    keep = set(roots)
    for root in roots:
        pending = result[root].includes.copy()
        while pending:
            key = pending.pop()
            if root not in result[key].workflows:
                result[key].workflows.append(root)
                keep.add(key)
                pending.extend(result[key].includes)
    return keep

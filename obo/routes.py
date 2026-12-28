"""Trace possible prompt call paths through syntax trees. All paths are inventory keys."""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import tree_sitter_python
import tree_sitter_typescript
from tree_sitter import Language, Parser

from . import harness_detection, prompts
from .common import digest

PYTHON = Language(tree_sitter_python.language())
TYPESCRIPT = Language(tree_sitter_typescript.language_typescript())
TSX = Language(tree_sitter_typescript.language_tsx())
WRAPPER = re.compile(
    r"(?:run|apply|send|call|invoke|execute)_?(?:prompt|llm|model)$", re.IGNORECASE
)
CALLS = {"call", "call_expression"}
FUNCTIONS = {
    "function_definition",
    "function_declaration",
    "method_definition",
    "arrow_function",
    "function_expression",
}
BLOCKS = {"block", "statement_block", "module", "program", "else_clause"}
ASSIGNMENTS = {"assignment", "assignment_expression", "variable_declarator"}
MAX_PATHS = 32
MAX_STEPS = 24


def text(node):
    return node.text.decode() if node else ""


def child(node, key):
    return node.child_by_field_name(key)


def nodes(root):
    pending = [root]
    while pending:
        node = pending.pop()
        yield node
        pending.extend(reversed(node.named_children))


def assignment(node):
    if node.type == "variable_declarator":
        return child(node, "name"), child(node, "value")
    return child(node, "left"), child(node, "right")


@dataclass(frozen=True)
class Reference:
    key: prompts.Key
    inferred: bool = False


@dataclass
class State:
    bindings: dict[str, Reference]
    steps: tuple[tuple[Reference | None, int], ...] = ()
    choices: tuple[str, ...] = ()
    stopped: bool = False

    def branch(self, label):
        return State(self.bindings.copy(), self.steps, (*self.choices, label))


class Trace:
    """Enumerate bounded alternatives per entry point, with branch-local bindings."""

    def __init__(self, root, path, source, documents, definitions):
        self.root = root
        self.path = path
        self.documents = documents
        self.definitions = definitions
        self.modules = {p for p, _ in definitions}
        self.python = path.suffix == ".py"
        language = PYTHON if self.python else TSX if path.suffix in (".tsx", ".jsx") else TYPESCRIPT
        self.tree = Parser(language).parse(source.encode())
        self.limited = self.tree.root_node.has_error
        self.budget = 30_000
        self.functions = {}

    def literal(self, value, inferred=False):
        if not value or len(value) > 500 or value.startswith("/") or "\\" in value:
            return None
        exact = {
            Path(os.path.normpath(base / value)) for base in (self.root, self.path.parent)
        } & self.documents
        if len(exact) == 1:
            return Reference((exact.pop(), ""), inferred)
        if "/" not in value and value not in (".", ".."):
            matches = [p for p in self.documents if value in (p.name, p.stem)]
            if len(matches) == 1:
                return Reference((matches[0], ""), True)
        return None

    def imports(self, node, bindings):
        if self.python:
            module = text(child(node, "module_name"))
            for name in node.children_by_field_name("name"):
                target = text(child(name, "name") or name)
                alias = text(child(name, "alias")) or target
                module_name = module if module.strip(".") else module + target
                base = self.path.parent if module_name.startswith(".") else self.root
                if module_name.startswith(".."):
                    continue
                relative = module_name.lstrip(".").replace(".", "/") + ".py"
                paths = {base / relative, self.path.parent / relative} & self.modules
                if len(paths) != 1:
                    continue
                for key in self.definitions:
                    if key[0] not in paths:
                        continue
                    if not module.strip("."):
                        bindings[alias + "." + key[1]] = Reference(key)
                    elif key[1] == target:
                        bindings[alias] = Reference(key)
        else:
            src = text(child(node, "source"))[1:-1]
            if not src.startswith("."):
                return
            path = Path(os.path.normpath(self.path.parent / src))
            for spec in nodes(node):
                if spec.type != "import_specifier":
                    continue
                symbol = text(child(spec, "name"))
                local = text(child(spec, "alias")) or symbol
                matches = [
                    key
                    for key in self.definitions
                    if key[1] == symbol and path in (key[0], key[0].with_suffix(""))
                ]
                if len(matches) == 1:
                    bindings[local] = Reference(matches[0])

    def resolve(self, node, env, depth=0, loader=False):
        if not node or depth > 15:
            return None
        kind = node.type
        if kind in (
            "identifier",
            "attribute",
            "member_expression",
            "shorthand_property_identifier",
        ):
            return env.get(text(node))
        if kind in ("string", "template_string"):
            raw = text(node)
            if raw[:1] in ("'", '"', "`") and "${" not in raw:
                value = raw[1:-1]
                if loader or Path(value).suffix:
                    return self.literal(value, not loader)
            return None
        if kind in FUNCTIONS or kind in ("conditional_expression", "ternary_expression", "lambda"):
            return None
        if kind in CALLS:
            func = child(node, "function")
            name = text(func).rsplit(".", 1)[-1]
            if name in ("read_text", "read", "format", "strip") and func:
                return self.resolve(child(func, "object"), env, depth + 1, True)
            if name not in (
                "load",
                "read",
                "load_prompt",
                "loadPrompt",
                "read_prompt",
                "readPrompt",
                "readFile",
                "readFileSync",
                "Path",
                "open",
                "text",
            ):
                return None
            args = child(node, "arguments")
            return (
                self.resolve(
                    args.named_child(0) if args.named_child_count else None, env, depth + 1, True
                )
                if args
                else None
            )
        if kind == "keyword_argument" or kind == "pair":
            return self.resolve(child(node, "value"), env, depth + 1, loader)
        if kind == "binary_operator" and text(child(node, "operator")) == "/":
            parts = []
            while node.type == "binary_operator" and text(child(node, "operator")) == "/":
                right = child(node, "right")
                if not right or right.type != "string":
                    return None
                parts.append(text(right)[1:-1])
                node = child(node, "left")
            return self.literal("/".join(reversed(parts)), True)
        refs = {
            ref
            for part in node.named_children
            if (ref := self.resolve(part, env, depth + 1, loader))
        }
        return refs.pop() if len(refs) == 1 else None

    def block(self, statements, states, stack=()):
        for statement in statements:
            if self.budget <= 0:
                self.limited = True
                break
            following = []
            for state in states:
                if state.stopped:
                    following.append(state)
                else:
                    following.extend(self.visit(statement, state, stack))
                if len(following) > MAX_PATHS:
                    self.limited = True
                    break
            states = following[:MAX_PATHS]
        return states

    def visit(self, node, state, stack):
        self.budget -= 1
        kind = node.type
        if (
            self.budget <= 0
            or node.has_error
            or len(state.steps) >= MAX_STEPS
            or len(state.choices) >= 16
        ):
            self.limited = True
            state.stopped = True
            return [state]
        if kind in BLOCKS | {
            "expression_statement",
            "lexical_declaration",
            "variable_declaration",
            "export_statement",
        }:
            return self.block(node.named_children, [state], stack)
        if kind in ("import_statement", "import_from_statement"):
            self.imports(node, state.bindings)
        if kind in ("if_statement", "elif_clause"):
            test = text(child(node, "condition")).strip("() ")
            label = test if re.fullmatch(r"(?:not |!)?[\w.]{1,60}", test) else "condition"
            negated = label.startswith(("not ", "!"))
            label = label.removeprefix("not ").removeprefix("!")
            yes = state.branch(f"If {label}" if not negated else f"Unless {label}")
            no = state.branch(f"Unless {label}" if not negated else f"If {label}")
            result = self.block([child(node, "consequence")], [yes], stack)
            for alt in node.children_by_field_name("alternative"):
                if alt.type == "elif_clause":
                    branch = self.visit(alt, no, stack)
                    result.extend(branch[:-1])
                    no = branch[-1]
                else:
                    return result + self.visit(alt, no, stack)
            return [*result, no]
        if kind in ("for_statement", "for_in_statement"):
            left, right, body = child(node, "left"), child(node, "right"), child(node, "body")
            if (
                left
                and left.type == "identifier"
                and right
                and right.type in ("list", "tuple", "array")
                and right.named_child_count <= MAX_STEPS
                and (self.python or text(child(node, "operator")) == "of")
                and not child(node, "alternative")
                and not any(
                    n.type in ("break_statement", "continue_statement") for n in nodes(body)
                )
            ):
                states = [state]
                for value in right.named_children:
                    if value.type == "comment":
                        continue
                    for current in states:
                        ref = self.resolve(value, current.bindings)
                        if ref:
                            current.bindings[text(left)] = ref
                        else:
                            current.bindings.pop(text(left), None)
                    states = self.block([body], states, stack)
                return states
        if kind in (
            "for_statement",
            "for_in_statement",
            "while_statement",
            "try_statement",
            "switch_statement",
            "match_statement",
            "with_statement",
            "do_statement",
        ):
            # Never connect the statements on either side of unknown control flow.
            self.limited = True
            state.stopped = True
            return [state]
        if kind in ("raise_statement", "throw_statement", "return_statement"):
            state.stopped = True
        expr = (
            node.named_child(0) if kind == "return_statement" and node.named_child_count else node
        )
        if kind in ASSIGNMENTS:
            left, expr = assignment(node)
            target = text(left)
            ref = self.resolve(expr, state.bindings)
            definition = self.definitions.get((self.path, target))
            if ref and not ref.key[1]:
                state.bindings[target] = ref
            elif (
                definition and definition.lines and definition.lines[0] == node.start_point.row + 1
            ):
                state.bindings[target] = Reference((self.path, target))
            elif ref:
                state.bindings[target] = ref
            else:
                state.bindings.pop(target, None)
        while expr and expr.type in ("await", "await_expression", "parenthesized_expression"):
            expr = expr.named_child(0)
        if not expr or expr.type not in CALLS:
            return [state]
        func = text(child(expr, "function"))
        args = child(expr, "arguments")
        if not args:
            return [state]
        if func in self.functions and func not in stack and len(stack) < 4:
            helper = self.functions[func]
            params = child(helper, "parameters")
            local = state.bindings.copy()
            if params:
                for param, arg in zip(params.named_children, args.named_children, strict=False):
                    key = text(child(param, "pattern") or param)
                    local.pop(key, None)
                    if ref := self.resolve(arg, state.bindings):
                        local[key] = Reference(ref.key, True)
            sub = State(local, state.steps, state.choices)
            paths = self.block([child(helper, "body")], [sub], (*stack, func))
            return [State(state.bindings.copy(), s.steps, s.choices, state.stopped) for s in paths]
        match = harness_detection.AGENT_CALL.search(func)
        direct = match is not None and match.end() == len(func)
        if direct or WRAPPER.fullmatch(func.split(".")[-1]):
            ref = self.resolve(args, state.bindings, loader=not direct)
            if ref and (not direct or stack):
                ref = Reference(ref.key, True)
            state.steps += ((ref, expr.start_point.row + 1),)
        elif harness_detection.AGENT_CALL.search(text(args)):
            # Nested or concurrent requests do not have a reliable linear order.
            self.limited = True
            state.stopped = True
        return [state]

    def run(self):
        root = self.tree.root_node
        functions = [n for n in nodes(root) if n.type in FUNCTIONS and child(n, "body")]
        self.functions = {
            text(child(n, "name")): n for n in functions if child(n, "name") and n.parent == root
        }
        initial = State({})
        paths = self.block(root.named_children, [initial])
        if len(functions) > 256:
            self.limited = True
        for fn in functions[:256]:
            env = initial.bindings.copy()
            params = child(fn, "parameters")
            if params:
                for param in params.named_children:
                    env.pop(text(child(param, "pattern") or child(param, "name") or param), None)
            paths.extend(self.block([child(fn, "body")], [State(env)]))
            if self.budget <= 0:
                break
        return paths


@dataclass
class View:
    paths: list[dict[str, Any]] = field(default_factory=list)
    evidence: dict[str, str] = field(default_factory=dict)
    related: dict[str, str] = field(default_factory=dict)
    limited: bool = False
    changed: bool = False

    def ordering(self):
        return [
            (route["conditions"], [step["asset"] for step in route["steps"]])
            for route in self.paths
            if any(step["asset"] for step in route["steps"])
        ]

    def context(self):
        # Never send a helper's source, conditions, paths or symbols as route evidence.
        return [
            {
                "conditional": bool(route["conditions"]),
                "calls": [
                    {"id": step["id"], "target": step["target"], "reference": step["confidence"]}
                    for step in route["steps"]
                ],
            }
            for route in self.paths
        ]


def discover(root, files, documents, path, bounds, harness, warnings):
    view = View(limited=bool(warnings))
    definitions = prompts.definitions(
        {
            p: s
            for p, s in files.items()
            if re.search("prompt|system_message|system_instructions", s, re.IGNORECASE)
        }
    )
    targets = {(path, "")}
    for key, definition in definitions.items():
        lines = definition.lines
        if key[0] == path and (
            not bounds or lines and lines[0] <= bounds[1] and lines[1] >= bounds[0]
        ):
            targets.add(key)
    ids = {}
    seen = set()
    for runner, source in sorted(files.items()):
        if harness and runner != path:
            continue
        if not (
            harness_detection.AGENT_CALL.search(source)
            or re.search(
                r"(?:run|apply|send|call|invoke|execute)_?(?:prompt|llm|model)\s*\(",
                source,
                re.IGNORECASE,
            )
        ):
            continue
        try:
            trace = Trace(root, runner, source, documents.keys(), definitions)
            states = trace.run()
        except RecursionError:
            view.limited = True
            continue
        for state in states:
            if not state.steps or not (
                harness or any(r and r.key in targets for r, _ in state.steps)
            ):
                continue
            identity = runner, state.steps, state.choices
            if identity in seen:
                continue
            if len(view.paths) >= 12:
                view.limited = True
                return view
            seen.add(identity)
            view.limited |= trace.limited
            relative = str(runner.relative_to(root))
            view.evidence[relative] = digest(source.encode())
            steps = []
            for ref, line in state.steps:
                step = {
                    "asset": None,
                    "name": "Unknown prompt",
                    "confidence": "unknown",
                    "line": line,
                    "id": None,
                    "target": False,
                }
                if ref:
                    file, symbol = ref.key
                    code = ids.setdefault(ref.key, f"P{len(ids) + 1}")
                    selected = not harness and ref.key in targets
                    name = re.sub(r"(?<=[a-z])(?=[A-Z])|[_-]+", " ", symbol or file.stem)
                    name = re.sub(r"(?i) prompt$", "", name).strip() or file.stem
                    step.update(
                        asset=digest([str(file), "System prompt improvement", symbol]),
                        name=name.capitalize(),
                        confidence="inferred" if ref.inferred else "confirmed",
                        id=code,
                        target=selected,
                    )
                    if file != path:
                        origin = str(file.relative_to(root))
                        if origin not in view.evidence:
                            content = files[file] if symbol else documents[file]
                            view.evidence[origin] = digest(content.encode())
                        if symbol:
                            definition = definitions[ref.key]
                            # Only a resolved literal may become optional model context.
                            value = definition.text if not definition.includes else None
                        else:
                            value = documents[file]
                        if value:
                            view.related[code] = value
                        else:
                            view.limited = True
                steps.append(step)
            view.paths.append(
                {"harness": relative, "conditions": list(state.choices), "steps": steps}
            )
    return view

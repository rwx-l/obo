"""Local, bounded structural analysis. No runner text or syntax nodes leave this module."""

import importlib
import re
from functools import cache
from pathlib import Path

from tree_sitter import Language, Parser

from . import harness_detection
from .routes import child, nodes, text

GRAMMARS = {
    "python": "py",
    "typescript": "ts mts cts",
    "tsx": "tsx",
    "javascript": "js jsx mjs cjs",
    "rust": "rs",
    "haskell": "hs",
    "cpp": "cpp cc cxx hpp",
    "go": "go",
    "java": "java",
    "ruby": "rb",
    "bash": "bash sh",
    "powershell": "ps1",
}
LANGUAGES = {"." + ext: name for name, exts in GRAMMARS.items() for ext in exts.split()}
VIEWS = ("Execution", "Data", "State", "Concurrency", "Constraints", "Failures")
DEFINITIONS = {
    "function_definition",
    "function_declaration",
    "function_item",
    "function_expression",
    "generator_function_declaration",
    "method_definition",
    "method_declaration",
    "method",
    "arrow_function",
    "function_statement",
    "singleton_method",
}
CALLS = {"call", "call_expression", "method_invocation", "command"}
LIMIT = 120


@cache
def grammar(name):
    if name in ("typescript", "tsx"):
        package = importlib.import_module("tree_sitter_typescript")
        capsule: object = getattr(package, "language_" + name)()
    else:
        capsule = importlib.import_module("tree_sitter_" + name).language()
    return Language(capsule)


def is_operation(n, lang):
    if lang == "haskell":
        return n.type in ("function", "bind") and child(n, "name") and child(n, "match")
    return n.type in DEFINITIONS


def name_of(n):
    if n.type == "arrow_function" and n.parent:
        return text(child(n.parent, "name"))
    if n.type == "function_statement":
        return next((text(c) for c in n.named_children if c.type == "function_name"), "")
    if name := child(n, "name"):
        return text(name)
    while decl := child(n, "declarator"):
        n = decl
    return text(n) if n.type in ("identifier", "field_identifier") else ""


def scope(root, lang, symbol, line):
    """Include wrappers and signatures outside the definition, but never guess an overload."""
    if not symbol and not line:
        return [root]
    matches = []
    for n in nodes(root):
        if not is_operation(n, lang):
            continue
        if symbol and name_of(n) == symbol:
            matches.append(n)
        elif line and n.start_point.row < line <= n.end_point.row + 1:
            matches = [n]  # innermost enclosing operation
    if line and not matches:
        return [root]
    if not matches or (
        len(matches) > 1
        and (lang != "haskell" or any(n.parent != matches[0].parent for n in matches))
    ):
        return []
    first = matches[0]
    if first.parent and first.parent.type in ("decorated_definition", "template_declaration"):
        first = matches[0] = first.parent
    extra = []
    while prev := first.prev_named_sibling:
        first = prev
        if prev.type in ("comment", "line_comment", "block_comment"):
            continue
        if prev.type in ("decorator", "attribute_item") or (
            lang == "haskell" and prev.type == "signature" and name_of(prev) == symbol
        ):
            extra.append(prev)
        else:
            break
    return [*reversed(extra), *matches]


# A row describes one structural observation. Declared constraints are never
# promoted to verified guarantees merely because a parser recognized them.
RULES = {}


def rule(kinds, view, title, explanation, evidence="Inferred"):
    for kind in kinds.split():
        RULES[kind] = view, title, explanation, evidence


rule(
    "if_statement if_expression conditional_expression ternary_expression if if_modifier unless conditional",
    "Execution",
    "If",
    "Take a branch according to a condition.",
)
rule("elif_clause elsif", "Execution", "Otherwise if", "Test another condition.")
rule("else_clause else", "Execution", "Otherwise", "Follow the alternative path.")
rule(
    "match_statement match_expression switch_statement switch_expression case case_expression expression_switch_statement type_switch_statement",
    "Execution",
    "Choose a branch",
    "Select a path by value, pattern or type.",
)
rule(
    "match_arm case_clause switch_case switch_default when expression_case type_case alternative",
    "Execution",
    "Case",
    "This path depends on a match.",
)
rule(
    "for_statement for_in_statement for_expression range_based_for_statement while_statement while_expression do_statement loop_expression for while until",
    "Execution",
    "Repeat",
    "Follow the loop condition or iterate over available items. Termination is unverified.",
)
rule(
    "break_statement break_expression break",
    "Execution",
    "Exit loop or selection",
    "Leave the enclosing control structure.",
)
rule(
    "continue_statement continue_expression next",
    "Execution",
    "Continue",
    "Skip to the next iteration.",
)
rule(
    "return_statement return_expression return",
    "Data",
    "Return",
    "Finish this path and pass the result back to the caller.",
)
rule(
    "list_comprehension set_comprehension dictionary_comprehension comprehension",
    "Data",
    "Build a collection",
    "Transform or filter items in an iteration.",
)
rule(
    "generator_expression generator_function_declaration yield yield_expression yield_statement",
    "Data",
    "Yield on demand",
    "Produce values incrementally. Further work may be deferred.",
)
rule(
    "list_splat_pattern dictionary_splat_pattern rest_pattern splat_parameter hash_splat_parameter variadic_parameter_declaration spread_parameter",
    "Data",
    "Variable inputs",
    "Collect a variable number of arguments.",
    "Declared",
)
rule(
    "spread_element list_splat dictionary_splat parameter_pack_expansion",
    "Data",
    "Expand inputs",
    "Supply individual values from a group.",
)
rule(
    "variadic_type_parameter_declaration variadic_declarator",
    "Data",
    "Parameter pack",
    "Accept a variable number of types or values during specialization.",
    "Declared",
)
rule(
    "fold_expression",
    "Data",
    "Combine a parameter pack",
    "Apply an operation across a variable number of inputs.",
)
rule(
    "type_parameters template_parameter_list type_parameter_list generic_parameters",
    "Constraints",
    "Generic operation",
    "One definition may apply to multiple types.",
    "Declared",
)
rule(
    "trait_bounds where_clause requires_clause concept_definition context type_constraint",
    "Constraints",
    "Type requirements",
    "Available operations depend on constraints on the supplied types.",
    "Declared",
)
rule(
    "typed_parameter typed_default_parameter type_annotation signature",
    "Constraints",
    "Type declaration",
    "A type is specified. Runtime validation is unverified.",
    "Declared",
)
rule(
    "union_type",
    "Constraints",
    "Alternative types",
    "The value can have one of several declared types.",
    "Declared",
)
rule(
    "type_assertion as_expression non_null_expression",
    "Constraints",
    "Type assumption",
    "A type assumption may bypass a check. Runtime safety is unverified.",
    "Declared",
)
rule(
    "dynamic_type virtual_specifier",
    "Execution",
    "Dynamic dispatch",
    "The concrete operation may depend on the runtime type.",
    "Declared",
)
rule(
    "decorator",
    "Execution",
    "Decorator",
    "A wrapper can replace the operation, alter inputs or intercept results. Its effects are unresolved.",
    "Unknown",
)
rule(
    "attribute_item annotation marker_annotation",
    "Constraints",
    "Attached metadata",
    "An extension may alter behavior or enforce a contract. Its effects are unresolved.",
    "Unknown",
)
rule(
    "lambda lambda_expression closure_expression func_literal",
    "State",
    "Closure",
    "A nested operation may retain access to surrounding values.",
)
rule(
    "global_statement nonlocal_statement",
    "State",
    "Shared binding",
    "This scope refers to a value owned by an outer scope.",
    "Declared",
)
rule(
    "with_statement with_expression try_with_resources_statement",
    "State",
    "Managed scope",
    "Enter a resource scope and run cleanup on exit.",
)
rule(
    "lifetime_parameter lifetime",
    "State",
    "Borrow lifetime",
    "Access is tied to a declared lifetime. Its actual extent is unverified.",
    "Declared",
)
rule(
    "unsafe_block",
    "Constraints",
    "Unchecked operations",
    "Some safety obligations are delegated to the author.",
    "Declared",
)
rule(
    "await await_expression co_await_expression",
    "Concurrency",
    "Await",
    "This path may suspend until a result is available. Cancellation is unverified.",
)
rule("async_block", "Concurrency", "Deferred task", "The task can suspend and resume.")
rule(
    "go_statement",
    "Concurrency",
    "Start concurrent work",
    "The caller can continue before this task finishes.",
)
rule(
    "select_statement",
    "Concurrency",
    "Select a ready channel",
    "Choose a ready communication path or a fallback.",
)
rule(
    "channel_type send_statement receive_statement",
    "Concurrency",
    "Channel communication",
    "Data may cross tasks. Progress may depend on another participant.",
)
rule(
    "synchronized_statement",
    "Concurrency",
    "Exclusive access",
    "Acquire a monitor before entering this section.",
)
rule(
    "defer_statement",
    "State",
    "Defer cleanup",
    "Schedule work for when the surrounding operation returns.",
)
rule(
    "assert_statement",
    "Constraints",
    "Assertion",
    "Failure can interrupt this path. Checks may be disabled.",
)
rule(
    "static_assert_declaration",
    "Constraints",
    "Build-time check",
    "A failed assertion prevents a successful build when instantiated.",
    "Declared",
)
rule("try_statement try_expression try", "Failures", "Attempt", "Run work with a failure path.")
rule(
    "catch_clause except_clause rescue catch",
    "Failures",
    "Handle failure",
    "Intercept matching failures. Other failures may propagate.",
)
rule(
    "finally_clause ensure",
    "Failures",
    "Cleanup",
    "Run when leaving the protected region, including on failure.",
)
rule(
    "raise_statement throw_statement throw_expression throw",
    "Failures",
    "Raise failure",
    "Transfer control to a handler or propagate to the caller.",
)
rule("retry", "Failures", "Retry", "Repeat the protected work.")
rule("pipeline", "Data", "Pipeline", "Pass output between stages.")
rule(
    "redirected_statement file_redirect redirection",
    "State",
    "Redirect a stream",
    "Input or output may use an external resource.",
)
rule(
    "command_substitution",
    "Execution",
    "Nested command",
    "Use the output of another command as a value.",
)
rule(
    "macro_invocation preproc_call splice",
    "Execution",
    "Expansion",
    "Generated behavior is unavailable without expansion.",
    "Unknown",
)


rule(
    "optional_chain",
    "Execution",
    "Skip absent values",
    "If a value is missing, skip the following access.",
)
rule(
    "object_pattern array_pattern tuple_pattern struct_pattern slice_pattern list_pattern",
    "Data",
    "Unpack values",
    "Extract parts of a structured input by position or name.",
)
rule(
    "default_parameter typed_default_parameter optional_parameter",
    "Data",
    "Optional input",
    "An input may be omitted. A default may apply.",
    "Declared",
)
rule(
    "intersection_type",
    "Constraints",
    "Combined requirements",
    "The value must satisfy several type requirements together.",
    "Declared",
)
rule(
    "type_predicate instanceof_expression",
    "Constraints",
    "Narrow a type",
    "A condition refines which values are expected on this branch.",
    "Declared",
)
rule(
    "delete_statement",
    "State",
    "Remove a binding",
    "Remove a value or detach it from its container.",
)
rule(
    "yield_from_expression",
    "Execution",
    "Delegate iteration",
    "Forward values from a nested producer.",
)
rule(
    "goto_statement labeled_statement",
    "Execution",
    "Jump target or transfer",
    "Control may move to a labeled location.",
)
rule(
    "new_expression",
    "State",
    "Create an instance",
    "Initialization can allocate resources or run additional work.",
)
rule(
    "pointer_type pointer_declarator raw_pointer_type",
    "State",
    "Indirect access",
    "Access may depend on an address and its lifetime. Validity is unverified.",
    "Declared",
)
rule(
    "destructor_name",
    "State",
    "Resource cleanup",
    "An operation is declared for when an object is destroyed.",
    "Declared",
)
rule(
    "preproc_if preproc_ifdef preproc_else",
    "Execution",
    "Conditional build",
    "The selected path depends on build options.",
    "Unknown",
)
rule(
    "unsafe_expression inline_assembly_expression",
    "Constraints",
    "Unchecked operation",
    "The effects of this operation cannot be established here.",
    "Unknown",
)


def call_name(n):
    callee = (
        child(n, "function") or child(n, "method") or child(n, "name") or child(n, "command_name")
    )
    receiver = child(n, "receiver") or child(n, "object")
    return (text(receiver) + "." if receiver else "") + text(callee)


def call_rule(n, operation):
    name = call_name(n)
    last = re.split(r"[.:]", name)[-1]
    if operation and name in (operation, "self." + operation, "this." + operation):
        return (
            "Execution",
            "Possible recursion",
            "This path may re-enter the operation. Termination and maximum depth are unknown.",
            "Inferred",
        )
    if harness_detection.AGENT_CALL.fullmatch(name) or name in ("codex", "claude", "opencode"):
        return (
            "Execution",
            "Request an agent response",
            "Control may pass to an agent or model service.",
            "Inferred",
        )
    if last in ("require", "assert", "ensure", "validate", "check", "isinstance", "checkNotNull"):
        return (
            "Constraints",
            "Check a condition",
            "This may enforce a precondition or validate a result.",
            "Inferred",
        )
    if name in ("len", "size", "count"):
        return "Data", "Count items", "Measure the size of an input.", "Inferred"
    if name in (
        "list",
        "dict",
        "tuple",
        "set",
        "sorted",
        "enumerate",
        "zip",
        "range",
        "map",
        "filter",
    ):
        return "Data", "Prepare a sequence", "Group, transform or select items.", "Inferred"
    if name in ("str", "int", "float", "bool", "Number", "String"):
        return (
            "Data",
            "Convert a value",
            "Convert input to another representation. Conversion may fail.",
            "Inferred",
        )
    if last in ("cancel", "abortController"):
        return (
            "Concurrency",
            "Request cancellation",
            "Work may continue until the task acknowledges cancellation.",
            "Inferred",
        )
    if last in ("wait_for", "timeout", "setTimeout"):
        return (
            "Concurrency",
            "Time limit",
            "A time limit or delayed action may affect completion.",
            "Inferred",
        )
    if last in ("create_task", "spawn", "gather", "race") or name in (
        "Promise.all",
        "Promise.allSettled",
        "asyncio.wait",
        "tokio::join",
    ):
        return (
            "Concurrency",
            "Coordinate tasks",
            "Work may overlap, wait for other tasks or be cancelled.",
            "Inferred",
        )
    if last in ("lock", "acquire", "release", "unlock"):
        return (
            "Concurrency",
            "Coordinate access",
            "Other tasks may have to wait for this resource.",
            "Inferred",
        )
    if last in ("append", "extend", "insert", "remove", "update", "push", "pop", "clear", "add"):
        return (
            "State",
            "Update a collection",
            "The contents of a collection may change.",
            "Inferred",
        )
    if last in ("save", "write", "execute", "write_text", "commit", "store"):
        return (
            "State",
            "Possible external change",
            "This operation may persist data or affect another system.",
            "Inferred",
        )
    if last in ("read", "load", "read_text", "get", "items", "keys", "values", "fetch"):
        return "Data", "Retrieve data", "Look up values or load input.", "Inferred"
    if last in ("unwrap", "expect", "panic", "abort"):
        return (
            "Failures",
            "Possible interruption",
            "An unexpected value may stop this operation.",
            "Inferred",
        )
    if "." in name or child(n, "receiver") or child(n, "object"):
        return (
            "Execution",
            "Resolve an operation",
            "The receiver may select the behavior at runtime. Its effects are unknown.",
            "Unknown",
        )
    return (
        "Execution",
        "Delegate work",
        "The called operation and its effects are unresolved.",
        "Unknown",
    )


COMPARISONS = {
    "==": "equals",
    "===": "strictly equals",
    "!=": "differs from",
    "!==": "strictly differs from",
    ">": "exceeds",
    "<": "is below",
    ">=": "is at least",
    "<=": "is at most",
    "is": "is",
    "is not": "is not",
}


def condition(n):
    """Explain simple guard shapes without exposing identifiers or arbitrary literals."""
    test = child(n, "condition")
    if test and test.type == "parenthesized_expression":
        test = test.named_child(0)
    if not test:
        return None
    if test.type == "true" and n.type == "while_statement":
        return "Repeat until interrupted"
    if test.type not in ("comparison_operator", "binary_expression") or test.child_count != 3:
        return None
    left, op, right = test.children
    if op.type not in COMPARISONS:
        return None
    if right.type in ("none", "null", "nil", "undefined"):
        value = "a missing value"
    elif right.type in (
        "integer",
        "integer_literal",
        "number",
        "number_literal",
        "decimal_integer_literal",
    ) and re.fullmatch("[0-9]{1,5}", text(right)):
        value = text(right)
    else:
        return None
    subject = (
        "the count"
        if left.type in CALLS and call_name(left) in ("len", "size", "count")
        else "a value"
    )
    return f"{RULES[n.type][1]} {subject} {COMPARISONS[op.type]} {value}"


def observation(n, lang, operation):
    kind = n.type
    if kind in ("if_statement", "if_expression", "elif_clause", "while_statement") and (
        label := condition(n)
    ):
        return "Execution", label, RULES[kind][2], "Inferred"
    if kind == "except_clause" and text(child(n, "value")).endswith("InputTooLarge"):
        return (
            "Failures",
            "Handle oversized input",
            "This branch handles requests that exceed a size limit.",
            "Inferred",
        )
    if (
        kind == "function_definition"
        and lang == "cpp"
        and any(c.type == "virtual" for c in n.children)
    ):
        return (
            "Execution",
            "Dynamic dispatch",
            "A more specific operation may be selected by the runtime type.",
            "Declared",
        )
    if lang == "haskell" and kind == "pragma":
        return (
            "Constraints",
            "Language extension",
            "An option may change evaluation or checking rules.",
            "Unknown",
        )
    if kind in CALLS or (lang == "haskell" and kind == "apply" and child(n, "function")):
        return call_rule(n, operation)
    if lang == "rust" and (
        kind in ("reference_type", "reference_expression")
        or (kind == "self_parameter" and text(n).startswith("&"))
    ):
        exclusive = any(c.type == "mutable_specifier" for c in n.named_children)
        if exclusive:
            return (
                "State",
                "Exclusive borrow",
                "Mutable access excludes competing access during this borrow.",
                "Declared",
            )
        return (
            "State",
            "Shared borrow",
            "The reference allows shared access. Interior changes may still be possible.",
            "Declared",
        )
    if lang == "rust":
        if kind == "parameter" and child(n, "type") and child(n, "type").type != "reference_type":
            return (
                "State",
                "Receive by value",
                "Ownership may transfer or the value may be copied. The exact choice is unresolved.",
                "Inferred",
            )
        if kind == "closure_expression" and any(c.type == "move" for c in n.children):
            return (
                "State",
                "Capture by value",
                "Captured values are moved or copied into the closure.",
                "Declared",
            )
        if kind == "try_expression":
            return (
                "Failures",
                "Propagate failure",
                "A failed result can leave this operation early.",
                "Inferred",
            )
        if kind == "macro_invocation" and text(child(n, "macro")) in (
            "assert",
            "assert_eq",
            "assert_ne",
        ):
            return (
                "Constraints",
                "Check an assertion",
                "A failed assertion can interrupt execution.",
                "Inferred",
            )
        if kind == "attribute_item" and re.search(
            r"\b(requires|ensures|invariant|contract)\b", text(n)
        ):
            return (
                "Constraints",
                "Contract",
                "A precondition, postcondition or invariant is declared. Enforcement is unknown.",
                "Declared",
            )
    if lang == "haskell":
        if kind == "match":
            return (
                "Execution",
                "Guarded case" if child(n, "guards") else "Pattern case",
                "Select a result by matching inputs and any guards.",
                "Declared",
            )
        if kind == "do":
            return (
                "Execution",
                "Sequence actions",
                "The chosen computation determines how actions are combined.",
                "Declared",
            )
        if kind in ("strict", "strict_field", "strict_pattern"):
            return (
                "Data",
                "Force evaluation",
                "Demand a value earlier than the default lazy evaluation.",
                "Declared",
            )
    if kind == "predefined_type" and text(n) == "any":
        return (
            "Constraints",
            "Unchecked type",
            "This type permits values to bypass static checking.",
            "Declared",
        )
    if kind in (
        "assignment",
        "assignment_expression",
        "augmented_assignment",
        "assignment_statement",
    ):
        target = child(n, "left")
        if target and target.type in (
            "attribute",
            "subscript",
            "field_expression",
            "member_expression",
            "subscript_expression",
            "index_expression",
        ):
            return (
                "State",
                "Modify a value",
                "Other users of this object may observe a change.",
                "Inferred",
            )
    if lang == "python" and kind in ("default_parameter", "typed_default_parameter"):
        value = child(n, "value")
        if value and value.type in ("list", "dictionary", "set"):
            return (
                "State",
                "Shared default",
                "The default collection is created once. Changes can persist across calls.",
                "Inferred",
            )
    if kind in ("binary_expression", "boolean_operator") and any(
        c.type in ("&&", "||", "and", "or", "??") for c in n.children
    ):
        return (
            "Execution",
            "Conditional evaluation",
            "The first value can determine whether the next expression runs.",
            "Inferred",
        )
    if kind == "pipeline" and not any(c.type == "|" for c in n.children):
        return None
    if kind in RULES:
        return RULES[kind]
    if kind.endswith("_statement") and kind not in {
        "expression_statement",
        "pass_statement",
        "empty_statement",
        "import_statement",
        "import_from_statement",
        "type_alias_statement",
        "compound_statement",
        "declaration_statement",
    }:
        return (
            "Execution",
            "Unresolved action",
            "The effects of this action could not be determined.",
            "Unknown",
        )
    return None


def analyse(path, source, *, symbol=None, line=None, trail=()):
    lang = LANGUAGES.get(Path(path).suffix.lower())
    if lang is None:
        return {"rows": [], "gap": "Detailed analysis is unavailable for this format."}
    if len(source) > harness_detection.MAX_CHARS:
        return {"rows": [], "gap": "This operation exceeds the local analysis limit."}
    root = Parser(grammar(lang)).parse(source.encode()).root_node
    if root.has_error:
        return {"rows": [], "gap": "The structure could not be read reliably."}
    selected = scope(root, lang, symbol, line)
    if not selected:
        return {"rows": [], "gap": "The selected operation could not be identified uniquely."}
    local = {}
    for n in nodes(root):
        if is_operation(n, lang) and (name := name_of(n)):
            local[name] = n if name not in local else None
    for position in (*trail, None):
        result, links = outline(selected, lang, local, symbol)
        if position is None:
            return result
        if position not in links:
            return {"rows": [], "gap": "This nested operation is unavailable."}
        symbol = links[position]
        selected = scope(root, lang, symbol, None)


def outline(selected, lang, local, symbol):
    links = {}
    rows = []

    def add(depth, view, title, detail, evidence="Inferred"):
        rows.append(
            {"depth": depth, "view": view, "title": title, "detail": detail, "evidence": evidence}
        )

    if lang in ("python", "javascript", "ruby", "powershell", "bash"):
        add(
            0,
            "Constraints",
            "Dynamic values",
            "Types can vary at runtime. Input checks must be assessed separately.",
        )
    elif lang == "haskell":
        add(
            0,
            "Data",
            "Lazy evaluation",
            "Values are normally evaluated on demand. Strictness overrides may change this.",
        )
    elif lang in ("typescript", "tsx"):
        add(
            0,
            "Constraints",
            "Static type declarations",
            "Strictness depends on project settings. Runtime checks are unverified.",
        )
    stack = [(n, 0, "") for n in reversed(selected)]
    visited = 0
    while stack and len(rows) < LIMIT and visited < 12000:
        n, depth, operation = stack.pop()
        visited += 1
        kind = n.type
        if is_operation(n, lang):
            operation = name_of(n)
            if not symbol or operation != symbol:
                add(
                    depth,
                    "Execution",
                    "Nested operation" if depth else "Operation",
                    "Work defined here may run separately.",
                    "Declared",
                )
                depth += 1
            if (params := child(n, "parameters")) and lang == "python":
                fixed = [
                    c
                    for c in params.named_children
                    if c.type
                    in (
                        "identifier",
                        "typed_parameter",
                        "typed_default_parameter",
                        "default_parameter",
                    )
                    and text(c) not in ("self", "cls")
                ]
                optional = sum(c.type.endswith("default_parameter") for c in fixed)
                if fixed:
                    add(
                        depth,
                        "Data",
                        f"Receive {len(fixed)} fixed input" + ("s" if len(fixed) != 1 else ""),
                        f"{len(fixed) - optional} required, {optional} with defaults. Additional variable inputs are shown separately.",
                        "Declared",
                    )
            if any(c.type == "async" for c in n.children) or any(
                c.type == "function_modifiers" and "async" in text(c).split()
                for c in n.named_children
            ):
                add(
                    depth,
                    "Concurrency",
                    "Asynchronous operation",
                    "Work may suspend. Parallel execution is unverified.",
                    "Declared",
                )
            if any(
                c.type == "modifiers" and "synchronized" in text(c).split()
                for c in n.named_children
            ):
                add(
                    depth,
                    "Concurrency",
                    "Exclusive access",
                    "Entry requires the associated monitor.",
                    "Declared",
                )
        entry = observation(n, lang, operation)
        if entry:
            if kind in CALLS or (kind == "apply" and lang == "haskell"):
                name = call_name(n)
                if symbol and name != operation and local.get(name):
                    links[len(rows)] = name
                    add(
                        depth,
                        "Execution",
                        "Nested operation",
                        "A matching local operation exists. The runtime target is unverified.",
                    )
                    rows[-1]["expand"] = True
                else:
                    add(depth, *entry)
            else:
                add(depth, *entry)
            depth += 1
        for c in reversed(n.named_children):
            if kind in ("decorator", "attribute_item", "macro_invocation"):
                break
            stack.append(
                (
                    c,
                    depth - 1
                    if entry
                    and c.type
                    in (
                        "else_clause",
                        "elif_clause",
                        "except_clause",
                        "catch_clause",
                        "finally_clause",
                    )
                    else depth,
                    operation,
                )
            )
    gap = (
        "Only part of this operation fits in the analysis limit."
        if stack or len(rows) > LIMIT
        else ""
    )
    rows = rows[:LIMIT]
    if not rows or all(
        r["title"] in ("Dynamic values", "Static type declarations", "Lazy evaluation", "Operation")
        for r in rows
    ):
        gap = "No supported operations could be identified."
    return {"rows": rows, "gap": gap}, links

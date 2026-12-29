"""Static evidence of agent controls. Never import, execute or follow project code."""

import ast
import re
from dataclasses import dataclass

MAX_CHARS = 512_000
EXECUTION = "Agent execution"
CONTEXT = "Context and prompts"
TOOLS = "Tool permissions"
GUARDS = "Guardrails"
EVALUATION = "Agent evaluation"

COMMAND = re.compile(
    r"^(?:exec\s+|npx\s+)?(?:[\w./-]*/)?(?:"
    r"codex\b(?:\s+[^;&|\n]{0,180}?)?\s+(?:exec|review)\b"
    r"|claude\s+(?:-p\b|--print\b)|opencode\s+run\b|gemini\s+(?:-p\b|--prompt\b)"
    r"|(?:promptfoo|deepeval)\s+(?:eval|test)\b)"
)
AGENT_CALL = re.compile(
    r"\b(?:(?:\w+_)?agent(?:_executor|_runner)?\.(?:run|invoke|ainvoke|stream|execute|chat|step|run_sync)"
    r"|(?:run|invoke|execute|dispatch)_?agent|codex\.review|llm\.(?:invoke|ainvoke|generate|chat)"
    r"|chat\.completions\.create|responses\.create|(?:client|anthropic)\.messages\.create|generateText|streamText)\b",
    re.IGNORECASE,
)
TOOL_KEY = re.compile(
    r"^(?:allowed_?tools|denied_?tools|disallowed_?tools|tool_?(?:choice|permissions|allowlist|denylist)|mcp_?servers|sandbox_mode|approval_policy)$",
    re.IGNORECASE,
)
GUARD_CALL = re.compile(
    r"\b(?:validate_(?:model|agent|llm)_(?:output|response)|(?:check|enforce)_guardrails?|(?:input|output)_guardrail|validate_tool_call)\b"
)
EVAL_CALL = re.compile(
    r"\b(?:evaluate|score|assert)_?(?:agent|llm|model|prompt)(?:_?(?:output|response|behavior))?\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Finding:
    role: str
    reason: str
    line: int
    end: int


def command_evidence(command, line, end):
    match = COMMAND.match(command.strip())
    if not match:
        return
    if "promptfoo" in match[0] or "deepeval" in match[0]:
        yield Finding(EVALUATION, "Runs an evaluation suite for model responses.", line, end)
        return
    yield Finding(EXECUTION, "Launches an agent CLI to run a task.", line, end)
    if re.search(
        r"--(?:sandbox|allowedTools|disallowedTools|permission-mode|ask-for-approval)\b", command
    ):
        yield Finding(TOOLS, "Sets the agent’s sandbox, tool access or approval policy.", line, end)


def call_evidence(name, line, end):
    if (match := AGENT_CALL.search(name)) and match.end() == len(name):
        yield Finding(
            EXECUTION, f"Calls {name} to run an agent or request a model response.", line, end
        )
    if GUARD_CALL.search(name):
        yield Finding(GUARDS, f"Calls {name} to enforce a check on agent behavior.", line, end)
    if EVAL_CALL.search(name):
        yield Finding(EVALUATION, f"Calls {name} to evaluate agent behavior or output.", line, end)


def dotted(node):
    names = []
    while isinstance(node, ast.Attribute):
        names.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        names.append(node.id)
    return ".".join(reversed(names))


def literals(node):
    if isinstance(node, (ast.List, ast.Tuple)):
        return " ".join(
            x.value if isinstance(x, ast.Constant) and isinstance(x.value, str) else "?"
            for x in node.elts
        )
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return ""


def python_evidence(text):
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return
    # Track argument lists within their own function, including the common
    # pattern of preparing CLI options before calling subprocess.Popen.
    blocks = [
        tree,
        *(n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))),
    ]
    agent_cli = {
        target.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and isinstance(node.value, ast.Call)
        and dotted(node.value.func) == "shutil.which"
        and node.value.args
        and literals(node.value.args[0]) in ("codex", "claude", "opencode", "gemini")
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    for block in blocks:
        pending = list(reversed(block.body))
        bindings = {}
        agent_run = None
        scoring = None
        outputs = set()
        expected_dicts = set()
        while pending:
            node = pending.pop()
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            pending.extend(reversed(list(ast.iter_child_nodes(node))))
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        bindings[target.id] = node.value
                        outputs.discard(target.id)
                        value = (
                            node.value.value if isinstance(node.value, ast.Await) else node.value
                        )
                        if isinstance(value, ast.Call) and AGENT_CALL.search(dotted(value.func)):
                            outputs.add(target.id)
                    if TOOL_KEY.fullmatch(dotted(target).split(".")[-1]):
                        yield Finding(
                            TOOLS,
                            "Configures which tools or permissions the agent can use.",
                            node.lineno,
                            node.end_lineno,
                        )
            elif isinstance(node, ast.Dict) and node not in expected_dicts:
                fields = {
                    k.value: v
                    for k, v in zip(node.keys, node.values, strict=True)
                    if isinstance(k, ast.Constant) and isinstance(k.value, str)
                }
                if "content" in fields and literals(fields.get("role")) in ("system", "developer"):
                    yield Finding(
                        CONTEXT,
                        "Builds a system or developer message for the model.",
                        node.lineno,
                        node.end_lineno,
                    )
                if any(TOOL_KEY.fullmatch(k) for k in fields):
                    yield Finding(
                        TOOLS,
                        "Configures available tools or permissions for the agent.",
                        node.lineno,
                        node.end_lineno,
                    )
            elif isinstance(node, ast.If):
                names = {n.id for n in ast.walk(node.test) if isinstance(n, ast.Name)}
                if names & {"tool", "tool_name", "tool_call"} and any(
                    TOOL_KEY.fullmatch(n) for n in names
                ):
                    yield Finding(
                        GUARDS,
                        "Checks a requested tool against a permission policy.",
                        node.lineno,
                        node.test.end_lineno,
                    )
            elif isinstance(node, ast.Assert):
                # Expected messages in assertions don't configure a request.
                # Still visit calls and check agent outputs in the assertion.
                if isinstance(node.test, ast.Compare):
                    for value in (node.test.left, *node.test.comparators):
                        if isinstance(value, (ast.List, ast.Tuple)):
                            expected_dicts.update(value.elts)
                        elif isinstance(value, ast.Dict):
                            expected_dicts.add(value)
                names = {n.id for n in ast.walk(node.test) if isinstance(n, ast.Name)}
                if names & outputs or names & {
                    "agent_output",
                    "model_output",
                    "agent_response",
                    "llm_response",
                    "tool_calls",
                }:
                    yield Finding(
                        EVALUATION,
                        "Checks the agent’s output or requested tool calls.",
                        node.lineno,
                        node.end_lineno,
                    )
            elif isinstance(node, ast.Call):
                name = dotted(node.func)
                line, end = node.lineno, node.end_lineno
                if name in (
                    "subprocess.run",
                    "subprocess.Popen",
                    "subprocess.call",
                    "subprocess.check_output",
                    "subprocess.check_call",
                    "os.system",
                    "asyncio.create_subprocess_shell",
                    "asyncio.create_subprocess_exec",
                ):
                    arg = (
                        node.args[0]
                        if node.args
                        else next((kw.value for kw in node.keywords if kw.arg == "args"), None)
                    )
                    if isinstance(arg, ast.Name):
                        arg = bindings.get(arg.id)
                    if arg is not None:
                        command = literals(arg)
                        if name == "asyncio.create_subprocess_exec":
                            command = " ".join(map(literals, node.args))
                        yield from command_evidence(command, arg.lineno, arg.end_lineno)
                    continue
                yield from call_evidence(name, line, end)
                keywords = {kw.arg for kw in node.keywords if kw.arg}
                inputs = {dotted(n).lower() for n in node.args}
                if name in ("Runner.run", "Runner.run_sync") and (
                    "agent" in keywords or any(k.endswith("agent") for k in inputs)
                ):
                    yield Finding(EXECUTION, f"Runs the selected agent through {name}.", line, end)
                if (
                    name == "model.request" and any("prompt" in key for key in inputs | keywords)
                ) or (
                    name
                    in (
                        "Agent",
                        "create_agent",
                        "create_react_agent",
                    )
                    and ({"instructions", "system_prompt", "tools"} & (keywords | inputs))
                ):
                    yield Finding(
                        CONTEXT, f"Supplies instructions or context to {name}.", line, end
                    )
                if any(TOOL_KEY.fullmatch(k) for k in keywords) or (
                    "tools" in keywords
                    and (
                        AGENT_CALL.search(name)
                        or name in ("Agent", "create_agent", "create_react_agent")
                    )
                ):
                    yield Finding(
                        TOOLS, "Sets the tools or permissions available to the agent.", line, end
                    )
                if (
                    name in ("model.recommendation", "discovery.validate_assessment")
                    and "response" in inputs
                ):
                    yield Finding(
                        GUARDS,
                        "Checks a model response before accepting a recommendation.",
                        line,
                        end,
                    )
                if (
                    name == "require"
                    and node.args
                    and any(
                        isinstance(n, ast.Call) and dotted(n.func) == "valid_citations"
                        for n in ast.walk(node.args[0])
                    )
                ):
                    yield Finding(
                        GUARDS,
                        "Requires model citations to match the approved evidence.",
                        line,
                        end,
                    )
                if (
                    name.endswith(".spawn_async")
                    and agent_cli
                    and any(
                        isinstance(n, ast.Name) and n.id in agent_cli
                        for arg in node.args
                        if isinstance(arg, ast.List)
                        for n in arg.elts
                    )
                ):
                    yield Finding(
                        EXECUTION, "Starts an interactive agent session in a terminal.", line, end
                    )
                if AGENT_CALL.search(name) or name in ("discovery.request", "model.request"):
                    agent_run = line
                if name in ("score", "evaluate", "grade", "assert_equal"):
                    scoring = Finding(
                        EVALUATION, "Scores the results of agent or model requests.", line, end
                    )
        if agent_run is not None and scoring and agent_run <= scoring.line:
            yield Finding(
                scoring.role,
                scoring.reason,
                agent_run if scoring.line - agent_run <= 40 else scoring.line,
                scoring.end,
            )


# Keep line positions, while ignoring code examples in comments and strings.
SCRIPT_LITERAL = re.compile(
    r"""//[^\n]*|/\*[\s\S]*?(?:\*/|\Z)|`(?:\\[\s\S]|[^`\\])*`|"""
    r"""'(?:\\.|[^'\\\n])*'|"(?:\\.|[^"\\\n])*" """,
    re.VERBOSE,
)


def script_evidence(path, text):
    """Only shell commands and action steps count inside workflow files."""
    suffix = path.suffix.lower()
    yaml = suffix in (".yml", ".yaml")
    script = suffix in (".sh", ".bash", ".ps1") or path.name.lower() in (
        "makefile",
        "justfile",
        "dockerfile",
    )
    config = yaml or suffix in (".toml", ".json", ".jsonc", ".ini")
    run_indent = None
    if not config and not script:
        text = SCRIPT_LITERAL.sub(lambda m: " " + "\n" * m[0].count("\n"), text)
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith(("#", "//", ";")):
            continue
        if not config and not script:
            for match in re.finditer(r"\b([\w.]+)\s*\(", line):
                yield from call_evidence(match[1], number, number)
            if re.search(
                r"\b(?:systemPrompt|system_prompt|systemInstruction)\s*:(?!\s*string\b)", line
            ):
                yield Finding(
                    CONTEXT, "Supplies a system instruction to a model request.", number, number
                )
        if yaml:
            indent = len(raw) - len(raw.lstrip())
            if run_indent is not None and indent <= run_indent:
                run_indent = None
            if match := re.match(r"^(?:-\s+)?(?:run|command):\s*(.*)", line):
                line = match[1].strip("\"'")
                if line in ("|", ">", "|-", ">-"):
                    run_indent = indent
                    continue
            elif re.match(
                r"^(?:-\s+)?uses:\s*['\"]?(?:openai/codex-action|anthropics/claude-code-action)@",
                line,
            ):
                yield Finding(EXECUTION, "Runs a coding agent in a CI action.", number, number)
            elif run_indent is None and "workflows" in path.parts:
                continue
        if (
            script
            or yaml
            and (run_indent is not None or re.match(r"^(?:-\s+)?(?:run|command):", raw.strip()))
        ):
            yield from command_evidence(line.lstrip("@"), number, number)
        for match in re.finditer(r"""(?:^|[{,]\s*)["']?(\w+)["']?\s*[:=]""", line):
            if TOOL_KEY.fullmatch(match[1]):
                yield Finding(
                    TOOLS, f"Sets {match[1]} for agent tool access or execution.", number, number
                )
        if config and re.search(
            r"""(?:^|[{,]\s*)["']?(?:system_prompt|systemPrompt|system_instruction)["']?\s*[:=]""",
            line,
        ):
            yield Finding(
                CONTEXT, "Sets the system instructions supplied to a model.", number, number
            )
        if config and re.search(
            r"""(?:^|[{,]\s*)["']?(?:PreToolUse|PostToolUse|UserPromptSubmit|PermissionRequest)["']?\s*:""",
            line,
        ):
            yield Finding(GUARDS, "Configures a hook for an agent or tool event.", number, number)


def detect(path, text):
    if len(text) > MAX_CHARS or not re.search(
        r"UserPromptSubmit|PermissionRequest|agent|codex|claude|gemini|opencode|model|llm|prompt|completion|guardrail|tools?|system|developer|sandbox|approval_policy|mcp|deepeval|generateText|streamText|responses|messages|valid_citations",
        text,
        re.IGNORECASE,
    ):
        return []
    findings = (
        python_evidence(text) if path.suffix.lower() == ".py" else script_evidence(path, text)
    )
    roles = {}
    for item in findings:
        roles.setdefault(item.role, item)
    return list(roles.values())

"""Extract source references only. Transcript paths are labels, never filesystem inputs."""

import json
import re
import shlex
from pathlib import Path

from .common import digest

FILES = {"SKILL.md", "AGENTS.md", "AGENTS.override.md"}
ROOT = re.compile(r"^- `(r[0-9]+)` = `(/[^`\n]+)`$", re.MULTILINE)
COMPACT = re.compile(r"^- ([\w.:-]+) \[(r[0-9]+)\](?::|$)", re.MULTILINE)
LISTING = re.compile(r"^- [^\n]+?\(file: ([^\n]+?/SKILL\.md)\)\s*$", re.MULTILINE)
BLOCK = re.compile(
    r"<skill>\s*<name>[^<]+</name>\s*<path>([^<\n]+)</path>\s*(.*?)\s*</skill>", re.DOTALL
)


def label(value):
    if isinstance(value, str) and re.fullmatch(r"[\w./+:-]{1,160}", value):
        return value
    return ""


def reference(value):
    if isinstance(value, str) and 0 < len(value) <= 4096 and value.isprintable():
        path = Path(value)
        if path.is_absolute() and path.name in FILES and ".." not in path.parts:
            return str(path)
    return ""


def cat_path(command, cwd):
    """A conservative subset. Don't infer reads from a command mentioning a filename."""
    if not isinstance(command, list) or not all(isinstance(s, str) for s in command):
        return ""
    if len(command) == 3 and Path(command[0]).name in {"bash", "sh", "zsh"}:
        if command[1] not in ("-lc", "-c") or "\n" in command[2]:
            return ""
        command = shlex.split(command[2])
    if len(command) < 2 or command[0] not in ("cat", "/bin/cat", "/usr/bin/cat"):
        return ""
    if command[1:-1] not in ([], ["--"]):
        return ""
    path = Path(command[-1])
    if not path.is_absolute() and isinstance(cwd, str):
        path = Path(cwd) / path
    return reference(str(path))


def listings(text):
    # Compact Codex catalogs can put the absolute directory in a separate table.
    roots = dict(ROOT.findall(text))
    for match in LISTING.finditer(text):
        value = match[1]
        root, _, suffix = value.partition("/")
        if root in roots:
            value = roots[root] + "/" + suffix
        if path := reference(value):
            yield {"path": path, "event": "Listed"}
    for match in COMPACT.finditer(text):
        if root := roots.get(match[2]):
            name = match[1].split(":")[-1]
            if name and name not in (".", "..") and (path := reference(f"{root}/{name}/SKILL.md")):
                yield {"path": path, "event": "Listed"}


def extract(kind, payload):
    if kind in ("session_meta", "turn_context"):
        # The history reader has already validated this location against registered roots.
        git = payload.get("git")
        commit = label(git.get("commit_hash")) if isinstance(git, dict) else ""
        yield {
            "cwd": payload["cwd"],
            "commit": commit if re.fullmatch("[0-9a-f]{40,64}", commit) else "",
            "model": label(payload.get("model")),
            "cli": label(payload.get("cli_version")),
        }
        return
    action = payload.get("type")
    if kind == "event_msg" and action == "exec_command_end" and payload.get("exit_code") == 0:
        path = cat_path(payload.get("command"), payload.get("cwd"))
        if path:
            yield {"path": path, "event": "File read"}
    if kind != "response_item":
        return
    call = label(payload.get("call_id"))
    if action == "function_call" and call:
        name = payload.get("name")
        if name == "exec_command":
            args = json.loads(payload["arguments"])
            path = cat_path(["sh", "-c", args.get("cmd")], args.get("workdir"))
            if path:
                yield {"path": path, "call": call}
        elif name in ("skills.read", "skills__read") or (
            name == "read" and payload.get("namespace") == "skills"
        ):
            yield {"skill_call": call}
    if action == "function_call_output" and call:
        output = payload.get("output")
        if isinstance(output, str) and re.search(
            r"(?m)^Process exited with code 0\s*$", output[:300]
        ):
            yield {"success": call}
        # Recognise a returned skills.read page only with a matching tool call.
        if isinstance(output, str) and output.startswith("{") and '"skill_root"' in output:
            page = json.loads(output)
            resource = page.get("resource")
            root = page.get("skill_root")
            if (
                isinstance(root, str)
                and isinstance(page.get("contents"), str)
                and isinstance(resource, str)
                and Path(resource).name == "SKILL.md"
                and (path := reference(root + "/SKILL.md"))
            ):
                yield {"skill_result": call, "path": path}
    if action != "message" or payload.get("role") not in ("user", "developer"):
        return
    for part in payload.get("content", []):
        text = part.get("text")
        if part.get("type") != "input_text" or not isinstance(text, str):
            continue
        text = text.strip()
        block = BLOCK.fullmatch(text)
        if block and (path := reference(block[1])):
            yield {"path": path, "event": "Skill block", "hash": digest(block[2].encode())}
        elif text.startswith(("# AGENTS.md instructions", "<skills_instructions>", "## Skills")):
            if text.startswith("# AGENTS.md instructions") and "<INSTRUCTIONS>" in text:
                # Can combine several AGENTS.md files. Never attribute it to a single file.
                yield {"guidance": digest(text.encode())}
            yield from listings(text)


def record(db, state, kind, payload):
    if state["reason"]:
        return
    try:
        for fact in extract(kind, payload):
            db.execute(
                "INSERT INTO instruction_events VALUES(?,?,?,?)",
                (state["path"], state["lines"], fact.get("cwd"), json.dumps(fact)),
            )
    except (ValueError, TypeError, AttributeError, KeyError, RecursionError):
        # A malformed optional tool event must not invalidate a visible message.
        return


def trace(db, turn):
    result = {"cli": "", "model": "", "cwd": "", "commit": "", "guidance": [], "events": []}
    pending = {}
    reads = set()
    for line, data in db.execute(
        "SELECT line, data FROM instruction_events WHERE path=? AND line<=? ORDER BY line,rowid",
        (turn["path"], turn["line"]),
    ):
        fact = json.loads(data)
        if "cwd" in fact:
            result["cwd"] = fact["cwd"]
            for key in ("model", "cli", "commit"):
                if fact[key]:
                    result[key] = fact[key]
        elif "guidance" in fact:
            result["guidance"].append({"line": line, "hash": fact["guidance"]})
        elif "skill_call" in fact:
            reads.add(fact["skill_call"])
        elif "skill_result" in fact:
            if fact["skill_result"] in reads:
                reads.discard(fact["skill_result"])
                result["events"].append({"path": fact["path"], "event": "File read", "line": line})
        elif "call" in fact:
            pending[fact["call"]] = fact["path"]
        elif "success" in fact:
            if path := pending.pop(fact["success"], None):
                result["events"].append({"path": path, "event": "File read", "line": line})
        else:
            result["events"].append({**fact, "line": line})
    return result

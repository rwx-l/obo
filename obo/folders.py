"""Local folder suggestions. Only native picks and known locations supply paths."""

import os
import subprocess
from pathlib import Path

from .common import Problem, require

UNAVAILABLE = (OSError, RuntimeError, UnicodeError, Problem, subprocess.SubprocessError)


def _local_git(root, command, *args, optional=False):
    """Read local project and worktree metadata without contacting remotes."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(
        GIT_OPTIONAL_LOCKS="0",
        GIT_TERMINAL_PROMPT="0",
        GIT_NO_LAZY_FETCH="1",
        GIT_NO_REPLACE_OBJECTS="1",
        GIT_ALLOW_PROTOCOL="",
    )
    run = subprocess.run(
        [
            "git",
            "-c",
            "core.fsmonitor=false",
            "-c",
            "core.hooksPath=/dev/null",
            "-C",
            str(root),
            command,
            *args,
        ],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=10,
        check=False,
    )
    if run.returncode:
        if optional:
            return None
        raise Problem("Choose a readable Git project.")
    return run.stdout


def _rev_parse(root, *args, optional=False):
    return _local_git(root, "rev-parse", *args, optional=optional)


def tracked_files(root):
    raw = _local_git(root, "ls-files", "--cached", "-z", optional=True) or b""
    if raw.count(b"\0") > 20000:
        return
    for name in raw.split(b"\0"):
        path = Path(os.fsdecode(name))
        if name and not path.is_absolute() and ".." not in path.parts and str(path).isprintable():
            yield path


def worktree(project, path):
    def common(root):
        return _rev_parse(root, "--path-format=absolute", "--git-common-dir").strip()

    require(
        common(project) == common(path)
        and Path(_rev_parse(path, "--show-toplevel").decode().rstrip("\n")) == path,
        "Choose a worktree root of the selected project.",
    )


def codex_home():
    configured = os.environ.get("CODEX_HOME", "")
    if configured:
        return Path(os.path.expanduser(configured)).absolute()
    return Path.home() / ".codex"


def personal_roots():
    codex = codex_home()
    return {
        "global": codex,
        "user": Path.home() / ".agents/skills",
        "legacy": codex / "skills",
        "system": codex / "skills/.system",
        "admin": Path("/etc/codex/skills"),
        "plugins": codex / "plugins/cache",
    }


def validate(path, state):
    resolved = path.resolve(strict=True)
    require(
        resolved.is_dir()
        and resolved.parent != resolved
        and os.access(resolved, os.R_OK | os.X_OK),
        "Choose a readable directory below /.",
    )
    require(
        not state.is_relative_to(resolved) and not resolved.is_relative_to(state),
        "The private state directory must be outside selected folders.",
    )
    return resolved


def existing(path, state):
    try:
        return validate(path, state)
    except UNAVAILABLE:
        return None


def detected_roots(state):
    # Keep installation aliases for matching transcript paths and checking link policy.
    return {key: path for key, path in personal_roots().items() if existing(path, state)}


def checkout(folder):
    try:
        root = _rev_parse(folder, "--show-toplevel", optional=True)
        if root:
            return Path(root.decode().rstrip("\n"))
    except UNAVAILABLE:
        pass
    return None


def launch_project(state):
    try:
        cwd = Path.cwd()
        root = checkout(cwd)
        if not root and ((cwd / "AGENTS.md").is_file() or (cwd / ".agents/skills").is_dir()):
            root = cwd
        if root and root != Path.home():
            return existing(root, state)
    except UNAVAILABLE:
        pass
    return None


def suggestions(state):
    history = existing(codex_home() / "sessions", state)
    return {"source": str(history)} if history else {}

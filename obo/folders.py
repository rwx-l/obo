"""Local folder suggestions. Only native picks and known locations supply paths."""

import os
import subprocess
from pathlib import Path

from . import skills
from .common import Problem, require

UNAVAILABLE = (OSError, RuntimeError, UnicodeError, Problem, subprocess.SubprocessError)


def codex_home():
    configured = os.environ.get("CODEX_HOME", "")
    if configured:
        return Path(os.path.expanduser(configured)).absolute()
    return Path.home() / ".codex"


def repository_parent():
    data = Path(os.environ.get("XDG_DATA_HOME", ""))
    if not data.is_absolute():
        data = Path.home() / ".local/share"
    return data / "obo/repos"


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


def validate(path, state, *, new_child=None):
    resolved = path.resolve(strict=True)
    require(
        resolved.is_dir()
        and resolved.parent != resolved
        and os.access(resolved, os.R_OK | os.X_OK),
        "Choose a readable directory below /.",
    )
    if new_child is not None:
        # Only the checkout becomes a source. Its parent can be the user's home.
        require(new_child not in ("", ".", "..") and "/" not in new_child, "Invalid folder name.")
        require(os.access(resolved, os.W_OK), "Choose a writable parent folder.")
        resolved = resolved / new_child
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
        root = skills.git(folder, "rev-parse", "--show-toplevel", optional=True)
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


def has_tracked_skill(folder):
    try:
        for relative in skills.tracked(folder):
            path = folder / relative
            if path.is_file() and path.resolve() == path and os.access(path, os.R_OK):
                return True
    except UNAVAILABLE:
        pass
    return False


def suggestions(state):
    history = existing(codex_home() / "sessions", state)
    return {"source": str(history)} if history else {}

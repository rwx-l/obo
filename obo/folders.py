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


def review_scope(project, folder):
    # A nested checkout or linked shared repository is independent of the project.
    if folder.is_relative_to(project) and checkout(folder) == project:
        return "project"
    return "shared"


def has_tracked_skill(folder):
    try:
        for relative in skills.tracked(folder):
            path = folder / relative
            if path.is_file() and path.resolve() == path and os.access(path, os.R_OK):
                return True
    except UNAVAILABLE:
        pass
    return False


def linked_library(roots, state):
    # Individual links into agent-kit/skills are common. Only suggest a single,
    # unambiguous library. Never infer an edit target from a project symlink.
    parents = set()
    for root in roots:
        try:
            for link in root.iterdir():
                if (
                    link.is_symlink()
                    and (skill := existing(link, state))
                    and skill.parent.name == "skills"
                    and (skill / "SKILL.md").is_file()
                ):
                    parents.add(skill.parent)
        except UNAVAILABLE:
            continue
    if len(parents) == 1:
        folder = existing(parents.pop(), state)
        if folder and has_tracked_skill(folder):
            return folder
    return None


def review_folder(project, state):
    for relative in (".agents/skills", "skills", ".codex/skills"):
        candidate = existing(project / relative, state)
        if candidate and candidate.is_relative_to(project) and has_tracked_skill(candidate):
            return candidate, review_scope(project, candidate)
    roots = personal_roots()
    shared = [root for k in ("user", "legacy") if (root := existing(roots[k], state))]
    for candidate in shared:
        if has_tracked_skill(candidate):
            return candidate, "shared"
    if library := linked_library(shared, state):
        return library, "shared"
    return None


def suggestions(project, state):
    found = {}
    history = existing(codex_home() / "sessions", state)
    if history:
        found["source"] = str(history)
    if (
        project
        and existing(Path(project), state) == Path(project)
        and (review := review_folder(Path(project), state))
    ):
        found["skills"] = str(review[0])
        found["scope"] = review[1]
    return found

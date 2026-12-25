"""Explicit, local links from registered libraries into the active project only."""

import os
import re
import stat
from pathlib import Path

from . import folders, inventory, skills
from .common import Problem, digest, directory, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS project_links(
 project TEXT, name TEXT, source TEXT, identity TEXT, PRIMARY KEY(project,name));
"""


def identity(fd, name, source):
    info = os.stat(name, dir_fd=fd, follow_symlinks=False)
    require(
        stat.S_ISLNK(info.st_mode) and os.readlink(name, dir_fd=fd) == source,
        "The installed link was replaced. Check it manually.",
    )
    return digest([source, info.st_dev, info.st_ino, info.st_ctime_ns])


def options(db, config, rows):
    """Offer only registered, external Git sources and links created by this app."""
    project = Path(config["project"])
    if project == Path.home():
        return []
    folder = project / ".agents/skills"
    choices = []
    occupied = set()
    for name, source, receipt in db.execute(
        "SELECT name,source,identity FROM project_links WHERE project=?", (str(project),)
    ):
        try:
            with directory(folder) as fd:
                if identity(fd, name, source) != receipt:
                    continue
        except inventory.ERRORS:
            continue
        occupied.add(name)
        choices.append(
            {
                "key": digest(str(Path(source) / "SKILL.md")),
                "action": "remove",
                "destination": str(folder / name),
                "source": source,
                "receipt": receipt,
            }
        )

    for row in rows:
        cell = row["cells"].get(str(project))
        if cell and cell["installed"]:
            occupied.add(row["name"])
    for row in rows:
        cell = row["cells"].get(str(project))
        name = row["name"]
        source = Path(row["absolute"]).parent
        if (
            row.get("unstable")
            or name in occupied
            or not (
                row.get("library")
                or (cell and (cell["review"] == "shared" or "Additional" in cell["scopes"]))
            )
            or not row.get("repository")
            or source.is_relative_to(project)
            or project.is_relative_to(source)
            or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}", name)
            or os.path.lexists(folder / name)
        ):
            continue
        choices.append(
            {
                "key": row["key"],
                "action": "install",
                "destination": str(folder / name),
                "source": str(source),
                "sha256": row["sha256"],
            }
        )
    return choices


def check_project(project, destination, state):
    require(
        project != Path.home()
        and folders.existing(project, state) == project
        and destination.parent == project / ".agents/skills",
        "Select a valid project folder.",
    )
    for folder in (project / ".agents", destination.parent):
        require(
            not folder.is_symlink() and (not folder.exists() or folder.is_dir()),
            "The project skill path must use regular directories.",
        )
    if folders.checkout(project):
        tracked = skills.git(project, "ls-files", "-z", "--", str(destination.relative_to(project)))
        require(not tracked, "This project path is tracked by Git. Manage it in the repository.")


def prepare(config, state, choices, key, action, sha256):
    choice = next((c for c in choices if c["key"] == key and c["action"] == action), None)
    if choice is None:
        raise Problem("This link action is no longer available. Refresh deployments.")
    project = Path(config["project"])
    destination = Path(choice["destination"])
    check_project(project, destination, state)
    if action == "install":
        source = Path(choice["source"])
        require(
            choice["sha256"] == sha256 and "SKILL.md" in skills.tracked(source),
            "Select an unchanged, Git-tracked library skill. Refresh deployments.",
        )
        require(
            not os.path.lexists(destination)
            and not os.path.lexists(destination.parent / "SKILL.md"),
            "Choose a free location in the project skill directory.",
        )
    return choice


def apply(db, config, choice):
    project = Path(config["project"])
    destination = Path(choice["destination"])
    source = choice["source"]
    name = destination.name
    if choice["action"] == "install":
        for folder in (project / ".agents", destination.parent):
            with directory(folder.parent) as parent:
                try:
                    os.mkdir(folder.name, mode=0o700, dir_fd=parent)
                except FileExistsError:
                    pass
        with directory(destination.parent) as fd:
            # symlink fails if anything appeared here since preview. Never replace it.
            os.symlink(source, name, dir_fd=fd)
            receipt = identity(fd, name, source)
            os.fsync(fd)
        with db:
            db.execute(
                "INSERT OR REPLACE INTO project_links VALUES(?,?,?,?)",
                (str(project), name, source, receipt),
            )
    else:
        with directory(destination.parent) as fd:
            require(identity(fd, name, source) == choice["receipt"], "Project link changed.")
            os.unlink(name, dir_fd=fd)
            os.fsync(fd)
        with db:
            db.execute("DELETE FROM project_links WHERE project=? AND name=?", (str(project), name))

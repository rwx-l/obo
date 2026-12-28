"""Explicit, local links from registered libraries into the active project only."""

import os
import re
import secrets
import stat
from pathlib import Path

from . import folders, inventory, libraries, skills
from .common import Problem, digest, directory, open_regular, require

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
    """Offer only registered sources and links created by this app."""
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
        name = row["name"]
        source = Path(row["absolute"]).parent
        if (
            row.get("unstable")
            or name in occupied
            or not row.get("library")
            or source.is_relative_to(folder)
            or folder.is_relative_to(source)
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
    if folders.checkout(project) or any(
        os.path.lexists(p / ".git") for p in (project, *project.parents)
    ):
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
        require(
            choice["sha256"] == sha256,
            "Select an unchanged, registered skill. Refresh deployments.",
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


def fingerprint(folder, sha256):
    """Compare complete skill trees, including hidden files and executable flags."""
    root = ""
    files = {}
    remaining = 16_000_000
    pending = [folder]
    while pending:
        parent = pending.pop()
        with directory(parent) as fd, os.scandir(fd) as entries:
            info = os.fstat(fd)
            require(info.st_uid == os.getuid(), "Choose a skill directory you own.")
            if parent == folder:
                root = digest([info.st_dev, info.st_ino])
            for entry in entries:
                path = parent / entry.name
                relative = path.relative_to(folder)
                require(
                    len(files) < 512 and len(relative.parts) <= 16 and entry.name != ".git",
                    "This folder cannot be compared automatically.",
                )
                if entry.is_dir(follow_symlinks=False):
                    pending.append(path)
                    files[str(relative)] = None
                    continue
                require(
                    entry.is_file(follow_symlinks=False), "Check special files and links manually."
                )
                with open_regular(fd, entry.name) as stream:
                    info = os.fstat(stream.fileno())
                    require(
                        info.st_uid == os.getuid()
                        and info.st_nlink == 1
                        and not info.st_mode & 0o7000
                        and info.st_size <= remaining,
                        "Check file ownership, links, permissions and size.",
                    )
                    data = stream.read(remaining + 1)
                    remaining -= len(data)
                    require(remaining >= 0, "Skill exceeds the comparison limit.")
                    files[str(relative)] = (digest(data), info.st_mode & 0o111)
    skill = files.get("SKILL.md")
    require(
        skill and skill[0] == sha256,
        "Skill changed. Refresh Agent Configuration.",
    )
    return root, digest(files)


def check_copy(config, state, registered, source):
    project = Path(config["project"])
    folder = project / ".agents/skills"
    with directory(source) as fd:
        name = skills.split(skills.contents(fd)[0])[2]["name"]
    destination = folder / name
    require(
        re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}", name)
        and not source.is_relative_to(folder)
        and not folder.is_relative_to(source)
        and not destination.is_relative_to(config["source"])
        and not Path(config["source"]).is_relative_to(destination)
        and not any(Path(path).is_relative_to(destination) for path in registered)
        and not any(os.path.lexists(p / ".git") for p in (folder, folder.parent))
        and not os.path.lexists(folder / "SKILL.md"),
        "Choose an independent project copy and registered source.",
    )
    check_project(project, destination, state)
    require(
        destination.stat().st_dev == state.stat().st_dev, "The backup needs the same filesystem."
    )
    return destination


def consolidation(db, config, state, key, sha256):
    _, registered = libraries.index(db, state)
    item = next((s for s in registered.values() if s.key == key), None)
    if item is None:
        raise Problem("Refresh the registered skills.")
    source = (item.folder / item.path).parent
    destination = check_copy(config, state, registered, source)
    shared_id, shared = fingerprint(source, sha256)
    local_id, local = fingerprint(destination, sha256)
    require(shared == local, "The skill folders differ. Review the files before linking.")
    return {
        "key": key,
        "action": "consolidate",
        "sha256": sha256,
        "source": str(source),
        "destination": str(destination),
        "source_id": shared_id,
        "local_id": local_id,
        "tree": local,
    }


def consolidate(db, config, state, plan):
    """Keep the original directory intact, including on a failed link or database write."""
    destination = Path(plan["destination"])
    name, source = destination.name, plan["source"]
    backup = state / ("skill-backup-" + secrets.token_hex(12))
    with directory(destination.parent) as fd, directory(state) as home:
        os.mkdir(backup.name, mode=0o700, dir_fd=home)
        with directory(backup) as saved:
            os.rename(name, name, src_dir_fd=fd, dst_dir_fd=saved)
            receipt = None
            try:
                os.fsync(saved)
                os.fsync(home)
                require(
                    fingerprint(backup / name, plan["sha256"]) == (plan["local_id"], plan["tree"])
                    and fingerprint(Path(source), plan["sha256"])
                    == (plan["source_id"], plan["tree"]),
                    "Skills changed. Refresh Agent Configuration.",
                )
                os.symlink(source, name, dir_fd=fd)
                receipt = identity(fd, name, source)
                os.fsync(fd)
                with db:
                    db.execute(
                        "INSERT OR REPLACE INTO project_links VALUES(?,?,?,?)",
                        (config["project"], name, source, receipt),
                    )
            except Exception:
                if receipt and identity(fd, name, source) == receipt:
                    os.unlink(name, dir_fd=fd)
                if name in os.listdir(fd):
                    raise Problem(
                        f"The project path is occupied. Recover the original from {backup}."
                    ) from None
                os.rename(name, name, src_dir_fd=saved, dst_dir_fd=fd)
                raise
    return str(backup / name)

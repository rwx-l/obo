"""Local Git libraries shared by all profiles. Registration never installs a skill."""

import os
import stat
from pathlib import Path

from . import folders, skills
from .common import Problem, digest, directory, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS libraries(
 id TEXT PRIMARY KEY, root TEXT UNIQUE, folder TEXT, identity TEXT);
"""


def identity(root):
    # A worktree has its own Git directory even when it shares an object database.
    git_dir = Path(skills.git(root, "rev-parse", "--absolute-git-dir").decode().rstrip("\n"))
    checkout, metadata = root.stat(), git_dir.stat()
    return digest(
        [checkout.st_dev, checkout.st_ino, str(git_dir), metadata.st_dev, metadata.st_ino]
    )


def validate(record, state):
    root, folder = Path(record["root"]), Path(record["folder"])
    require(
        folders.existing(root, state) == root
        and folders.existing(folder, state) == folder
        and folder.is_relative_to(root)
        and folders.checkout(folder) == root
        and identity(root) == record["identity"],
        "Library moved or was replaced. Check the checkout and register it again.",
    )
    return root, folder


def register(db, state, selected):
    folder = folders.validate(selected, state)
    root = folders.checkout(folder)
    if root is None:
        raise Problem("Choose a Git checkout or its tracked skill folder.")
    if folder == root:
        for candidate in (root / "skills", root / ".agents/skills"):
            if (
                candidate.is_dir()
                and candidate.resolve() == candidate
                and folders.checkout(candidate) == root
                and folders.has_tracked_skill(candidate)
            ):
                folder = candidate
                break
    key = digest(str(root))
    require(
        not db.execute("SELECT 1 FROM libraries WHERE id=?", (key,)).fetchone(),
        "This checkout is already registered.",
    )
    record = {"root": str(root), "folder": str(folder), "identity": identity(root)}
    validate(record, state)
    for path in skills.tracked(folder):
        try:
            skills.read(folder, path)
            break
        except folders.UNAVAILABLE:
            continue
    else:
        raise Problem("Choose a folder with at least one valid, Git-tracked SKILL.md.")
    with db:
        db.execute(
            "INSERT INTO libraries VALUES(?,?,?,?)",
            (key, str(root), str(folder), record["identity"]),
        )
    return key


def unregister(db, key):
    with db:
        removed = db.execute("DELETE FROM libraries WHERE id=?", (key,))
        require(removed.rowcount == 1, "Unknown library.")


def index(db, state):
    """Expose only tracked, regular skill files, never the whole checkout as a link target."""
    libraries = []
    paths = {}
    for record in db.execute("SELECT * FROM libraries ORDER BY root"):
        info = {k: record[k] for k in ("id", "root", "folder")}
        libraries.append(info)
        try:
            _, folder = validate(record, state)
            tracked = list(skills.tracked(folder))
            for path in tracked:
                file = folder / path
                try:
                    with directory(file.parent) as parent:
                        mode = os.stat(file.name, dir_fd=parent, follow_symlinks=False).st_mode
                        require(stat.S_ISREG(mode), "Unavailable skill.")
                except folders.UNAVAILABLE:
                    info["partial"] = True
                    continue
                paths[str(file)] = record["id"]
        except folders.UNAVAILABLE:
            info["unavailable"] = True
    return libraries, paths

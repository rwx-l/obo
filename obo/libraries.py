"""Local Obo skills. Transcript paths and project copies never grant write access."""

import os
from dataclasses import dataclass
from pathlib import Path

from . import folders, skills
from .common import Problem, digest, directory


def directory_identity(folder):
    with directory(folder) as fd:
        info = os.fstat(fd)
    return digest([info.st_dev, info.st_ino])


@dataclass(frozen=True)
class Source:
    library: str
    identity: str
    folder: Path
    path: str
    kind: str

    @property
    def key(self):
        return digest([str(self.folder), self.path])


def index(state):
    paths = {}
    root = state / "skills"
    with directory(root) as fd:
        for name in sorted(os.listdir(fd)):
            if name.startswith("."):
                continue
            folder = root / name
            try:
                with directory(folder) as child:
                    info = os.fstat(child)
                    identity = digest([info.st_dev, info.st_ino])
                    skills.validate_file(os.stat("SKILL.md", dir_fd=child, follow_symlinks=False))
            except folders.UNAVAILABLE:
                continue
            path = f"{name}/SKILL.md"
            paths[str(root / path)] = Source("local", identity, root, path, "directory")
    return paths


def resolve(state, key):
    for source in index(state).values():
        if source.key == key:
            return source
    raise Problem("Skill is no longer in the local Library.")

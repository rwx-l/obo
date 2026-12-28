"""Current skill files across saved projects, independent of the active search index."""

from collections import Counter, defaultdict
from pathlib import Path

from . import folders, inventory
from .common import digest

INSTALLED = {"Project", "Directory", "Worktree"}


def scan_project(db, saved, state):
    """Revalidate saved roots before trusting any of their links."""
    config = dict(saved)
    project = Path(config["project"])
    warnings = []
    if folders.existing(project, state) != project:
        return {}, [str(project)]
    config["worktrees"] = []
    for value in saved.get("worktrees", []):
        root = Path(value)
        try:
            if folders.existing(root, state) != root:
                warnings.append(value)
                continue
            folders.worktree(project, root)
            config["worktrees"].append(value)
        except inventory.ERRORS:
            warnings.append(value)
    scan = inventory.Scan(config)
    roots = {project: "Project", **{Path(p): "Worktree" for p in config["worktrees"]}}
    # Restrict nested discovery to working directories previously validated by Obo.
    # Don't walk an entire checkout or open arbitrary paths mentioned in a transcript.
    for (cwd,) in db.execute(
        "SELECT DISTINCT cwd FROM observations WHERE project=? AND source=?",
        (saved["project"], saved["source"]),
    ):
        try:
            for scope, folder in inventory.locations(config, cwd):
                if scope == "Directory":
                    roots.setdefault(folder, scope)
        except inventory.ERRORS:
            continue
    for folder, scope in roots.items():
        scan.folder(folder / ".agents/skills", scope)
    return scan.docs, sorted(set(warnings + scan.warnings))


def matrix(db, profiles, state):
    projects = []
    sources = {}
    names = defaultdict(set)

    def add(doc):
        path = doc["absolute"]
        row = sources.setdefault(
            path,
            {
                "key": digest(path),
                "absolute": path,
                "name": doc["name"],
                "sha256": doc["sha256"],
                "cells": {},
            },
        )
        if row["sha256"] != doc["sha256"]:
            row["unstable"] = True
        names[doc["name"]].add(doc["sha256"])
        return row

    for project, config in profiles.items():
        docs, warnings = scan_project(db, config, state)
        projects.append({"path": project, "warnings": warnings})
        observed = [doc for doc in docs.values() if INSTALLED.intersection(doc["scopes"])]
        counts = Counter(doc["name"] for doc in observed)
        for doc in docs.values():
            row = add(doc)
            installed = bool(INSTALLED.intersection(doc["scopes"]))
            row["cells"][project] = {
                "id": doc["id"],
                "scopes": doc["scopes"],
                "aliases": doc["aliases"],
                "installed": installed,
                "conflict": installed and counts[doc["name"]] > 1,
            }
    rows = sorted(sources.values(), key=lambda r: (r["name"].casefold(), r["absolute"]))
    for row in rows:
        row["versions"] = len(names[row["name"]])
        row["coverage"] = sum(c["installed"] for c in row["cells"].values())
    return {"projects": projects, "rows": rows}

"""Current skill files across saved projects, independent of the active search index."""

from collections import Counter, defaultdict
from pathlib import Path

from . import folders, inventory, skills
from .common import digest

# A review folder, an extra library and a plugin cache provide candidates only.
INSTALLED = {"Project", "Directory", "Worktree", "User", "System", "Admin"}


def scan_project(db, saved, state):
    """Revalidate saved roots before trusting any of their links."""
    config = dict(saved)
    project = Path(config["project"])
    warnings = []
    if folders.existing(project, state) != project:
        return {}, [str(project)]
    for key in ("extra", "worktrees"):
        config[key] = []
        for value in saved.get(key, []):
            root = Path(value)
            try:
                if folders.existing(root, state) != root:
                    warnings.append(value)
                    continue
                if key == "worktrees":
                    skills.worktree(project, root)
                config[key].append(value)
            except inventory.ERRORS:
                warnings.append(value)
    if config.get("skills"):
        library = Path(config["skills"])
        if folders.existing(library, state) != library:
            warnings.append(str(library))
            config["skills"] = ""

    scan = inventory.Scan(config, state, deployments=True)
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


def working_changes(rows):
    """Compare file bytes to HEAD without invoking Git filters or reading unbounded blobs."""
    checkouts = defaultdict(list)
    for row in rows:
        if row.get("repository") and row.get("commit"):
            checkouts[row["repository"]].append(row)
    for root, items in checkouts.items():
        for start in range(0, len(items), 100):
            batch = items[start : start + 100]
            paths = [str(Path(row["absolute"]).relative_to(root)) for row in batch]
            try:
                listing = skills.git(root, "ls-tree", "-z", batch[0]["commit"], "--", *paths)
                blobs = {}
                for record in listing.decode().split("\0"):
                    if record:
                        status, path = record.split("\t", 1)
                        blobs[path] = status.split()[2]
            except inventory.ERRORS:
                continue
            for path, row in zip(paths, batch, strict=True):
                if row["commit"] != batch[0]["commit"]:
                    continue
                if path not in blobs:
                    row["change"] = "Outside HEAD"
                else:
                    row["change"] = "Matches HEAD" if blobs[path] == row["blob"] else "Modified"


def matrix(db, profiles, state):
    projects = []
    sources = {}
    names = defaultdict(set)
    for project, config in profiles.items():
        docs, warnings = scan_project(db, config, state)
        projects.append(
            {"path": project, "personal": config.get("personal", False), "warnings": warnings}
        )
        observed = [doc for doc in docs.values() if INSTALLED.intersection(doc["scopes"])]
        counts = Counter(doc["name"] for doc in observed)
        for path, doc in docs.items():
            row = sources.setdefault(
                path,
                {
                    "key": digest(path),
                    "absolute": path,
                    "name": doc["name"],
                    "sha256": doc["sha256"],
                    "repository": doc.get("repository"),
                    "commit": doc.get("commit"),
                    "blob": doc.get("blob"),
                    "cells": {},
                },
            )
            if row["sha256"] != doc["sha256"] or row["commit"] != doc.get("commit"):
                row["unstable"] = True
            names[doc["name"]].add(doc["sha256"])
            installed = bool(INSTALLED.intersection(doc["scopes"]))
            row["cells"][project] = {
                "id": doc["id"],
                "scopes": doc["scopes"],
                "aliases": doc["aliases"],
                "installed": installed,
                "conflict": installed and counts[doc["name"]] > 1,
                "review": config["scope"] if doc["tracked"] else "",
            }
    rows = sorted(sources.values(), key=lambda r: (r["name"].casefold(), r["absolute"]))
    working_changes(rows)
    for row in rows:
        row.pop("blob")
        row["versions"] = len(names[row["name"]])
        row["coverage"] = sum(c["installed"] for c in row["cells"].values())
    return {"projects": projects, "rows": rows}

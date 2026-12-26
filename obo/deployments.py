"""Current skill files across saved projects, independent of the active search index."""

from collections import Counter, defaultdict
from pathlib import Path

from . import folders, inventory, libraries, skills
from .common import digest

# Registration alone does not indicate installation.
INSTALLED = {"Project", "Directory", "Worktree"}


def scan_project(db, saved, state, registered):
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
            skills.worktree(project, root)
            config["worktrees"].append(value)
        except inventory.ERRORS:
            warnings.append(value)
    scan = inventory.Scan(config, deployments=True, registered=registered)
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
    registry, registered = libraries.index(db, state)
    projects = []
    sources = {}
    names = defaultdict(set)

    def add(doc):
        path = doc["absolute"]
        row = sources.setdefault(
            path,
            {
                "key": digest(path),
                "library": registered[path].library if path in registered else None,
                "review": registered[path].key if path in registered else None,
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
        return row

    # One library scan per matrix, regardless of how many projects consume it.
    catalog = inventory.Documents(deployments=True)
    for source in registered:
        catalog.add(Path(source), "Library")
    for doc in catalog.docs.values():
        add(doc)
    for lib in registry:
        lib["count"] = sum(registered[p].library == lib["id"] for p in catalog.docs)
        if any(registered[p].library == lib["id"] for p in catalog.warnings):
            lib["partial"] = True

    for project, config in profiles.items():
        docs, warnings = scan_project(db, config, state, registered)
        projects.append({"path": project, "warnings": warnings})
        observed = [doc for doc in docs.values() if INSTALLED.intersection(doc["scopes"])]
        counts = Counter(doc["name"] for doc in observed)
        for doc in docs.values():
            row = add(doc)
            installed = bool(INSTALLED.intersection(doc["scopes"]))
            row["cells"][project] = {
                "id": row["review"] or doc["id"],
                "scopes": doc["scopes"],
                "aliases": doc["aliases"],
                "installed": installed,
                "conflict": installed and counts[doc["name"]] > 1,
            }
    rows = sorted(sources.values(), key=lambda r: (r["name"].casefold(), r["absolute"]))
    working_changes(rows)
    for row in rows:
        row.pop("blob")
        row["versions"] = len(names[row["name"]])
        row["coverage"] = sum(c["installed"] for c in row["cells"].values())
    return {"projects": projects, "rows": rows, "libraries": registry}

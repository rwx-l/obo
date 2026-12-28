"""Git actions scoped to project skills and registered checkouts."""

import json
from dataclasses import replace
from pathlib import Path

from . import discovery, drafts, folders, publish, skills, updates
from .common import Problem, digest, directory, require


def sources(app):
    project = Path(app.config["project"])
    local = project / ".agents/skills"
    root = folders.checkout(project)
    repos = {item["root"]: item for item in app.library_sources() if item["kind"] == "git"}
    if root:
        if str(root) not in repos:
            repos[str(root)] = {
                "id": "project",
                "kind": "git",
                "root": str(root),
                "folder": str(local),
                "label": root.name,
                "provider": "git",
                **updates.status(root),
            }
        repos[str(root)]["project"] = True
    for repo in sorted(repos.values(), key=lambda r: not r.get("project")):
        if repo.get("unavailable"):
            yield repo, []
            continue
        folders_to_check = [Path(repo["folder"])]
        if repo.get("project") and not local.is_relative_to(folders_to_check[0]):
            folders_to_check.append(local)
        yield repo, folders_to_check


def receipt_key(root, branch):
    return "skill_commit:" + digest([str(root), branch])


def remember(app, plan, commit, publication):
    key = receipt_key(plan.root, plan.branch)
    with app.db:
        if publication["pushed"] or not plan.url:
            app.db.execute("DELETE FROM settings WHERE key=?", (key,))
            return
        receipt = {
            **publication,
            "id": commit,
            "commit": commit,
            "repository": str(plan.root),
            "path": str(plan.root / plan.relative),
            "branch": plan.branch,
            "hash": digest(plan.result.encode()),
            "remote_id": digest(plan.url),
        }
        app.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, json.dumps(receipt)))


def changes(app, repo, paths):
    root = Path(repo["root"])
    receipt = app.setting(receipt_key(root, repo["branch"]), {})
    if (
        repo["head"]
        and receipt.get("commit") == repo["head"]
        and repo["upstream"]
        and updates.revision(root, "refs/remotes/" + repo["upstream"]) != repo["head"]
    ):
        path = Path(receipt["path"])
        if any(path.is_relative_to(folder) for folder in paths):
            yield path, "Retry push" if receipt["push_requested"] else "Review push", receipt
    raw = skills.git(
        root,
        "status",
        "--porcelain=v1",
        "--no-renames",
        "-z",
        "--untracked-files=all",
        "--",
        *(str(p.relative_to(root)) for p in paths),
    )
    for entry in raw.split(b"\0"):
        if not entry or entry[3:].split(b"/")[-1] != b"SKILL.md":
            continue
        status = entry[:2].decode()
        path = root / entry[3:].decode()
        if path.name != "SKILL.md" or not any(path.is_relative_to(folder) for folder in paths):
            continue
        label = {
            "??": "New",
            " M": "Modified",
            "M ": "Staged",
            "A ": "Added",
            " D": "Deleted",
            "D ": "Deleted",
        }.get(status, "Check index")
        yield path, label, None


def project_skills(app):
    folder = Path(app.config["project"]) / ".agents/skills"
    if not folder.is_dir() or folder.resolve() != folder:
        return
    for path in sorted(folder.glob("*/SKILL.md")):
        try:
            with directory(path.parent) as fd:
                text, _ = skills.contents(fd)
            if discovery.draft_name(text) == path.parent.name:
                yield path, text
        except folders.UNAVAILABLE:
            continue


def listing(app):
    repos = []
    for repo, paths in sources(app):
        repo["changes"] = []
        if paths:
            try:
                for path, label, receipt in changes(app, repo, paths):
                    repo["changes"].append(
                        {
                            "id": digest([str(path), label]),
                            "path": str(path.relative_to(repo["root"])),
                            "status": label,
                            "commit": receipt["commit"] if receipt else None,
                        }
                    )
            except folders.UNAVAILABLE:
                repo["partial"] = True
        if repo.get("head") and repo.get("upstream"):
            try:
                counts = skills.git(
                    Path(repo["root"]),
                    "rev-list",
                    "--left-right",
                    "--count",
                    repo["head"] + "...refs/remotes/" + repo["upstream"],
                    optional=True,
                )
                if counts:
                    repo["ahead"], repo["behind"] = map(int, counts.split())
            except folders.UNAVAILABLE:
                pass
        repos.append(repo)
    drafts_to_review = []
    matching_drafts = {}
    for card in app.discoveries():
        if card["bucket"] not in ("inbox", "verify", "followup"):
            continue
        report = discovery.assessment(app.db, app.config, card["id"]) or {}
        draft = drafts.saved(app.db, app.config, card["id"], report)
        if not draft or report["version"] != card["version"]:
            continue
        fix = card.get("fix") or {}
        if fix.get("pushed") or fix.get("published") or fix.get("tested"):
            continue
        matching_drafts[draft["skill_draft"]] = card["id"]
        if fix.get("action") == "Committed" and fix.get("remote_id"):
            for repo in repos:
                if repo["root"] == fix["repository"] and repo.get("head") == fix["commit"]:
                    repo["changes"].insert(
                        0,
                        {
                            "id": card["id"],
                            "path": str(Path(fix["path"]).relative_to(repo["root"])),
                            "status": "Retry push" if fix.get("push_requested") else "Review push",
                            "commit": fix["commit"],
                            "draft": card["id"],
                        },
                    )
        drafts_to_review.append(
            {
                "id": card["id"],
                "title": card["title"],
                "name": discovery.draft_name(draft["skill_draft"]),
                "fix": fix or None,
            }
        )
    return {
        "repositories": repos,
        "drafts": drafts_to_review,
        "skills": [
            {"id": digest(str(path)), "name": path.parent.name, "draft": matching_drafts.get(text)}
            for path, text in project_skills(app)
        ],
        "destinations": [
            target.library
            for target in drafts.targets(app.db, app.home, app.config)
            if target.scope == "shared" and target.repo
        ],
    }


def preview(app, item, library=""):
    if library:
        plan = share(app, item, library)
    else:
        plan = review(app, item)
    return replace(plan, workspace=(item, library))


def share(app, item, library):
    for path, text in project_skills(app):
        if digest(str(path)) != item:
            continue
        for target in drafts.targets(app.db, app.home, app.config):
            if target.scope != "shared" or not target.repo or target.library != library:
                continue
            destination = target.path(text)
            require(destination != path, "Choose another Git library.")
            if destination.exists():
                return publish.prepare("", "", text, target, "merge")
            install = drafts.preview_target(app.db, app.home, app.config, "", "", text, target)
            return publish.prepare("", "", text, target, "add", install)
    raise Problem("The project skill or library changed. Refresh Git.")


def review(app, item):
    for repo, paths in sources(app):
        if not paths:
            continue
        for path, label, receipt in changes(app, repo, paths):
            if digest([str(path), label]) != item:
                continue
            require(label not in ("Deleted", "Check index"), "Review this change in Git first.")
            with directory(path.parent) as fd:
                text, _ = skills.contents(fd)
            skills.split(text)
            target = drafts.Target(
                "working", repo["id"], path.parent, path.parent, Path(repo["root"])
            )
            return publish.prepare(
                "",
                "",
                text,
                target,
                "push" if receipt else "working",
                receipt=receipt,
                working_path=path,
            )
    raise Problem("The local change is no longer available. Refresh Git.")

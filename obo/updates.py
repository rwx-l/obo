"""User-initiated Git fetch and a separate, single-use fast-forward decision."""

import re
from pathlib import Path

from . import deployments, libraries, skills
from .common import require


def revision(root, ref):
    data = skills.git(root, "rev-parse", "--verify", "--quiet", ref + "^{commit}", optional=True)
    return data.decode().strip() if data else ""


def status(root):
    """Only local refs. Never put credential-bearing remote URLs in a response."""
    branch = skills.git(root, "symbolic-ref", "-q", "HEAD", optional=True)
    head = revision(root, "HEAD")
    info = {"head": head, "branch": "", "upstream": ""}
    if not branch:
        return info
    ref = branch.decode().strip()
    info["branch"] = ref.removeprefix("refs/heads/")
    fields = skills.git(
        root,
        "for-each-ref",
        "--format=%(refname)%00%(upstream)%00%(upstream:remotename)%00%(upstream:remoteref)",
        ref,
    )
    for line in fields.decode().splitlines():
        name, tracking, remote, source = line.split("\0")
        if (
            name == ref
            and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", remote)
            and tracking.startswith(f"refs/remotes/{remote}/")
            and source.startswith("refs/heads/")
        ):
            info.update(
                upstream=tracking.removeprefix("refs/remotes/"), remote=remote, source=source
            )
            break
    return info


def idle(root):
    git_dir = Path(skills.git(root, "rev-parse", "--absolute-git-dir").decode().rstrip("\n"))
    for marker in (
        "MERGE_HEAD",
        "REBASE_HEAD",
        "CHERRY_PICK_HEAD",
        "REVERT_HEAD",
        "rebase-apply",
        "rebase-merge",
        "sequencer",
        "BISECT_LOG",
    ):
        if (git_dir / marker).exists():
            return False
    return True


def clean(root):
    return idle(root) and not skills.git(
        root,
        "status",
        "--porcelain=v1",
        "-z",
        "--untracked-files=normal",
        "--ignore-submodules=none",
    )


def checkout(db, state, key):
    record = db.execute("SELECT * FROM libraries WHERE id=?", (key,)).fetchone()
    require(record, "Unknown library.")
    require(record["kind"] == "git", "Only registered Git repositories can be updated.")
    root, _ = libraries.validate(record, state)
    info = status(root)
    require(info["head"] and info["upstream"], "Choose a branch with a configured Git upstream.")
    return root, info


def fetch(root, info):
    refspec = "+" + info["source"] + ":refs/remotes/" + info["upstream"]
    result = skills.git(
        root,
        "-c",
        "core.sshCommand=ssh -o BatchMode=yes",
        "-c",
        "fetch.writeCommitGraph=false",
        "fetch",
        "--no-tags",
        "--no-prune",
        "--no-recurse-submodules",
        "--no-auto-maintenance",
        "--no-write-fetch-head",
        "--refmap=",
        info["remote"],
        refspec,
        optional=True,
        protocols="https:ssh:file",
    )
    require(result is not None, "Fetch failed. Check Git access and the configured upstream.")


def preview(db, state, profiles, key, *, refresh):
    root, info = checkout(db, state, key)
    if refresh:
        fetch(root, info)
        require(
            checkout(db, state, key) == (root, info), "Checkout changed during fetch. Check again."
        )
    head = info["head"]
    target = revision(root, "refs/remotes/" + info["upstream"])
    require(target, "Upstream revision is unavailable.")
    counts = skills.git(root, "rev-list", "--left-right", "--count", head + "..." + target)
    ahead, behind = map(int, counts.split())
    result = {**info, "id": key, "target": target, "ahead": ahead, "behind": behind}
    if ahead:
        result["reason"] = (
            "The branches have diverged. Reconcile them in Git."
            if behind
            else "This checkout has local commits ahead of the upstream."
        )
    elif not behind:
        result["reason"] = "Already up to date."
    elif not clean(root):
        result["reason"] = (
            "Finish the current Git operation or resolve local changes before updating."
        )
    if ahead or not behind:
        return result

    changes = (
        skills.git(
            root,
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--no-renames",
            "--name-status",
            "-z",
            head,
            target,
            "--",
        )
        .decode()
        .split("\0")
    )
    files = dict(zip(changes[1::2], changes[:-1:2], strict=True))
    result["files"] = [{"path": p, "status": s} for p, s in files.items()]
    matrix = deployments.matrix(db, profiles, state)
    affected = []
    for row in matrix["rows"]:
        if row["repository"] != str(root) or not row["coverage"]:
            continue
        folder = Path(row["absolute"]).parent.relative_to(root)
        if any(Path(path).is_relative_to(folder) for path in files):
            affected.append(
                {
                    "name": row["name"],
                    "path": str(folder),
                    "projects": sorted(p for p, c in row["cells"].items() if c["installed"]),
                }
            )
    result["affected"] = affected
    result["partial"] = any(p["warnings"] for p in matrix["projects"])
    return result


def apply(db, state, profiles, plan):
    key = plan["id"]
    require(
        "reason" not in plan and preview(db, state, profiles, key, refresh=False) == plan,
        "The checkout, upstream or project impact changed. Check again.",
    )
    root, info = checkout(db, state, key)
    require(
        info["head"] == plan["head"] and info["branch"] == plan["branch"],
        "The active branch changed. Check again.",
    )
    result = skills.git(
        root,
        "-c",
        "submodule.recurse=false",
        "-c",
        "merge.autostash=false",
        "merge",
        "--ff-only",
        "--no-autostash",
        "--no-overwrite-ignore",
        "--no-edit",
        plan["target"],
        optional=True,
    )
    require(
        result is not None and revision(root, "HEAD") == plan["target"],
        "Could not verify the fast-forward. Check the checkout in Git.",
    )

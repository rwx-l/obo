"""Explicit Git review for adding or merging one draft."""

from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory

from . import drafts, folders, libraries, skills, updates
from .common import Problem, digest, directory, require


@dataclass(frozen=True)
class Merge:
    source: libraries.Source
    before: str
    result: str
    mode: int
    index: bytes
    omitted: tuple[int, ...] = ()


@dataclass(frozen=True)
class WorkingFile:
    before: str
    mode: int
    index: bytes


@dataclass(frozen=True)
class PendingPush:
    fix_id: str
    commit: str
    before: str
    after: str
    prefer_ssh: bool


@dataclass(frozen=True)
class Publication:
    key: str
    version: str
    text: str
    target: drafts.Target
    root: Path
    identity: str
    relative: str
    head: str
    branch: str
    remote: str
    url: str
    ref: str
    install: drafts.Install | None
    merge: Merge | None
    pending: PendingPush | None = None
    working: WorkingFile | None = None
    workspace: tuple[str, str] | None = None

    @property
    def result(self):
        if self.pending:
            return self.pending.after
        return self.merge.result if self.merge else self.text

    def select_sections(self, omitted):
        if not self.merge:
            raise Problem("Choose a library merge first.")
        result = drafts.combine(self.merge.before, self.text, omitted)
        require(result != self.merge.before, "Select at least one addition to commit.")
        return replace(self, merge=replace(self.merge, result=result, omitted=tuple(omitted)))

    def summary(self):
        change = self.pending or self.merge or self.working
        original = change.before if change else ""
        return {
            "working": bool(self.working),
            "root": str(self.root),
            "path": self.relative,
            "branch": self.branch,
            "url": self.url,
            "sshUrl": ssh_url(self.url),
            "commit": self.pending.commit if self.pending else None,
            "original": original or None,
            "sections": drafts.additions(self.merge.before, self.text) if self.merge else [],
            "diff": skills.diff(original, self.result, self.relative),
            "branchToPush": self.ref.removeprefix("refs/heads/"),
        }


def push_url(root, info, expected=None):
    # No network during preview. Limit publication to a single, current upstream.
    if not info["upstream"] or updates.revision(root, "refs/remotes/" + info["upstream"]) != (
        expected or info["head"]
    ):
        return ""
    return upstream_url(root, info["remote"])


def upstream_url(root, remote, options=()):
    if skills.git(root, "config", "--bool", f"remote.{remote}.mirror", optional=True) == b"true\n":
        return ""
    urls = skills.git(root, *options, "remote", "get-url", "--push", "--all", remote, optional=True)
    if (
        not urls
        or urls.count(b"\n") != 1
        or urls != skills.git(root, *options, "remote", "get-url", remote, optional=True)
    ):
        return ""
    try:
        url = urls.decode().removesuffix("\n")
        if not Path(url).is_absolute():
            libraries.parse_remote(url)
        return url
    except folders.UNAVAILABLE:
        return ""


def ssh_url(url):
    if url.startswith("https://"):
        repo = libraries.parse_remote(url)
        if repo.provider in ("github", "gitlab"):
            return f"git@{repo.provider}.com:{repo.label}.git"
    return ""


def commit_link(url, commit):
    if url and not Path(url).is_absolute():
        repo = libraries.parse_remote(url)
        if repo.provider == "github":
            return f"https://github.com/{repo.label}/commit/{commit}"
        if repo.provider == "gitlab":
            return f"https://gitlab.com/{repo.label}/-/commit/{commit}"
    return ""


def prepare_merge(target, path, text, root, relative):
    identity = libraries.directory_identity(path.parent)
    with directory(path.parent) as fd:
        before, mode = skills.contents(fd, identity=identity)
    result = drafts.combine(before, text)
    require(before != result, "This draft is already included in the library.")
    # Compare raw blobs and file modes. Never stage existing local edits.
    blob = skills.git(root, "hash-object", "--stdin", data=before.encode()).strip()
    git_mode = b"100755" if mode & 0o100 else b"100644"
    entry = git_mode + b" " + blob + b" 0\t" + relative.encode() + b"\0"
    require(
        skills.git(root, "ls-tree", "-z", "HEAD", "--", relative)
        == git_mode + b" blob " + blob + b"\t" + relative.encode() + b"\0"
        and skills.git(root, "ls-files", "--stage", "-z", "--", relative) == entry,
        "The library skill has local changes or is untracked. Review it in Git first.",
    )
    source = libraries.Source(target.library, identity, path.parent, "SKILL.md", "file")
    return Merge(source, before, result, mode, entry)


def pending_push(app, key, root, relative, info):
    # Only republish Obo's exact, single-file commit, never the rest of a branch.
    card = next((c for c in app.discoveries() if c["id"] == key), {})
    fix = card.get("fix", {})
    require(card.get("bucket") == "followup", "Refresh Discoveries and review the branch in Git.")
    return reviewed_push(fix, root, relative, info)


def reviewed_push(fix, root, relative, info):
    commit = info["head"]
    require(
        fix.get("action") == "Committed"
        and not fix.get("published")
        and not fix.get("pushed")
        and fix.get("commit") == commit
        and fix.get("branch") == info["branch"]
        and fix.get("repository") == str(root)
        and fix.get("path") == str(root / relative)
        and folders.checkout((root / relative).parent) == root,
        "The pending commit changed. Refresh and review the branch in Git.",
    )
    parents = skills.git(root, "rev-list", "--parents", "-1", commit).decode().split()
    require(
        len(parents) == 2
        and skills.git(
            root, "diff-tree", "--no-renames", "--no-commit-id", "-r", "--name-only", "-z", commit
        )
        == relative.encode() + b"\0",
        "Only a single skill commit can be pushed here. Review the branch in Git.",
    )
    parent = parents[1]
    url = push_url(root, info, parent)
    require(
        url
        and digest(url) == fix.get("remote_id")
        and (not fix.get("push_ref") or fix["push_ref"] == info["source"]),
        "The upstream changed or is unavailable. Fetch and check it in Git.",
    )
    after = skills.git(root, "cat-file", "blob", commit + ":" + relative)
    require(
        digest(after) == fix["hash"] and drafts.matches(root / relative, after.decode()),
        "The skill changed. Review it again.",
    )
    before = skills.git(root, "cat-file", "blob", parent + ":" + relative, optional=True)
    prefer_ssh = bool(fix.get("push_ssh") or "Git could not sign in" in fix.get("message", ""))
    return (
        parent,
        url,
        PendingPush(fix["id"], commit, (before or b"").decode(), after.decode(), prefer_ssh),
    )


def preview(app, key, version, text, scope, library, operation="installed"):
    require(operation in ("installed", "add", "merge", "push"), "Choose a Git action.")
    install = (
        drafts.preview(app, key, version, text, scope, library) if operation == "add" else None
    )
    target = install.target if install else drafts.select(app, key, version, text, scope, library)
    return prepare(key, version, text, target, operation, install, app)


def prepare(
    key, version, text, target, operation, install=None, app=None, receipt=None, working_path=None
):
    scope = target.scope
    path = working_path or target.path(text)
    root = target.repo
    require(
        root
        and path.is_relative_to(root)
        and (
            operation in ("installed", "push", "working")
            or (scope == "shared" and operation in ("add", "merge"))
        ),
        "Choose a registered Git library.",
    )
    info = updates.status(root)
    require(
        info["branch"] and info["head"] and updates.idle(root),
        "Choose an existing branch and finish any ongoing Git operation.",
    )
    relative = str(path.relative_to(root))
    if operation == "push":
        parent, url, pending = (
            reviewed_push(receipt, root, relative, info)
            if receipt
            else pending_push(app, key, root, relative, info)
        )
        return Publication(
            key,
            version,
            text,
            target,
            root,
            libraries.identity(root),
            relative,
            parent,
            info["branch"],
            info["remote"],
            url,
            info["source"],
            None,
            None,
            pending,
        )
    merge = None
    working = None
    if install:
        require(
            not skills.git(root, "check-ignore", "--no-index", "--", "./" + relative),
            "Git ignores this file. Review the repository rules.",
        )
    else:
        require(folders.checkout(path.parent) == root, "Check the skill repository.")
        if operation == "working":
            working = working_file(root, relative, text, info["head"])
        elif operation == "merge":
            merge = prepare_merge(target, path, text, root, relative)
        else:
            require(drafts.matches(path, text), "Check the installed skill and its repository.")
    if not merge and not working:
        require(
            not skills.git(root, "ls-tree", "-z", "HEAD", "--", relative)
            and not skills.git(root, "ls-files", "-z", "--", relative),
            "This skill is already staged or tracked. Review it in Git.",
        )
        if not install:
            require(
                skills.git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", relative)
                == relative.encode() + b"\0",
                "Git ignores this file. Review the repository rules.",
            )
    return Publication(
        key,
        version,
        text,
        target,
        root,
        libraries.identity(root),
        relative,
        info["head"],
        info["branch"],
        info.get("remote", ""),
        push_url(root, info),
        info.get("source", ""),
        install,
        merge,
        working=working,
    )


def working_file(root, relative, text, head):
    path = root / relative
    with directory(path.parent) as fd:
        current, mode = skills.contents(fd)
    require(current == text, "The file changed. Review it again.")
    entry = skills.git(root, "ls-files", "--stage", "-z", "--", relative)
    tree = skills.git(root, "ls-tree", "-z", head, "--", relative)
    before = ""
    if tree:
        require(
            tree.startswith((b"100644 blob ", b"100755 blob ")),
            "Only regular files can be committed here.",
        )
        spec = head + ":" + relative
        require(int(skills.git(root, "cat-file", "-s", spec)) <= 2_000_000, "File exceeds 2 MB.")
        before = skills.git(root, "cat-file", "blob", spec).decode()
        require(before != text and "\0" not in before, "Review mode or binary changes in Git.")
        require(tree.startswith(b"100755") == bool(mode & 0o100), "Review mode changes in Git.")
    elif not entry:
        require(
            skills.git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", relative)
            == relative.encode() + b"\0",
            "This file is ignored or unavailable.",
        )
    git_mode = b"100755" if mode & 0o100 else b"100644"
    blob = skills.git(root, "hash-object", "--stdin", data=text.encode()).strip()
    staged = git_mode + b" " + blob + b" 0\t" + relative.encode() + b"\0"
    original = tree.replace(b" blob ", b" ", 1).replace(b"\t", b" 0\t", 1)
    require(entry in (original, staged), "The index has a separate edit. Review it in Git first.")
    return WorkingFile(before, mode, entry)


def commit_new(plan):
    root = plan.root
    # Build from the reviewed HEAD and exact draft bytes, never from the user's index.
    try:
        with TemporaryDirectory() as temp:
            index = Path(temp) / "index"
            skills.git(root, "read-tree", plan.head, index=index)
            blob = (
                skills.git(root, "hash-object", "-w", "--stdin", data=plan.result.encode())
                .decode()
                .strip()
            )
            existing = plan.merge or plan.working
            mode = "100755" if existing and existing.mode & 0o100 else "100644"
            entry = ("update-index", "--add", "--cacheinfo", mode, blob, plan.relative)
            skills.git(root, *entry, index=index)
            tree = skills.git(root, "write-tree", index=index).decode().strip()
            verb = "Update" if existing and existing.before else "Add"
            message = f"{verb} {Path(plan.relative).parent.name} skill"
            commit = (
                skills.git(root, "commit-tree", tree, "-p", plan.head, "-m", message)
                .decode()
                .strip()
            )
            require(
                skills.git(
                    root,
                    "diff-tree",
                    "--no-renames",
                    "--no-commit-id",
                    "-r",
                    "--name-only",
                    "-z",
                    commit,
                )
                == plan.relative.encode() + b"\0",
                "Unexpected changes in the skill commit.",
            )
    except Problem as exc:
        raise Problem(
            "Could not prepare a commit. Check your Git author and repository settings."
        ) from exc

    branch = "refs/heads/" + plan.branch
    expected_index = existing.index if existing else b""

    def unchanged():
        return (
            skills.git(root, "symbolic-ref", "-q", "HEAD", optional=True)
            == (branch + "\n").encode()
            and updates.idle(root)
            and updates.revision(root, "HEAD") == plan.head
            and libraries.identity(root) == plan.identity
            and skills.git(root, "ls-files", "--stage", "-z", "--", plan.relative) == expected_index
        )

    require(unchanged(), "Repository or skill changed. Review again.")
    if plan.install:
        drafts.create(plan.install)
    elif plan.merge:
        skills.write(plan.merge.source, plan.merge.before, plan.result, plan.merge.mode)
    require(
        unchanged()
        and drafts.matches(root / plan.relative, plan.result)
        and skills.git(root, "update-ref", "-m", message, branch, commit, plan.head, optional=True)
        is not None,
        "Could not commit. Check the working file and branch in Git.",
    )
    return commit, entry


def apply(plan, push, ssh=False):
    require(type(push) is bool and (not push or plan.url), "Review the Git destination again.")
    root = plan.root
    connection = ("-c", "core.sshCommand=ssh -o BatchMode=yes")
    require(
        type(ssh) is bool and (not ssh or (push and ssh_url(plan.url))),
        "Check the SSH destination.",
    )
    if ssh:
        # Override only this command. Keep the named remote so Git updates its tracking ref.
        destination = ssh_url(plan.url)
        connection += ("-c", f"url.{destination}.insteadOf={plan.url}")
        require(
            upstream_url(root, plan.remote, connection) == destination,
            "Git rewrote the SSH destination. Check your remote configuration.",
        )

    def remote_matches(sha):
        result = skills.git(
            root,
            *connection,
            "ls-remote",
            "--refs",
            plan.remote,
            plan.ref,
            protocols="https:ssh:file",
            optional=True,
            diagnose=True,
        )
        return result == f"{sha}\t{plan.ref}\n".encode()

    if push:
        require(
            remote_matches(plan.head),
            "Could not confirm the remote branch is current. Check access and fetch before pushing.",
        )

    if plan.pending:
        require(push, "Review the existing commit before pushing.")
        commit, entry = plan.pending.commit, None
    else:
        commit, entry = commit_new(plan)
    try:
        if entry and skills.git(root, *entry, optional=True) is None:
            return "Committed locally. Check the Git index before pushing.", commit, False
        if push:
            current = updates.status(root)
            if (
                current["head"] != commit
                or libraries.identity(root) != plan.identity
                or not updates.idle(root)
                or not drafts.matches(root / plan.relative, plan.result)
                or current["branch"] != plan.branch
                or current.get("remote") != plan.remote
                or current.get("source") != plan.ref
                or push_url(root, current, plan.head) != plan.url
                or (ssh and upstream_url(root, plan.remote, connection) != ssh_url(plan.url))
                or skills.git(
                    root,
                    *connection,
                    "push",
                    "--no-follow-tags",
                    "--recurse-submodules=no",
                    plan.remote,
                    f"{commit}:{plan.ref}",
                    protocols="https:ssh:file",
                    optional=True,
                    diagnose=True,
                )
                is None
            ):
                return (
                    "Committed locally. Push failed or the upstream changed. Check the branch and write access in Git.",
                    commit,
                    False,
                )
            if not remote_matches(commit):
                return (
                    "Committed locally. Could not verify the remote branch after pushing. Fetch to check it.",
                    commit,
                    False,
                )
    except Problem as exc:
        return f"Committed locally. Push unconfirmed. {exc}", commit, False
    except folders.UNAVAILABLE:
        return "Committed locally. Verify the index and remote status in Git.", commit, False
    if plan.pending:
        return "Pushed existing commit.", commit, True
    return ("Committed and pushed." if push else "Committed locally."), commit, push

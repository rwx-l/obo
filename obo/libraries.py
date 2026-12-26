"""Registered skill sources shared by all profiles. Registration never installs a skill."""

import os
import re
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import folders, skills
from .common import Problem, digest, directory, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS libraries(
 id TEXT PRIMARY KEY, root TEXT UNIQUE, folder TEXT, identity TEXT, kind TEXT DEFAULT 'git',
 skills_sh_repo TEXT);
"""
OCCUPIED = "Destination already exists. Register the checkout or choose another parent folder."


@dataclass(frozen=True)
class Repository:
    url: str
    provider: str
    label: str
    via: str | None = None

    @property
    def name(self):
        return self.label.split("/")[-1]


@dataclass(frozen=True)
class Clone:
    repository: Repository
    destination: Path
    ancestor: Path
    identity: os.stat_result


def plan_clone(repository, parent, state, *, create_parent):
    # Pin the nearest existing directory. Preview and cancellation never create folders.
    ancestor = parent
    if create_parent:
        require(".." not in parent.parts, "Choose an absolute repository location without '..'.")
        while not os.path.lexists(ancestor) and ancestor != ancestor.parent:
            ancestor = ancestor.parent
    parts = (parent / repository.name).relative_to(ancestor).parts
    first = folders.validate(ancestor, state, new_child=parts[0])
    destination = first.joinpath(*parts[1:])
    require(not os.path.lexists(destination), OCCUPIED)
    return Clone(repository, destination, first.parent, first.parent.stat())


def repository_input(url):
    # A listing names a repository and optionally one skill within it.
    # Resolve it locally so the actual Git destination is visible before cloning.
    if re.match(r"^(?:www\.)?(?:github\.com|gitlab\.com|skills\.sh)/", url, re.IGNORECASE):
        url = "https://" + url
    listing = re.fullmatch(
        r"https://(?:www\.)?skills\.sh/([a-z0-9][a-z0-9-]*)/([\w-][\w.-]*)(?:/[\w-][\w.-]*)?/?",
        url,
        re.ASCII | re.IGNORECASE,
    )
    if listing:
        owner, repo = listing.groups()
        require(
            owner.lower() not in {"docs", "topics", "audits", "packs", "api", "agents", "b"}
            and not repo.endswith(".git"),
            "Use a skills.sh repository or skill listing.",
        )
        label = f"{owner}/{repo}"
        return Repository(f"https://github.com/{label}.git", "github", label, "skills.sh")
    return parse_remote(url)


def parse_remote(url):
    host = r"[A-Za-z0-9][A-Za-z0-9.-]*"
    match = re.fullmatch(
        rf"(?:(?:https://|ssh://(?:git@)?)(?P<host>{host})(?::(?P<port>\d{{1,5}}))?/"
        rf"|git@(?P<ssh>{host}):)"
        r"(?P<path>[\w.-]+(?:/[\w.-]+)*)/?",
        url,
        re.ASCII,
    )
    error = "Enter an HTTPS or SSH Git URL without passwords, tokens or query parameters."
    if not match or (match["port"] and not 1 <= int(match["port"]) <= 65535):
        raise Problem(error)
    parts = match["path"].split("/")
    parts[-1] = parts[-1].removesuffix(".git")
    require(
        not {".", ".."}.intersection(parts) and parts[-1] and not parts[-1].startswith("."), error
    )
    hostname = (match["host"] or match["ssh"]).lower()
    require(
        hostname not in ("skills.sh", "www.skills.sh"),
        "Use a skills.sh repository or skill listing.",
    )
    if hostname in ("github.com", "gitlab.com", "www.github.com", "www.gitlab.com"):
        hostname = hostname.removeprefix("www.")
        require(
            len(parts) >= 2 and (len(parts) == 2 if hostname == "github.com" else "-" not in parts),
            "Enter the repository URL, without a branch or file path.",
        )
    default_port = "443" if url.startswith("https://") else "22"
    if match["port"] and match["port"] != default_port:
        hostname += ":" + match["port"]
    provider = {"github.com": "github", "gitlab.com": "gitlab"}.get(hostname, "git")
    if provider == "git":
        parts.insert(0, hostname)
    return Repository(url, provider, "/".join(parts))


def configured_remote(root, remote):
    # Read local configuration only. Never return a raw value that failed URL validation.
    try:
        value = skills.git(
            root, "config", "--local", "--get", f"remote.{remote}.url", optional=True
        )
        if value:
            return parse_remote(value.decode().removesuffix("\n"))
    except folders.UNAVAILABLE:
        pass
    return None


def clone_into(checkout, url):
    try:
        return skills.git(
            checkout,
            "-c",
            "core.sshCommand=ssh -o BatchMode=yes",
            "clone",
            "--no-recurse-submodules",
            "--",
            url,
            ".",
            optional=True,
            protocols="https:ssh",
        )
    except (OSError, subprocess.SubprocessError):
        return None


def clone(plan):
    target = plan.destination
    with directory(plan.ancestor) as anchor:
        require(os.path.samestat(os.fstat(anchor), plan.identity), "Destination folder changed.")
        parent = os.dup(anchor)
        try:
            for part in target.parent.relative_to(plan.ancestor).parts:
                try:
                    os.mkdir(part, mode=0o700, dir_fd=parent)
                except FileExistsError as exc:
                    raise Problem(
                        "Destination folder changed. Preview the checkout again."
                    ) from exc
                child = os.open(part, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
                os.close(parent)
                parent = child
            clone_checkout(parent, target, plan.repository.url)
        finally:
            os.close(parent)


def clone_checkout(parent, target, url):
    try:
        os.mkdir(target.name, mode=0o700, dir_fd=parent)
    except FileExistsError as exc:
        raise Problem(OCCUPIED) from exc
    checkout = os.open(target.name, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        result = clone_into(checkout, url)
        require(os.path.samestat(os.fstat(checkout), target.lstat()), "Checkout moved.")
        if result is None:
            # Only remove the empty directory we created. Preserve partial checkouts.
            error = "Clone failed. Check the repository URL and Git access."
            try:
                os.rmdir(target.name, dir_fd=parent)
            except OSError:
                error += f" Check the remaining files in {target} before retrying."
            raise Problem(error)
    finally:
        os.close(checkout)


def identity(root):
    # A worktree has its own Git directory even when it shares an object database.
    git_dir = Path(skills.git(root, "rev-parse", "--absolute-git-dir").decode().rstrip("\n"))
    checkout, metadata = root.stat(), git_dir.stat()
    return digest(
        [checkout.st_dev, checkout.st_ino, str(git_dir), metadata.st_dev, metadata.st_ino]
    )


def directory_identity(folder):
    with directory(folder) as fd:
        info = os.fstat(fd)
    return digest([info.st_dev, info.st_ino])


def validate(record, state):
    root, folder = Path(record["root"]), Path(record["folder"])
    require(
        folders.existing(root, state) == root
        and folders.existing(folder, state) == folder
        and folder.is_relative_to(root)
        and (
            root == folder and directory_identity(root) == record["identity"]
            if record["kind"] == "directory"
            else folders.checkout(folder) == root and identity(root) == record["identity"]
        ),
        "Source moved or was replaced. Check the folder and register it again.",
    )
    return root, folder


def candidates(folder, kind):
    if kind == "git":
        yield from skills.tracked(folder)
        return

    # A directory registration covers regular files only, never linked collections.
    pending = [Path(".")]
    visited = 0
    while pending:
        relative = pending.pop()
        visited += 1
        require(visited <= 5000, "Choose a smaller skill directory.")
        with directory(folder / relative) as fd:
            names = os.listdir(fd)
            if "SKILL.md" in names:
                yield str(relative / "SKILL.md")
                continue
            if len(relative.parts) >= 5:
                continue
            for name in sorted(names, reverse=True):
                if name.startswith(".") or name in ("node_modules", "__pycache__"):
                    continue
                if stat.S_ISDIR(os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode):
                    pending.append(relative / name)


def detect_source(folder):
    root = folders.checkout(folder)
    if root is None:
        require(not (folder / ".git").exists(), "Check the Git checkout before registering.")
        return folder, folder, "directory"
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
    return root, folder, "git"


def register(db, state, selected, skills_sh_repo=None):
    root, folder, kind = detect_source(folders.validate(selected, state))
    require(kind == "git", "Choose a Git checkout or its tracked skill folder.")
    with db:
        return insert(db, state, root, folder, kind, skills_sh_repo)


def register_directories(db, state, selected):
    folders_to_add = sorted({folders.validate(p, state) for p in selected})
    with db:
        return [insert(db, state, *detect_source(path)) for path in folders_to_add]


def register_observed(db, state, selected, expected):
    """Only the native selection supplies paths. A transcript label can only narrow the match."""
    chosen = folders.validate(selected, state)
    root, folder, kind = detect_source(chosen)
    for path in candidates(folder, kind):
        file = folder / path
        if expected not in (str(file), str(selected / file.relative_to(chosen))):
            continue
        skill = skills.read(folder, path)
        with db:
            insert(db, state, root, folder, kind)
        return skill["id"]
    raise Problem(
        "The selected source does not contain this skill. Choose its original folder. "
        "In Git, SKILL.md must be tracked."
    )


def insert(db, state, root, folder, kind, skills_sh_repo=None):
    key = digest(str(root))
    for other in db.execute("SELECT id,folder FROM libraries"):
        previous = Path(other["folder"])
        require(
            key != other["id"]
            and not folder.is_relative_to(previous)
            and not previous.is_relative_to(folder),
            "This source or an overlapping folder is already registered.",
        )
    stamp = identity(root) if kind == "git" else directory_identity(root)
    record = {"root": str(root), "folder": str(folder), "identity": stamp, "kind": kind}
    validate(record, state)
    for path in candidates(folder, kind):
        try:
            skills.read(folder, path)
            break
        except folders.UNAVAILABLE:
            continue
    else:
        qualifier = "Git-tracked " if kind == "git" else ""
        raise Problem(f"Choose a folder with at least one valid {qualifier}SKILL.md.")
    db.execute(
        "INSERT INTO libraries(id,root,folder,identity,kind,skills_sh_repo) VALUES(?,?,?,?,?,?)",
        (key, str(root), str(folder), stamp, kind, skills_sh_repo),
    )
    return key


def unregister(db, key):
    with db:
        removed = db.execute("DELETE FROM libraries WHERE id=?", (key,))
        require(removed.rowcount == 1, "Unknown library.")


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


def resolve(db, state, key):
    _, registered = index(db, state)
    for source in registered.values():
        if source.key == key:
            return source
    raise Problem("Skill no longer registered or unavailable. Check the source in Settings.")


def listing(db, state):
    for record in db.execute("SELECT * FROM libraries ORDER BY root"):
        info = {k: record[k] for k in ("id", "root", "folder", "kind", "skills_sh_repo")}
        try:
            validate(record, state)
        except folders.UNAVAILABLE:
            info["unavailable"] = True
        yield info, record


def index(db, state):
    """Expose only registered, regular skill files, never the whole checkout as a link target."""
    libraries = []
    paths = {}
    for info, record in listing(db, state):
        libraries.append(info)
        if info.get("unavailable"):
            continue
        try:
            folder = Path(record["folder"])
            for path in list(candidates(folder, record["kind"])):
                file = folder / path
                try:
                    with directory(file.parent) as parent:
                        mode = os.stat(file.name, dir_fd=parent, follow_symlinks=False).st_mode
                        require(stat.S_ISREG(mode), "Unavailable skill.")
                except folders.UNAVAILABLE:
                    info["partial"] = True
                    continue
                paths[str(file)] = Source(
                    record["id"], record["identity"], folder, path, record["kind"]
                )
        except folders.UNAVAILABLE:
            info["unavailable"] = True
    return libraries, paths

"""Preview and create a new skill without replacing any existing files."""

import json
import os
import re
import secrets
from contextlib import ExitStack, suppress
from dataclasses import dataclass
from pathlib import Path

from . import discovery, folders, guidance, inventory, libraries, links, skills
from .common import Problem, digest, directory, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS discovery_drafts(
 project TEXT, source TEXT, pattern TEXT, version TEXT, data TEXT,
 PRIMARY KEY(project,source,pattern,version));
"""
PROMPT = guidance.text("system-prompts/skill-draft.md")
FIELDS = ("skill_draft", "skill_destination", "destination_reason")


def saved(db, config, key, report):
    if not discovery.proposes_skill(report):
        return None
    row = db.execute(
        "SELECT data FROM discovery_drafts WHERE project=? AND source=? AND pattern=? AND version=?",
        (config["project"], config["source"], key, report["version"]),
    ).fetchone()
    return json.loads(row[0]) if row else None


def save(db, config, key, version, draft):
    db.execute(
        "INSERT INTO discovery_drafts VALUES(?,?,?,?,?)",
        (config["project"], config["source"], key, version, json.dumps(draft)),
    )


def upgrade(db, config):
    """Move legacy drafts with their original evidence and provenance in one transaction."""
    scope = (config["project"], config["source"])
    for key, data in db.execute(
        """SELECT pattern,data FROM discovery_assessments WHERE project=? AND source=?
           AND json_extract(data,'$.skill_draft') IS NOT NULL""",
        scope,
    ).fetchall():
        report = json.loads(data)
        draft = {k: report.pop(k) for k in FIELDS if k in report}
        draft.update({k: report[k] for k in ("citations", "created", "model") if k in report})
        save(db, config, key, report["version"], draft)
        report.pop("new_skill", None)
        report["new_asset"] = True
        db.execute(
            "UPDATE discovery_assessments SET data=? WHERE project=? AND source=? AND pattern=?",
            (json.dumps(report), *scope, key),
        )


def validate(value, refs):
    require(
        isinstance(value, dict) and discovery.valid_citations(value.get("citations"), refs),
        "Missing or invalid skill draft citations.",
    )
    if value.get("skill_draft") is None and set(value) == {"skill_draft", "citations"}:
        raise Problem("The selected examples did not support a new skill. No draft was saved.")
    require(
        set(value) == {*FIELDS, "citations"}
        and all(isinstance(value[k], str) and value[k].strip() for k in FIELDS)
        and value["skill_destination"] in ("project", "shared", "personal")
        and len(value["destination_reason"]) <= 400,
        "Invalid skill draft or destination recommendation.",
    )
    discovery.draft_name(value["skill_draft"])
    return value


@dataclass(frozen=True)
class Target:
    scope: str
    library: str
    base: Path
    folder: Path
    repo: Path | None

    def path(self, text):
        return self.folder / discovery.draft_name(text) / "SKILL.md"


@dataclass(frozen=True)
class Install:
    key: str
    version: str
    text: str
    target: Target
    base_identity: str
    parents: tuple[str | None, ...]

    @property
    def destination(self):
        return self.target.path(self.text)


def recommend(project, report):
    """Older and offline assessments may only contain the draft."""
    if report.get("skill_destination"):
        return report["skill_destination"], report["destination_reason"]
    text = report["skill_draft"].lower()
    if re.search(r"\b(my|personal|private|user-specific|local-only)\b|~/|/(?:home|users)/", text):
        return (
            "personal",
            "The draft mentions individual preferences or local resources. Keep it on your machine.",
        )
    if (
        re.search(
            r"\b(?:this|current) (?:repo(?:sitory)?|project|codebase)\b|(?:^|\s|`)(?:\./|(?:src|tests|scripts)/)|\*\*[^*\n]+ → [^*\n]+\*\*",
            text,
        )
        or re.search(rf"\b{re.escape(project.name.lower())}\b", text)
        or re.search(r"\b(?:package\.json|pyproject\.toml|cargo\.toml|makefile)\b", text)
    ):
        return (
            "project",
            "The instructions refer to this project or its files. Keep them alongside the code.",
        )
    return (
        "shared",
        "The workflow appears reusable across projects. A shared library lets you maintain one copy.",
    )


def targets(db, state, config):
    project = Path(config["project"])
    local = project / ".agents/skills"
    roots = folders.personal_roots()
    personal = roots["user"]
    yield Target("project", "", project, local, folders.checkout(project))
    yield Target("personal", "", Path.home(), personal, None)
    for info, _ in libraries.listing(db, state):
        folder = Path(info["folder"])
        if (
            info.get("unavailable")
            or folder in (project, Path.home())
            or any(folder.is_relative_to(root) for root in (local, *roots.values()))
            or os.path.lexists(folder / "SKILL.md")
            or not os.access(folder, os.W_OK)
        ):
            continue
        repo = Path(info["root"]) if info["kind"] == "git" else None
        yield Target("shared", info["id"], folder, folder, repo)


def matches(path, text):
    try:
        with directory(path.parent) as fd:
            return skills.contents(fd)[0] == text
    except inventory.ERRORS:
        return False


def additions(original, draft):
    """Offer whole Markdown paragraphs. Keep fenced examples together."""
    _, body, meta = skills.split(original)
    require(
        meta["name"] == discovery.draft_name(draft), "The library file has a different skill name."
    )
    addition = skills.split(draft)[1].replace("\r\n", "\n").strip("\n")
    existing = "\n" + body.replace("\r\n", "\n") + "\n"
    blocks = re.split(r"\n{2,}", addition)
    if len(blocks) > 100 or re.search(r"(?m)^\s*(?:```|~~~)", addition):
        blocks = [addition]
    return tuple(block for block in blocks if "\n" + block + "\n" not in existing)


def combine(original, draft, omitted=()):
    """Preserve the registered header and instructions. Add only the selected body."""
    blocks = additions(original, draft)
    require(
        isinstance(omitted, (list, tuple))
        and len(omitted) <= len(blocks)
        and all(type(i) is int and 0 <= i < len(blocks) for i in omitted)
        and len(set(omitted)) == len(omitted),
        "Invalid merge selection.",
    )
    addition = "\n\n".join(block for i, block in enumerate(blocks) if i not in omitted)
    if not addition:
        return original
    newline = "\r\n" if "\r\n" in original else "\n"
    separator = (
        ""
        if original.endswith(newline * 2)
        else newline
        if original.endswith(newline)
        else newline * 2
    )
    result = original + separator + addition.replace("\n", newline) + newline
    require(len(result.encode()) <= 2_000_000, "Combined skill exceeds 2 MB.")
    return result


def options(db, state, config, report):
    if not report or not report.get("skill_draft"):
        return None
    text = report["skill_draft"]
    scope, reason = recommend(Path(config["project"]), report)
    choices = []
    for target in targets(db, state, config):
        path = target.path(text)
        installed = matches(path, text)
        tracked = bool(
            (installed or (target.scope == "shared" and path.is_file()))
            and target.repo
            and skills.git(
                target.repo,
                "ls-files",
                "-z",
                "--",
                str(path.relative_to(target.repo)),
                optional=True,
            )
        )
        merge = False
        included = False
        if target.scope == "shared" and tracked and not installed:
            try:
                with directory(path.parent) as fd:
                    original = skills.contents(fd)[0]
                included = combine(original, text) == original
                merge = not included
            except inventory.ERRORS:
                pass
        choices.append(
            {
                "scope": target.scope,
                "library": target.library,
                "folder": str(target.folder),
                "path": str(path),
                "installed": installed or included,
                "merge": merge,
                "included": included,
                "tracked": tracked,
                "git": bool(target.repo),
            }
        )
    return {"recommended": scope, "reason": reason, "choices": choices}


def select(app, key, version, text, scope, library):
    db, state, config = app.db, app.home, app.config
    rows = discovery.groups(db, config).get(key)
    report = discovery.assessment(db, config, key)
    draft = saved(db, config, key, report)
    sources = discovery.registry(db, state)
    require(
        rows
        and report
        and isinstance(text, str)
        and text
        and draft
        and draft["skill_draft"] == text
        and report["classification"] == "Skill improvement"
        and version == report["version"] == discovery.version(rows, sources, report)
        and app.discovery_bucket(key, version, report, sources, rows)
        in ("verify", "inbox", "followup"),
        "This draft is no longer current. Refresh Discoveries before installing.",
    )
    for target in targets(db, state, config):
        if target.scope == scope and target.library == library:
            return target
    raise Problem("Choose an available skill destination.")


def preview(app, key, version, text, scope="project", library=""):
    db, state, config = app.db, app.home, app.config
    target = select(app, key, version, text, scope, library)
    return preview_target(db, state, config, key, version, text, target)


def preview_target(db, state, config, key, version, text, target):
    scope = target.scope
    folder = target.path(text).parent
    if scope == "project":
        links.check_project(target.base, folder, state)
    else:
        require(
            not state.is_relative_to(folder) and not folder.is_relative_to(state),
            "Choose a location outside private state.",
        )
        if folders.checkout(target.base):
            require(
                not skills.git(
                    target.base, "ls-files", "-z", "--", str(folder.relative_to(target.base))
                ),
                "This skill path is tracked by Git. Manage it in the repository.",
            )
    parents = []
    parent = target.base
    for name in target.folder.relative_to(target.base).parts:
        parent = parent / name
        require(
            not parent.is_symlink() and (not parent.exists() or parent.is_dir()),
            "The skill path must use regular directories.",
        )
        parents.append(libraries.directory_identity(parent) if parent.exists() else None)
    require(not os.path.lexists(folder), "A file or folder already occupies this skill’s location.")
    require(not os.path.lexists(folder.parent / "SKILL.md"), "The skills folder is itself a skill.")
    _, registered = libraries.index(db, state)
    scan = inventory.Scan(config, deployments=True, registered=registered)
    scan.folder(folder.parent, scope, trusted=scope == "personal", depth=5)
    require(
        not any(doc["name"] == folder.name for doc in scan.docs.values()),
        "A skill with this name already exists here. Check Deployments.",
    )
    return Install(
        key, version, text, target, libraries.directory_identity(target.base), tuple(parents)
    )


def create(plan):
    """Walk the previewed directories by descriptor and publish one complete file."""
    folder = plan.destination.parent
    base = plan.target.base
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    with directory(base) as root, ExitStack() as opened:
        info = os.fstat(root)
        require(digest([info.st_dev, info.st_ino]) == plan.base_identity, "Destination changed.")
        parent = root
        for name, expected in zip(
            plan.target.folder.relative_to(base).parts, plan.parents, strict=True
        ):
            if expected is None:
                os.mkdir(name, 0o700, dir_fd=parent)
                os.fsync(parent)
            parent = os.open(name, flags, dir_fd=parent)
            opened.callback(os.close, parent)
            info = os.fstat(parent)
            if expected is not None:
                require(digest([info.st_dev, info.st_ino]) == expected, "Skill directory changed.")

        # Write first so an interrupted write never exposes a partial SKILL.md.
        temp = ".obo-" + secrets.token_hex(16)
        out = os.open(
            temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent
        )
        try:
            with os.fdopen(out, "wb") as stream:
                stream.write(plan.text.encode())
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.mkdir(folder.name, 0o700, dir_fd=parent)
            except FileExistsError as exc:
                raise Problem("The skill destination is occupied. No files were replaced.") from exc
            try:
                fd = os.open(folder.name, flags, dir_fd=parent)
                opened.callback(os.close, fd)
                os.link(temp, "SKILL.md", src_dir_fd=parent, dst_dir_fd=fd, follow_symlinks=False)
                os.fsync(fd)
            except OSError:
                # Only an empty folder can be removed. Never remove a competing file.
                with suppress(OSError):
                    os.rmdir(folder.name, dir_fd=parent)
                raise
        finally:
            os.unlink(temp, dir_fd=parent)
        os.fsync(parent)
    require(
        matches(plan.destination, plan.text),
        "Could not verify installation. Check the destination folder.",
    )

"""Preview and create a new skill without replacing any existing files."""

import json
import os
import secrets
from contextlib import ExitStack, suppress
from dataclasses import dataclass
from pathlib import Path

from . import discovery, folders, guidance, inventory, libraries, skills
from .common import Problem, digest, directory, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS discovery_drafts(
 project TEXT, source TEXT, pattern TEXT, version TEXT, data TEXT,
 PRIMARY KEY(project,source,pattern,version));
"""
PROMPT = guidance.text("system-prompts/skill-draft.md")
FIELDS = ("skill_draft",)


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
        report.pop("skill_destination", None)
        report.pop("destination_reason", None)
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
        and all(isinstance(value[k], str) and value[k].strip() for k in FIELDS),
        "Invalid skill draft.",
    )
    discovery.draft_name(value["skill_draft"])
    return value


@dataclass(frozen=True)
class Install:
    key: str
    version: str
    text: str
    destination: Path
    base_identity: str


def destination(state, text):
    return state / "skills" / discovery.draft_name(text) / "SKILL.md"


def matches(path, text):
    try:
        with directory(path.parent) as fd:
            return skills.contents(fd)[0] == text
    except inventory.ERRORS:
        return False


def preview(app, key, version, text):
    db, state, config = app.db, app.home, app.config
    rows = discovery.groups(db, config).get(key)
    report = discovery.assessment(db, config, key)
    draft = saved(db, config, key, report)
    require(
        rows
        and report
        and isinstance(text, str)
        and text
        and draft
        and draft["skill_draft"] == text
        and report["classification"] == "Skill improvement"
        and version == report["version"] == discovery.version(rows, report)
        and app.discovery_bucket(key, version, report, rows) in ("verify", "inbox", "followup"),
        "This draft is no longer current. Refresh Discoveries before saving.",
    )
    path = destination(state, text)
    root = path.parent.parent
    try:
        identity = libraries.directory_identity(root)
    except OSError as exc:
        raise Problem("The Library folder changed. Check the destination.") from exc
    require(
        not os.path.lexists(path.parent), "A file or folder already occupies this skill’s location."
    )
    for source in libraries.index(state).values():
        try:
            name = skills.skill(source)["name"]
        except folders.UNAVAILABLE:
            continue
        require(name != path.parent.name, "A skill with this name already exists in the Library.")
    return Install(key, version, text, path, identity)


def create(plan):
    """Walk the previewed directories by descriptor and publish one complete file."""
    folder = plan.destination.parent
    base = folder.parent
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    with directory(base) as root, ExitStack() as opened:
        info = os.fstat(root)
        require(digest([info.st_dev, info.st_ino]) == plan.base_identity, "Destination changed.")
        parent = root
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

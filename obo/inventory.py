"""Local Codex inventory. Only the explicitly selected Git folder supplies review targets."""

import copy
import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

from . import folders, libraries, signals, skills
from .common import Problem, digest, directory, open_regular, require
from .history import in_scope

SCHEMA = """
CREATE TABLE IF NOT EXISTS manifests(id TEXT PRIMARY KEY, data TEXT);
CREATE TABLE IF NOT EXISTS observations(
 project TEXT, source TEXT, path TEXT, session TEXT, cwd TEXT, stamp TEXT, manifest TEXT,
 PRIMARY KEY(project,source,path,session,cwd));
CREATE TABLE IF NOT EXISTS assessments(
 project TEXT, ref TEXT, item TEXT, judgement TEXT, PRIMARY KEY(project, ref, item));
"""
ERRORS = (OSError, UnicodeError, Problem, RuntimeError, subprocess.SubprocessError)
JUDGEMENTS = ("Unknown", "Followed", "Violated", "Conflicting", "Irrelevant")


def read_text(path):
    with directory(path.parent) as fd, open_regular(fd, path.name) as stream:
        raw = stream.read(2_000_001)
    require(len(raw) <= 2_000_000 and b"\x00" not in raw, "Invalid instruction file.")
    return raw.decode()


def locations(config, cwd):
    roots = [config["project"], *config["worktrees"]]
    require(in_scope(cwd, roots), "Working directory no longer belongs to this project.")
    current = Path(cwd).resolve()
    root = max((Path(p) for p in roots if current.is_relative_to(p)), key=lambda p: len(p.parts))
    yield "Project", root
    for part in current.relative_to(root).parts:
        root = root / part
        yield "Directory", root


class Documents:
    def __init__(self, tokens=None, deployments=False):
        self.tokens = tokens
        self.deployments = deployments
        self.docs: dict[str, dict[str, Any]] = {}
        self.repos: dict[Path, dict[str, str]] = {}
        self.warnings: list[str] = []
        self.primary: Path | None = None

    def provenance(self, folder):
        for root in (folder, *folder.parents):
            if root in self.repos:
                return self.repos[root]
            if (root / ".git").exists():
                result = {"repository": str(root), "commit": ""}
                try:
                    head = skills.git(root, "rev-parse", "--verify", "HEAD", optional=True)
                    result["commit"] = head.decode().strip() if head else ""
                except ERRORS:
                    pass
                self.repos[root] = result
                return result
        return {}

    def add(self, path, scope, tracked="", alias=None):
        # Keep same-name files distinct. Collapse only identical resolved locations.
        absolute = str(path)
        if absolute in self.docs:
            doc = self.docs[absolute]
            if scope not in doc["scopes"]:
                doc["scopes"].append(scope)
            if alias and str(alias) != absolute and str(alias) not in doc["aliases"]:
                doc["aliases"].append(str(alias))
            return
        try:
            text = read_text(path)
            skill = path.name == "SKILL.md"
            if not skill and not text.strip():
                return
            if skill:
                _, body, meta = skills.split(text)
                name, description = meta["name"], meta["description"]
                name.encode()
                description.encode()
            else:
                body, name, description = text, path.name, "Directory instructions"
            doc = {
                "id": digest([str(self.primary), tracked]) if tracked else digest(absolute),
                "name": name,
                "kind": "Skill" if skill else "Instructions",
                "absolute": absolute,
                "scopes": [scope],
                "sha256": digest(text.encode()),
                "aliases": [str(alias)] if alias and str(alias) != absolute else [],
                "path": tracked or absolute,
                "tracked": bool(tracked),
                **self.provenance(path.parent),
            }
            commit = doc.get("commit")
            if self.deployments and isinstance(commit, str) and commit:
                # Match the checkout's Git object format and the exact bytes scanned.
                raw = text.encode()
                algorithm = "sha256" if len(commit) == 64 else "sha1"
                doc["blob"] = hashlib.new(
                    algorithm, b"blob %d\0" % len(raw) + raw, usedforsecurity=False
                ).hexdigest()
            if self.tokens is not None:
                doc.update(
                    description=description, **skills.rank(name, description, body, self.tokens)
                )
            self.docs[absolute] = doc
        except ERRORS:
            self.warnings.append(absolute)


class Scan(Documents):
    def __init__(self, config, state, tokens=None, *, deployments=False, registered=()):
        self.config = config
        super().__init__(tokens, deployments)
        self.registered = registered
        self.primary = Path(config["skills"]) if config.get("skills") else None
        self.approved = [
            Path(config["project"]),
            *map(Path, config["worktrees"]),
            *map(Path, config.get("extra", [])),
        ]
        if self.primary:
            self.approved.append(self.primary)
            try:
                for rel in skills.tracked(self.primary):
                    scope = "Review folder" if deployments else config["scope"].title()
                    self.add(self.primary / rel, scope, rel)
            except ERRORS:
                self.warnings.append(str(self.primary))
        if config.get("personal"):
            roots = folders.detected_roots(state)
            for key, value in config.get("roots", {}).items():
                path = Path(value)
                if folders.existing(path, state) == path:
                    roots[key] = path
                else:
                    roots.pop(key, None)
                    self.warnings.append(value)
            if "global" in roots and not deployments:
                self.instructions(roots["global"], "Global")
            for key in ("user", "legacy"):
                if key in roots:
                    self.folder(roots[key], "User", trusted=True)
            if "system" in roots:
                self.folder(roots["system"], "System")
            if "admin" in roots:
                self.folder(roots["admin"], "Admin")
            if "plugins" in roots:
                self.folder(roots["plugins"], "Plugin cache", depth=7)
        for folder in config.get("extra", []):
            self.folder(Path(folder), "Additional", depth=5)

    def instructions(self, folder, scope):
        for name in ("AGENTS.override.md", "AGENTS.md"):
            path = folder / name
            if path.exists() or path.is_symlink():
                self.add(path, scope)
                if str(path) in self.docs:
                    break

    def approved_link(self, path):
        return str(path / "SKILL.md") in self.registered or any(
            path.is_relative_to(p) for p in self.approved
        )

    def folder(self, folder, scope, trusted=False, depth=3):
        # Only user-owned installation roots may introduce external skill symlinks.
        try:
            if not folder.exists():
                if folder.is_symlink():
                    self.warnings.append(str(folder))
                return
            root = folder.resolve(strict=True)
            if root != folder and not (trusted or self.approved_link(root)):
                self.warnings.append(str(folder))
                return
            stack = [(root, folder, 0)]
            visited = set()
            while stack:
                here, alias, level = stack.pop()
                if here in visited or len(visited) >= 5000:
                    self.warnings.append(str(alias))
                    continue
                visited.add(here)
                if (here / "SKILL.md").exists():
                    self.add(here / "SKILL.md", scope, alias=alias / "SKILL.md")
                    continue
                if level >= depth:
                    continue
                for child in sorted(here.iterdir(), reverse=True):
                    if child.name.startswith(".") or child.name in ("node_modules", "__pycache__"):
                        continue
                    if child.is_symlink():
                        try:
                            dest = child.resolve(strict=True)
                            if not (trusted or self.approved_link(dest)):
                                self.warnings.append(str(child))
                            elif (dest / "SKILL.md").is_file():
                                self.add(
                                    dest / "SKILL.md", scope, alias=alias / child.name / "SKILL.md"
                                )
                        except ERRORS:
                            self.warnings.append(str(child))
                    elif child.is_dir():
                        stack.append((child, alias / child.name, level + 1))
        except ERRORS:
            self.warnings.append(str(folder))

    def include(self, cwd):
        for scope, folder in locations(self.config, cwd):
            self.instructions(folder, scope)
            self.folder(folder / ".agents/skills", scope)
        return self


def observe(db, config, stamp, state):
    """One immutable first observation per session and cwd. Share identical manifests."""
    pending = db.execute(
        """SELECT DISTINCT s.path,s.session,e.cwd FROM sources s
           JOIN instruction_events e ON e.path=s.path
           LEFT JOIN observations o ON o.project=? AND o.source=? AND o.path=s.path
             AND o.session=s.session AND o.cwd=e.cwd
           WHERE s.reason='' AND s.family!='' AND e.cwd IS NOT NULL AND o.manifest IS NULL""",
        (config["project"], config["source"]),
    ).fetchall()
    if not pending:
        return
    _, registered = libraries.index(db, state)
    common = Scan(config, state, registered=registered)
    versions = {}
    for path, session, cwd in pending:
        if cwd not in versions:
            try:
                scan = copy.deepcopy(common).include(cwd)
            except ERRORS:
                continue
            manifest = {"docs": scan.docs, "warnings": scan.warnings}
            versions[cwd] = digest(manifest)
            db.execute(
                "INSERT OR IGNORE INTO manifests VALUES(?,?)", (versions[cwd], json.dumps(manifest))
            )
        db.execute(
            "INSERT INTO observations VALUES(?,?,?,?,?,?,?)",
            (config["project"], config["source"], path, session, cwd, stamp, versions[cwd]),
        )


def forget(db, project):
    for table in ("assessments", "observations"):
        db.execute(f"DELETE FROM {table} WHERE project=?", (project,))
    db.execute("DELETE FROM manifests WHERE id NOT IN (SELECT manifest FROM observations)")


def previous(db, config, turn, cwd):
    row = db.execute(
        """SELECT stamp,data FROM observations JOIN manifests ON manifest=id
           WHERE project=? AND source=? AND path=? AND session=? AND cwd=?""",
        (config["project"], config["source"], turn["path"], turn["session"], cwd),
    ).fetchone()
    if not row:
        return "", {"docs": {}, "warnings": []}
    return row[0], json.loads(row[1])


def stable_aliases(prior, path, aliases):
    return set(prior.get(path, {}).get("aliases", [])) & set(aliases)


def verified_aliases(db, config, turn, cwd, path):
    _, snapshot = previous(db, config, turn, cwd)
    aliases = set()
    # Only resolve local aliases discovered during the trusted scan.
    for alias in snapshot["docs"].get(path, {}).get("aliases", []):
        try:
            if str(Path(alias).resolve(strict=True)) == path:
                aliases.add(alias)
        except ERRORS:
            continue
    return aliases


def usage(db, config, turns, path):
    """Only send per-turn signals for the selected target. Keep other sources local."""
    result = {}
    for turn in turns:
        trace = signals.trace(db, turn)
        aliases = verified_aliases(db, config, turn, trace["cwd"], path)
        hits = []
        for event in trace["events"]:
            entry = {"event": event["event"], "line": event["line"]}
            if event["path"] == path:
                hits.append(entry)
            elif event["path"] in aliases:
                hits.append({**entry, "via_alias": True})
        result[turn["ref"]] = hits or "Unknown"
    return result


def annotate_examples(db, config, state, examples):
    """Match only current, in-scope skill files for each recorded working directory."""
    _, registered = libraries.index(db, state)
    common = Scan(config, state, registered=registered)
    directories = {}
    for example in examples:
        trace = signals.trace(db, example["reply"])
        cwd = trace["cwd"]
        if cwd not in directories:
            try:
                directories[cwd] = copy.deepcopy(common).include(cwd).docs
            except ERRORS:
                directories[cwd] = {}
        example["skills"] = task_skills(db, config, example, trace, directories[cwd])


def task_skills(db, config, example, trace, sources):
    reply, start = example["reply"], example["request"]["line"]
    _, snapshot = previous(db, config, reply, trace["cwd"])
    paths = {path: doc for path, doc in sources.items() if doc["kind"] == "Skill"}
    links = {
        alias: doc
        for path, doc in paths.items()
        for alias in stable_aliases(snapshot["docs"], path, doc["aliases"])
    }
    seen = {}
    for event in trace["events"]:
        if event["line"] <= start or event["event"] not in ("File read", "Skill block"):
            continue
        location = event["path"]
        source = paths.get(location) or links.get(location)
        if source:
            seen[source["id"]] = {
                "id": source["id"],
                "name": source["name"],
                "tracked": source["tracked"],
                "event": event["event"],
                "line": event["line"],
                **({"via_alias": True} if location not in paths else {}),
            }
    return list(seen.values())


def related_turns(db, config, source, cancelled):
    """Match only the first Codex response after each recorded exposure."""
    path = source["absolute"]
    paths = [path, *source["aliases"]]
    sessions = db.execute(
        """SELECT path, lines AS line FROM sources WHERE path IN (
               SELECT path FROM instruction_events
               WHERE json_extract(data,'$.path') IN (SELECT value FROM json_each(?))
                 AND json_extract(data,'$.event') IS NOT 'Listed')""",
        (json.dumps(paths),),
    )
    matches = {}
    for session in sessions:
        if cancelled.is_set():
            break
        # Replay tool calls and their results in order, once per candidate session.
        trace = signals.trace(db, session)
        aliases = {}
        for event in trace["events"]:
            if event["event"] not in ("File read", "Skill block") or event["path"] not in paths:
                continue
            reply = db.execute(
                """SELECT * FROM turns WHERE path=? AND role='assistant' AND line>?
                   ORDER BY line LIMIT 1""",
                (session["path"], event["line"]),
            ).fetchone()
            if reply is None:
                continue
            signal = {"event": event["event"], "line": event["line"]}
            if event["path"] != path:
                # Require the same historical and current link checks as review.
                cwd = db.execute(
                    """SELECT cwd FROM instruction_events WHERE path=? AND line<=?
                       AND cwd IS NOT NULL ORDER BY line DESC LIMIT 1""",
                    (reply["path"], reply["line"]),
                ).fetchone()[0]
                if cwd not in aliases:
                    aliases[cwd] = verified_aliases(db, config, reply, cwd, path)
                if event["path"] not in aliases[cwd]:
                    continue
                signal["via_alias"] = True
            matches[reply["id"]] = signal
    return matches


def catalog(db, config, evidence, turn, state):
    tokens = skills.terms(" ".join(t["text"] for t in evidence))
    trace = signals.trace(db, turn) if turn else None
    cwd = trace["cwd"] if trace else config["project"]
    _, registered = libraries.index(db, state)
    scan = Scan(config, state, tokens, registered=registered).include(cwd)
    docs = scan.docs
    context = None
    annotations = {}
    prior = {}
    observed = ""
    if trace and turn:
        observed, snapshot = previous(db, config, turn, cwd)
        prior = snapshot["docs"]
        annotations = dict(
            db.execute(
                "SELECT item,judgement FROM assessments WHERE project=? AND ref=?",
                (config["project"], turn["ref"]),
            )
        )
        events = trace.pop("events")
        context = {
            **trace,
            "observed": observed,
            "ref": turn["ref"],
            "session": turn["session"],
            "line": turn["line"],
            "path": turn["path"],
            "stamp": turn["stamp"],
            "excerpt": turn["text"][:320] + ("…" if len(turn["text"]) > 320 else ""),
            "partial": bool(snapshot["warnings"]),
        }
        for path, doc in prior.items():
            if path not in docs:
                docs[path] = {**doc, "tracked": False, "missing": True}
        # Match an alias only when the first and current scans agree. A renamed
        # checkout must never inherit an unrelated file's transcript evidence.
        aliases = {
            alias: path
            for path, doc in docs.items()
            if not doc.get("missing")
            for alias in stable_aliases(prior, path, doc["aliases"])
        }
        for event in events:
            path = event["path"]
            key = path if path in docs else aliases.get(path, path)
            if key not in docs:
                docs[key] = {
                    "absolute": path,
                    "id": digest(path),
                    "name": Path(path).parent.name
                    if path.endswith("/SKILL.md")
                    else Path(path).name,
                    "kind": "Skill" if path.endswith("/SKILL.md") else "Instructions",
                    "path": path,
                    "scopes": ["Transcript"],
                    "tracked": False,
                    "aliases": [],
                    "missing": True,
                }
            docs[key].setdefault("events", []).append(event)
    names = Counter(doc["name"] for doc in docs.values() if doc["kind"] == "Skill")
    for path, doc in docs.items():
        if doc.get("missing"):
            doc.update(
                score=0, matched=[], passage="", description="No current file in this inventory"
            )
        doc["duplicate"] = names[doc["name"]] > 1
        doc["assessment"] = annotations.get(doc["id"], "Unknown")
        if path in prior:
            doc["previous"] = prior[path]
        elif observed and not doc.get("missing"):
            doc["new"] = True
    ranked = sorted(
        docs.values(), key=lambda x: (-x["score"], not x["tracked"], x["name"], x["absolute"])
    )
    return {"skills": ranked, "warnings": scan.warnings, "context": context}

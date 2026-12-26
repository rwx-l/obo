"""Single-user state and review transitions. No browser-supplied filesystem paths."""

import fcntl
import json
import os
import secrets
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import (
    codex,
    deployments,
    discovery,
    discussion,
    folders,
    inventory,
    libraries,
    links,
    model,
    skills,
    updates,
)
from .common import Problem, digest, require
from .history import History

DB = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS reviews(id TEXT PRIMARY KEY, project TEXT, data TEXT);
"""
OUTCOMES = ("untested", "worked", "recurred", "inconclusive")
INTENTS = ("standing", "exception", "uncertain")


def binding(review):
    keys = ("target", "intent", "refs", "contrary", "skill", "path", "before", "after", "mode")
    return digest({key: review[key] for key in keys})


def target(config):
    return {k: config[k] for k in ("project", "source", "worktrees")}


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def describe_source(entry):
    root = Path(entry["root"])
    result = {**entry, "label": root.name, "provider": entry["kind"]}
    listed = result.pop("skills_sh_repo", None)
    if entry["kind"] == "git" and not entry.get("unavailable"):
        try:
            result.update(updates.status(root))
            remote = libraries.configured_remote(root, result.get("remote", "origin"))
            if remote:
                result.update(vars(remote))
                if remote.provider == "github" and remote.label == listed:
                    result["via"] = "skills.sh"
        except folders.UNAVAILABLE:
            result["unavailable"] = True
    return result


def state_directory(path):
    require(
        path.is_absolute()
        and path.resolve() == path
        and not any((p / ".git").exists() for p in (path, *path.parents)),
        "Choose a private XDG state directory outside Git checkouts.",
    )
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(path.stat().st_uid == os.getuid() and not path.is_symlink(), "Unsafe state directory.")
    path.chmod(0o700)
    return path


class App:
    def __init__(self, home, sender=model.send):
        self.home = state_directory(home)
        self.guard = (home / "lock").open("a")
        try:
            fcntl.flock(self.guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            self.guard.close()
            raise Problem("Obo is already open.") from exc
        self.db = sqlite3.connect(home / "private.sqlite", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(
            DB + discussion.SCHEMA + inventory.SCHEMA + links.SCHEMA + libraries.SCHEMA
        )
        columns = {row["name"] for row in self.db.execute("PRAGMA table_info(libraries)")}
        if "kind" not in columns:
            self.db.execute("ALTER TABLE libraries ADD COLUMN kind TEXT DEFAULT 'git'")
        if "skills_sh_repo" not in columns:
            self.db.execute("ALTER TABLE libraries ADD COLUMN skills_sh_repo TEXT")
        self.db.execute("PRAGMA secure_delete=ON")
        self.history = History(self.db)
        self.config = self.setting("active", {})
        self.profiles = self.setting("projects", {})
        # Legacy project choices never implicitly register a writable source.
        for profile in [self.config, *self.profiles.values()]:
            if previous := profile.pop("skills", ""):
                profile["previous_folder"] = previous
            for key in ("scope", "personal", "roots", "extra"):
                profile.pop(key, None)
        self.draft: dict[str, Any] = dict(self.config)
        self.previewed: tuple[str, dict[str, Any], dict[str, str], dict[str, Any], bool] | None = (
            None
        )
        self.link_plan: tuple[str, dict[str, str]] | None = None
        self.clone_plan: tuple[str, libraries.Clone] | None = None
        self.active_scan: tuple[str, str, int] | None = None
        self.stop_scan = threading.Event()
        self.scan_plan: discovery.Plan | None = None
        self.discussion_plan: discussion.Plan | None = None
        self.discovery_plan: tuple[str, str, list[str], str, bool] | None = None
        self.update_plan: tuple[str, dict[str, Any]] | None = None
        self.report = None
        self.sender = sender
        self.cancel = threading.Event()
        self.progress = {"scanned": 0}
        self.recover()

    def close(self):
        self.db.close()
        self.guard.close()

    def setting(self, key, default):
        row = self.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def info(self):
        return {
            "config": self.config,
            "profiles": list(self.profiles),
            "report": self.report,
            "needs_setup": bool(self.missing_folders(self.config)),
        }

    def missing_folders(self, config):
        return [
            key
            for key in ("project", "source")
            if config.get(key)
            and folders.existing(Path(config[key]), self.home) != Path(config[key])
        ]

    def draft_view(self, defaults=None):
        if defaults is None:
            defaults = folders.suggestions(self.home)
        return {
            **self.draft,
            "defaults": defaults,
            "history_hint": str(folders.codex_home() / "sessions"),
            "repository_parent": str(folders.repository_parent()),
            "missing": self.missing_folders(self.draft),
        }

    def start_project(self, project):
        defaults = folders.suggestions(self.home)
        if project in self.profiles:
            self.draft = dict(self.profiles[project])
        else:
            self.draft = defaults.copy()
            if project:
                self.draft["project"] = project
        return self.draft_view(defaults)

    @staticmethod
    def codex_status():
        return codex.status()

    def choose(self, kind, path):
        # Called only with the native folder chooser result.
        require(
            kind in ("project", "source", "worktree"),
            "Unknown folder type.",
        )
        resolved = folders.validate(path, self.home)
        if kind == "worktree":
            self.draft["worktrees"] = sorted({*self.draft.get("worktrees", []), str(resolved)})
        elif kind == "project":
            if str(resolved) != self.draft.get(kind):
                return self.start_project(str(resolved))
        else:
            self.draft[kind] = str(resolved)
        return self.draft_view()

    def settings(self, reset_worktrees=False):
        if reset_worktrees:
            self.draft["worktrees"] = []
        elif self.config:
            self.draft = dict(self.config)
        else:
            project = folders.launch_project(self.home)
            return self.start_project(str(project) if project else "")
        return self.draft_view()

    def restore_folder(self, kind):
        require(kind == "source", "Unknown folder type.")
        defaults = folders.suggestions(self.home)
        require(kind in defaults, "No readable default found. Choose a folder.")
        self.draft[kind] = defaults[kind]
        return self.draft_view(defaults)

    def configure(self, connection):
        cfg = dict(self.draft)
        require(
            all(cfg.get(k) for k in ("project", "source")), "Choose a project and history folder."
        )
        require(
            not self.missing_folders(cfg),
            "A selected folder is unavailable or moved. Choose it again.",
        )
        cfg.update(
            connection=model.validate(connection),
            worktrees=cfg.get("worktrees", []),
        )
        for worktree in cfg["worktrees"]:
            skills.worktree(Path(cfg["project"]), Path(worktree))
        return self.activate(cfg)

    def switch(self, project):
        require(project in self.profiles, "Unknown project.")
        if self.missing_folders(self.profiles[project]):
            return {"draft": self.start_project(project)}
        return self.activate(self.profiles[project])

    def activate(self, cfg):
        profiles = {**self.profiles, cfg["project"]: cfg}
        with self.db:
            if not self.config or target(self.config) != target(cfg):
                self.history.clear()
            self.db.executemany(
                "INSERT OR REPLACE INTO settings VALUES(?,?)",
                [("active", json.dumps(cfg)), ("projects", json.dumps(profiles))],
            )
        self.link_plan = None
        self.clone_plan = None
        self.update_plan = None
        self.config = cfg
        self.profiles = profiles
        self.draft = dict(cfg)
        self.discard()
        self.recover()
        return self.refresh()

    def refresh(self, rebuild=False):
        require(self.config, "Choose a project first.")
        with self.db:
            self.report = self.history.refresh(self.config, rebuild)
            inventory.observe(self.db, self.config, now(), self.home)
        return self.info()

    def scan_batch(self, offset=0):
        require(type(offset) is int and offset >= 0, "Choose a valid page.")
        rows, refs, scanned, candidates = discovery.pending(self.db, self.config, offset)
        return {
            "pending": len(refs),
            "refs": refs,
            "candidates": candidates,
            "runs": discovery.runs(self.db, self.config),
            "scanned": scanned,
            "size": discovery.BATCH,
            "items": [
                {
                    "ref": row["ref"],
                    "stamp": row["stamp"],
                    "session": row["session"],
                    "text": discovery.excerpt(
                        self.history.resolve(self.config, row["ref"])["text"], 180
                    ),
                }
                for row in rows
            ],
        }

    def scan_scope(self):
        return digest([target(self.config), self.config["connection"]])

    def preview_scan(self, refs, include_previous=True, all_pending=False):
        self.discard()
        require(
            isinstance(refs, list)
            and refs
            and all(isinstance(ref, str) for ref in refs)
            and len(set(refs)) == len(refs)
            and type(include_previous) is bool
            and type(all_pending) is bool,
            "Select distinct pending exchanges.",
        )
        self.refresh()
        # Only an explicit all-pending selection can expand, and only before preview.
        selection = self.scan_batch() if all_pending else None
        if selection:
            require(selection["pending"], "No exchanges pending. Refresh Discoveries.")
        self.scan_plan, preview = discovery.preview(
            self.db,
            self.config,
            self.history,
            selection["refs"] if selection else refs,
            include_previous,
            secrets.token_hex(24),
            self.scan_scope(),
            discovery.registry(self.db, self.home),
        )
        if selection and set(selection["refs"]) != set(refs):
            preview["selection"] = selection
        return preview

    def analyse_scan(self, token):
        plan, self.scan_plan = self.scan_plan, None
        if plan is None or plan.token != token:
            raise Problem("Preview expired. Review the request again.")
        total = sum(len(part.refs) for part in plan.parts)
        run = discovery.start_run(self.db, self.config, now(), total)
        completed = 0
        found = {}
        self.stop_scan.clear()
        try:
            for part in plan.parts:
                self.active_scan = (token, "checking", completed)
                if self.stop_scan.is_set():
                    break
                self.refresh()
                require(self.scan_scope() == plan.scope, "Settings changed. Preview again.")
                sources = discovery.registry(self.db, self.home)
                data, context, rows, matches = discovery.prepare_part(
                    self.db, self.config, self.history, part, {**found, **plan.previous}, sources
                )
                if self.stop_scan.is_set():
                    break
                self.active_scan = (token, "waiting", completed)
                result = self.sender(self.config["connection"], data)
                self.active_scan = (token, "saving", completed)
                saved = completed + len(rows)
                with self.db:
                    labels = discovery.save_scan(
                        self.db, self.config, context, rows, matches, result, now(), sources
                    )
                    combined = {**labels, **found}
                    discovery.update_run(
                        self.db,
                        run,
                        "complete" if saved == total else "running",
                        saved,
                        len(combined),
                    )
                completed, found = saved, combined
            if completed < total:
                with self.db:
                    discovery.update_run(self.db, run, "stopped", completed, len(found))
        except Exception as exc:
            reason = str(exc) if isinstance(exc, Problem) else "Scan failed. Refresh and try again."
            with self.db:
                discovery.update_run(self.db, run, "failed", completed, len(found), reason)
            if not isinstance(exc, Problem):
                raise Problem(reason) from exc
            raise
        finally:
            self.active_scan = None

    def discoveries(self):
        return discovery.cards(self.db, self.config, discovery.registry(self.db, self.home))

    def _exchange(self, row):
        request, reply, correction = self.evidence([row["question"], row["answer"], row["ref"]])
        example = {"request": request, "reply": reply, "correction": correction}
        discovery.highlight(example, row["title"])
        return example

    def discovery_citation(self, key, ref):
        report = discovery.assessment(self.db, self.config, key)
        require(report and ref in report["citations"], "Choose a cited exchange.")
        row = self.db.execute(
            """SELECT * FROM discovery_scans
               WHERE project=? AND source=? AND pattern=? AND ref=?""",
            (self.config["project"], self.config["source"], key, ref),
        ).fetchone()
        require(row, "Citation unavailable. Refresh Discoveries.")
        return self._exchange(row)

    def discovery(self, key):
        rows = discovery.groups(self.db, self.config).get(key)
        require(rows, "This pattern is no longer present. Refresh discoveries.")
        examples = [self._exchange(row) for row in rows[:8]]
        observed = inventory.annotate_examples(self.db, self.config, self.home, examples)
        tokens = skills.terms(rows[0]["title"])
        for example in examples:
            for role in ("request", "reply", "correction"):
                turn = example[role]
                tokens.update(skills.terms(turn.get("excerpt", turn["text"])))
        instructions = {}
        for skill_id, source in observed.items():
            try:
                text = skills.read(source.folder, source.path)["text"]
                instructions[skill_id] = discovery.instruction(text, tokens)
            except inventory.ERRORS:
                continue
        _, diagnosis = discovery.feedback(self.db, self.config, key)
        sources = discovery.registry(self.db, self.home)
        return {
            "id": key,
            "examples": examples,
            "instructions": instructions,
            "assessment": discovery.assessment(self.db, self.config, key),
            "diagnosis": diagnosis,
            "sources": sources,
            "registration": discovery.REGISTRATION,
            "version": discovery.version(rows, sources),
        }

    def dismiss_discovery(self, key, dismissed):
        require(
            type(dismissed) is bool and key in discovery.groups(self.db, self.config),
            "Unknown discovery.",
        )
        self.discard()
        with self.db:
            self.db.execute(
                """INSERT INTO discovery_feedback(project,source,pattern,dismissed) VALUES(?,?,?,?)
                   ON CONFLICT(project,source,pattern) DO UPDATE SET dismissed=excluded.dismissed""",
                (self.config["project"], self.config["source"], key, dismissed),
            )

    def resolve_discovery(self, key, version, resolved, registration=None):
        require(type(resolved) is bool, "Choose a resolution.")
        sources = discovery.registry(self.db, self.home)
        rows = discovery.groups(self.db, self.config).get(key)
        require(
            rows and version == discovery.version(rows, sources),
            "Evidence changed. Refresh Discoveries.",
        )
        if registration is not None:
            require(
                resolved
                and isinstance(registration, str)
                and discovery.registered(sources, registration),
                "Choose one available registered source.",
            )
            # Check this source live. Unrelated registrations cannot reopen it.
            version = discovery.version(rows, [])
        self.discard()
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO discovery_decisions VALUES(?,?,?,?,?,?)",
                (
                    self.config["project"],
                    self.config["source"],
                    key,
                    version,
                    resolved,
                    registration,
                ),
            )

    def discussion(self, key, refs):
        self.discard()
        require(isinstance(refs, list) and 0 < len(refs) <= 8, "Choose one to eight examples.")
        detail = self.discovery(key)
        return self.prepare_discussion(
            key, refs, discussion.evidence(detail, refs), detail["sources"]
        )

    def prepare_discussion(self, key, refs, context, sources):
        state, signature, _ = discussion.prepare(self.db, self.config, key, context, sources)
        token = secrets.token_hex(24)
        self.discussion_plan = discussion.Plan(
            token, key, list(refs), signature, state["context"], sources
        )
        return {**state, "token": token, "sources": sources}

    def preview_discussion(self, token, question):
        plan = self.discussion_plan
        if plan is None or plan.token != token:
            raise Problem("Discussion expired. Reopen it to review the context.")
        require(isinstance(question, str) and len(question) <= 8000, "Invalid message.")
        return discussion.payload(plan.context, plan.sources, question.strip())

    def send_discussion(self, token, question):
        plan, self.discussion_plan = self.discussion_plan, None
        if plan is None or plan.token != token:
            raise Problem("Discussion expired. Reopen it to review the context.")
        key, refs, signature = plan.key, plan.refs, plan.signature
        require(
            isinstance(question, str) and 0 < len(question.strip()) <= 8000,
            "Enter a message of up to 8,000 characters.",
        )
        self.refresh()
        detail = self.discovery(key)
        sources = detail["sources"]
        context = discussion.evidence(detail, refs)
        state, current, fingerprint = discussion.prepare(
            self.db, self.config, key, context, sources
        )
        require(current == signature, "Discussion context changed. Review it before sending.")
        settings = self.config["connection"]
        question = question.strip()
        data = model.request(
            settings, discussion.payload(state["context"], sources, question), discussion.PROMPT
        )
        result = self.sender(settings, data)
        discussion.save(self.db, self.config, key, fingerprint, now(), question, result)
        return self.prepare_discussion(key, refs, context, sources)

    def clear_discussion(self, token):
        plan = self.discussion_plan
        if plan is None or plan.token != token:
            raise Problem("Discussion expired. Reopen it before clearing.")
        key, refs = plan.key, plan.refs
        with self.db:
            self.db.execute(
                "DELETE FROM discussions WHERE project=? AND source=? AND pattern=?",
                (self.config["project"], self.config["source"], key),
            )
        return self.discussion(key, refs)

    def discovery_request(self, key, refs, assess):
        self.refresh()
        detail = self.discovery(key)
        settings = self.config["connection"]
        prompt = discovery.ASSESS_PROMPT if assess else discovery.PROMPT
        context = discovery.context(detail, refs)
        data = model.request(settings, context, prompt)
        return (
            data,
            detail["version"],
            digest([target(self.config), settings, detail["version"], data]),
            context["examples"],
        )

    def preview_discovery(self, key, refs, assess=False):
        self.discard()
        require(isinstance(refs, list) and 0 < len(refs) <= 8, "Select up to eight examples.")
        require(
            type(assess) is bool and (not assess or len(refs) >= 2),
            "Choose at least two conversations for an assessment.",
        )
        data, _, signature, _ = self.discovery_request(key, refs, assess)
        token = secrets.token_hex(24)
        self.discovery_plan = (token, key, list(refs), signature, assess)
        return {
            "token": token,
            "assessment": assess,
            "endpoint": self.config["connection"]["endpoint"],
            "data": data,
            "allowed": False,
        }

    def analyse_discovery(self, token):
        plan, self.discovery_plan = self.discovery_plan, None
        if plan is None or plan[0] != token:
            raise Problem("Preview expired. Review the request again.")
        _, key, refs, signature, assess = plan
        data, version, current, examples = self.discovery_request(key, refs, assess)
        require(current == signature, "Evidence changed. Review the request again.")
        settings = self.config["connection"]
        response = self.sender(settings, data)
        if assess:
            report = discovery.validate_assessment(response, refs)
            with self.db:
                return discovery.save_assessment(
                    self.db, self.config, key, report, refs, version, now(), examples
                )
        result = discovery.validate(response, refs)
        diagnosis = {**result, "model": settings["model"], "created": now(), "version": version}
        with self.db:
            self.db.execute(
                """INSERT INTO discovery_feedback(project,source,pattern,diagnosis) VALUES(?,?,?,?)
                   ON CONFLICT(project,source,pattern) DO UPDATE SET diagnosis=excluded.diagnosis""",
                (self.config["project"], self.config["source"], key, json.dumps(diagnosis)),
            )
        return diagnosis

    def search(self, filters):
        self.cancel.clear()
        self.progress["scanned"] = 0
        related = None
        if target := filters.get("related"):
            require(isinstance(target, dict) and target.get("id"), "Choose a source first.")
            source = self.source_item(target["id"], target.get("focus", ""))
            related = inventory.related_turns(self.db, self.config, source, self.cancel)
        return self.history.search(self.config, filters, self.cancel, self.progress, related)

    def context(self, ref):
        return self.history.context(self.config, ref)

    def evidence(self, refs):
        require(
            isinstance(refs, list) and len(refs) <= 64 and len(set(refs)) == len(refs),
            "Select up to 64 distinct turns.",
        )
        return [self.history.resolve(self.config, ref) for ref in refs]

    def catalog(self, refs, focus="", external=False):
        require(not external or (external is True and focus), "Choose a turn to inspect.")
        selected = self.evidence(refs)
        turn = (
            self.history.resolve(self.config, focus)
            if focus
            else (selected[0] if selected else None)
        )
        return inventory.catalog(self.db, self.config, selected, turn, self.home, external=external)

    def library_folders(self):
        return [row[0] for row in self.db.execute("SELECT folder FROM libraries ORDER BY folder")]

    def library_sources(self):
        return [describe_source(info) for info, _ in libraries.listing(self.db, self.home)]

    def library_uri(self, key, location):
        record = self.db.execute("SELECT * FROM libraries WHERE id=?", (key,)).fetchone()
        require(record, "Unknown library.")
        _, folder = libraries.validate(record, self.home)
        if location == "folder":
            return folder.as_uri()
        source = describe_source(dict(record))
        require(
            location == "repository" and source["provider"] in ("github", "gitlab"),
            "No supported repository page for this source.",
        )
        return f"https://{source['provider']}.com/{source['label']}"

    def preview_clone(self, url, pick=None):
        repository = libraries.repository_input(url)
        folder = pick() if pick else folders.repository_parent()
        if not folder:
            return None
        self.clone_plan = None
        plan = libraries.plan_clone(repository, Path(folder), self.home, create_parent=pick is None)
        token = secrets.token_hex(24)
        self.clone_plan = (token, plan)
        return {"token": token, "destination": str(plan.destination), **vars(repository)}

    def cancel_clone(self):
        self.clone_plan = None

    def apply_clone(self, token):
        pending, self.clone_plan = self.clone_plan, None
        if pending is None or pending[0] != token:
            raise Problem("Repository preview expired. Choose a destination again.")
        plan = pending[1]
        libraries.clone(plan)
        try:
            listed = plan.repository.label if plan.repository.via is not None else None
            return self.register_library(plan.destination, listed)
        except Problem as exc:
            raise Problem(f"Cloned to {plan.destination}. Registration failed. {exc}") from exc

    def register_library(self, path, skills_sh_repo=None):
        key = libraries.register(self.db, self.home, path, skills_sh_repo)
        self.cancel_link()
        self.cancel_update()
        return key

    def register_directories(self, paths):
        keys = libraries.register_directories(self.db, self.home, paths)
        self.cancel_link()
        self.cancel_update()
        return keys

    def register_observed(self, key, focus, external, pick):
        item = self.source_item(key, focus, external)
        require(item["kind"] == "Skill" and not item["registered"], "Choose an unregistered skill.")
        selected = pick()
        if not selected:
            return None
        skill = libraries.register_observed(self.db, self.home, Path(selected), item["absolute"])
        self.cancel_link()
        self.cancel_update()
        return skill

    def unregister_library(self, key):
        libraries.unregister(self.db, key)
        self.discard()
        self.cancel_link()
        self.cancel_update()

    def library_text(self, key, sha256):
        _, registered = libraries.index(self.db, self.home)
        path = next((p for p in registered if digest(p) == key), None)
        if path is None:
            raise Problem("This skill is no longer in a registered library.")
        text = inventory.read_text(Path(path))
        require(digest(text.encode()) == sha256, "The skill changed. Refresh deployments.")
        return text

    def check_update(self, key):
        self.cancel_update()
        plan = updates.preview(self.db, self.home, self.profiles, key, refresh=True)
        if "reason" in plan:
            return plan
        token = secrets.token_hex(24)
        self.update_plan = (token, plan)
        return {**plan, "token": token}

    def cancel_update(self):
        self.update_plan = None

    def apply_update(self, token):
        pending, self.update_plan = self.update_plan, None
        if pending is None or pending[0] != token:
            raise Problem("Update preview expired. Check again.")
        self.cancel_link()
        self.discard()
        updates.apply(self.db, self.home, self.profiles, pending[1])

    def deployments(self):
        require(self.config, "Choose a project first.")
        result = deployments.matrix(self.db, self.profiles, self.home)
        result["links"] = links.options(self.db, self.config, result["rows"])
        result["libraries"] = [describe_source(item) for item in result["libraries"]]
        return result

    def _link_action(self, key, action, sha256):
        result = deployments.matrix(self.db, {self.config["project"]: self.config}, self.home)
        choices = links.options(self.db, self.config, result["rows"])
        return links.prepare(self.config, self.home, choices, key, action, sha256)

    def preview_link(self, key, action, sha256):
        self.link_plan = None
        choice = self._link_action(key, action, sha256)
        token = secrets.token_hex(24)
        self.link_plan = (token, choice)
        return {**choice, "token": token}

    def cancel_link(self):
        self.link_plan = None

    def apply_link(self, token):
        pending, self.link_plan = self.link_plan, None
        if pending is None or token != pending[0]:
            raise Problem("Link preview expired. Check deployments again.")
        plan = pending[1]
        current = self._link_action(plan["key"], plan["action"], plan.get("sha256"))
        require(current == plan, "The link changed after preview. Refresh deployments.")
        links.apply(self.db, self.config, current)
        self.discard()

    def source_item(self, key, focus, external=False):
        catalog = self.catalog([], focus, external)
        item = next((s for s in catalog["skills"] if s["id"] == key), None)
        require(item, "Source no longer available. Refresh the inventory.")
        return item

    def read_source(self, key, focus, external=False):
        item = self.source_item(key, focus, external)
        require(not item.get("missing"), "Only recorded metadata is available.")
        text = inventory.read_text(Path(item["absolute"]))
        require(digest(text.encode()) == item["sha256"], "Source changed. Refresh the inventory.")
        return {"text": text, "sha256": item["sha256"]}

    def assess(self, key, focus, judgement, external=False):
        require(focus and judgement in inventory.JUDGEMENTS, "Choose a turn and assessment.")
        self.source_item(key, focus, external)
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO assessments VALUES(?,?,?,?)",
                (self.config["project"], focus, key, judgement),
            )

    def skill(self, key, refs=None):
        source = libraries.resolve(self.db, self.home, key)
        skill = skills.skill(source)
        skill["target"] = {
            **target(self.config),
            "skills": str(source.folder),
            "scope": source.kind,
            "library": source.library,
            "identity": source.identity,
        }
        if refs is not None:
            skill["usage"] = self.skill_usage(skill, self.evidence(refs))
        return skill

    def skill_usage(self, skill, turns):
        path = str(Path(skill["target"]["skills"]) / skill["path"])
        return inventory.usage(self.db, self.config, turns, path)

    def reviewed_skill(self, review):
        current = self.skill(review["skill"])
        original = review["target"]
        # Old decisions predate registration. Only allow recovery of a completed
        # project edit after the same tracked Git source was explicitly registered.
        if (
            "library" not in original
            and original["scope"] == "project"
            and review["status"] in ("applied", "undoing")
            and current["target"]["scope"] == "git"
            and current["target"]["skills"] == original["skills"]
            and target(original) == target(self.config)
        ):
            return current
        require(
            current["target"] == original,
            "Project or registered source changed. Start a new review.",
        )
        return current

    def save(self, r):
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO reviews VALUES(?,?,?)",
                (r["id"], r["target"]["project"], json.dumps(r)),
            )
        return r

    def reviews(self, pattern=None):
        if not self.config:
            return []
        rows = self.db.execute(
            "SELECT data FROM reviews WHERE project=? ORDER BY rowid DESC",
            (self.config["project"],),
        )
        keys = ("id", "name", "skill", "created", "status", "intent", "outcome")
        return [
            {key: r[key] for key in keys}
            for r in (json.loads(row[0]) for row in rows)
            if pattern is None
            or (r.get("pattern") == pattern and r["target"]["source"] == self.config["source"])
        ]

    def get(self, rid):
        row = self.db.execute(
            "SELECT data FROM reviews WHERE id=? AND project=?", (rid, self.config["project"])
        ).fetchone()
        require(row, "Review not found.")
        return json.loads(row["data"])

    def inspect(self, rid):
        r = self.get(rid)
        errors = []
        evidence = []
        current = None
        if target(r["target"]) != target(self.config):
            errors.append("Project settings changed. Restore the original project and history.")
        else:
            for ref in r["refs"]:
                try:
                    evidence.append(self.history.resolve(self.config, ref))
                except Problem as exc:
                    errors.append(str(exc))
            try:
                current = self.reviewed_skill(r)
                expected = r["after"] if r["status"] == "applied" else r["before"]
                if current["text"] != expected or current["mode"] != r["mode"]:
                    errors.append("Working file or mode changed. Review again before writing.")
                    r["external"] = skills.diff(expected, current["text"], r["path"])
            except (Problem, OSError, UnicodeError):
                errors.append(
                    "The original registered source is unavailable or changed. Check registration and start a new review."
                )
        if r["status"] in ("applied", "conflict"):
            r["reverse"] = skills.diff(r["after"], r["before"], r["path"])
        return {
            "review": r,
            "evidence": evidence,
            "errors": list(dict.fromkeys(errors)),
            "current": current,
        }

    def preview(self, refs, contrary, key, intent, origin=None):
        self.discard()
        require(
            intent in INTENTS and refs and set(contrary) < set(refs),
            "Choose an intention and at least one supporting turn.",
        )
        self.refresh()
        turns = self.evidence(refs)
        skill = self.skill(key)
        r = {
            "usage": self.skill_usage(skill, turns),
            "id": secrets.token_hex(16),
            "created": now(),
            "target": skill["target"],
            "refs": refs,
            "contrary": contrary,
            "skill": key,
            "path": skill["path"],
            "name": skill["name"],
            "before": skill["text"],
            "mode": skill["mode"],
            "after": None,
            "intent": intent,
            "status": "exception",
            "outcome": "untested",
            "acceptance": None,
            "proposal": None,
            "checksums": {t["ref"]: t["checksum"] for t in turns},
        }
        if origin is not None:
            require(
                isinstance(origin, dict) and isinstance(origin.get("id"), str),
                "Choose a discovery.",
            )
            pattern = origin["id"]
            rows = discovery.groups(self.db, self.config).get(pattern, [])
            require(
                rows
                and discovery.version(rows, discovery.registry(self.db, self.home))
                == origin.get("version"),
                "Evidence changed. Refresh Discoveries.",
            )
            allowed_refs = {row[k] for row in rows[:8] for k in ("question", "answer", "ref")}
            require(set(refs) <= allowed_refs, "Choose evidence from the current discovery.")
            require(
                skill["sha256"] == origin.get("sha256"), "The skill changed. Reopen the review."
            )
            r["pattern"] = pattern
        if intent == "exception":
            return {"saved": self.save(r)["id"]}
        allowed = intent == "standing"
        context = {
            "intent": intent,
            "scope": "Registered skill. Changes affect every project linked to this file.",
            "edits_allowed": allowed,
            "skill": skill["text"],
            "evidence": [
                {
                    "id": t["ref"],
                    "role": t["role"],
                    "contrary": t["ref"] in contrary,
                    "source_signals": r["usage"][t["ref"]],
                    "text": t["text"],
                }
                for t in turns
            ],
        }
        settings = self.config["connection"]
        data = model.request(settings, context)
        token = secrets.token_hex(24)
        self.previewed = (token, r, settings, data, allowed)
        return {"token": token, "endpoint": settings["endpoint"], "data": data, "allowed": allowed}

    def discard(self):
        self.previewed = None
        self.scan_plan = None
        self.discussion_plan = None
        self.discovery_plan = None

    def check_inputs(self, r):
        require(
            target(r["target"]) == target(self.config),
            "Project settings changed. Start a new review.",
        )
        self.refresh()
        turns = self.evidence(r["refs"])
        if "usage" in r:
            require(
                self.skill_usage(r, turns) == r["usage"],
                "Source evidence changed. Start a new review.",
            )
        for t in turns:
            require(
                t["checksum"] == r["checksums"][t["ref"]], "Evidence changed. Start a new review."
            )
        current = self.reviewed_skill(r)
        require(
            (current["path"], current["text"], current["mode"])
            == (r["path"], r["before"], r["mode"]),
            "Working file changed. Inspect the difference and start a new review.",
        )

        return current

    def analyse(self, token):
        pending, self.previewed = self.previewed, None
        if pending is None or pending[0] != token:
            raise Problem("Preview expired. Review the request again.")
        _, r, settings, data, allowed = pending
        self.check_inputs(r)
        value = model.recommendation(self.sender(settings, data), r["refs"], allowed)
        r.update(
            status=value["decision"],
            proposal=value,
            model=settings["model"],
            endpoint=settings["endpoint"],
            prompt=model.VERSION,
        )
        if value["decision"] == "edit":
            self.propose(r, value["replacement"])
        return self.save(r)["id"]

    @staticmethod
    def propose(r, replacement):
        p = r["proposal"]
        r["after"] = skills.substitute(r["before"], p["old"], replacement)
        r["diff"] = skills.diff(r["before"], r["after"], r["path"])
        r.update(status="proposed", acceptance=None)
        p["replacement"] = replacement

    def decide(self, rid, action, value=""):
        r = self.get(rid)
        status = r["status"]
        require(
            status in ("proposed", "accepted")
            and r["intent"] == "standing"
            and r["proposal"]["decision"] == "edit",
            "Only a validated skill edit can be decided.",
        )
        if action == "reject":
            require(value.strip(), "Enter a reason for rejection.")
            r.update(status="rejected", reason=value)
        elif action == "revise":
            self.propose(r, value)
        elif action == "accept":
            self.check_inputs(r)
            r.update(status="accepted", acceptance=binding(r))
        else:
            raise Problem("Invalid decision.")
        self.save(r)

    def change(self, rid, undo=False):
        r = self.get(rid)
        require(
            r["status"] == ("applied" if undo else "accepted")
            and r["intent"] == "standing"
            and target(r["target"]) == target(self.config)
            and r["acceptance"] == binding(r),
            "The selected review does not authorize this write.",
        )
        if undo:
            original, desired = r["after"], r["before"]
            current = self.reviewed_skill(r)
            require(
                current["path"] == r["path"]
                and current["text"] == original
                and current["mode"] == r["mode"],
                "Working file changed. Inspect the reverse diff for manual recovery.",
            )
        else:
            current = self.check_inputs(r)
            original, desired = r["before"], r["after"]
            r["result_digest"] = digest(desired.encode())
        r["status"] = "undoing" if undo else "applying"
        self.save(r)  # Durable intent and both byte strings before any working-tree write.
        try:
            source = libraries.resolve(self.db, self.home, r["skill"])
            require(
                source.identity == current["target"]["identity"] and source.path == r["path"],
                "Registered source changed.",
            )
            skills.write(source, original, desired, r["mode"])
        finally:
            self.reconcile(r)
        require(
            r["status"] == ("undone" if undo else "applied"),
            "Write could not be verified. Inspect the working file.",
        )

    def reconcile(self, r):
        undo = r["status"] == "undoing"
        try:
            current = self.reviewed_skill(r)
            state = "conflict"
            if current["mode"] == r["mode"] and current["path"] == r["path"]:
                if digest(current["text"].encode()) == r["result_digest"]:
                    state = "applied"
                elif current["text"] == r["before"]:
                    state = "undone" if undo else "accepted"
        except (OSError, Problem, UnicodeError):
            state = "conflict"
        r.update(status=state, checked=now())
        self.save(r)

    def recover(self):
        for item in self.reviews():
            if item["status"] in ("applying", "undoing"):
                r = self.get(item["id"])
                if target(r["target"]) == target(self.config):
                    self.reconcile(r)

    def follow(self, rid, outcome, note, ref):
        r = self.get(rid)
        require(
            r["status"] == "applied" and outcome in OUTCOMES,
            "Choose an applied review and outcome.",
        )
        require(
            outcome == "untested" or ref or note.strip(),
            "Link a later turn or enter an observation.",
        )
        if ref:
            require(
                target(r["target"]) == target(self.config), "Restore the original project settings."
            )
            later = self.history.resolve(self.config, ref)
            require(
                datetime.fromisoformat(later["stamp"])
                > max(datetime.fromisoformat(t["stamp"]) for t in self.evidence(r["refs"])),
                "Link a turn later than the reviewed evidence.",
            )
        self.save({**r, "outcome": outcome, "note": note, "follow_ref": ref})

    def delete(self, confirmation):
        require(
            confirmation == "DELETE", "Type DELETE to erase reviews and undo data for this project."
        )
        with self.db:
            self.db.execute("DELETE FROM reviews WHERE project=?", (self.config["project"],))
            self.db.execute(
                "DELETE FROM discovery_feedback WHERE project=?", (self.config["project"],)
            )
            self.db.execute(
                "DELETE FROM discovery_scans WHERE project=?", (self.config["project"],)
            )
            self.db.execute(
                "DELETE FROM discovery_assessments WHERE project=?", (self.config["project"],)
            )
            self.db.execute(
                "DELETE FROM discovery_decisions WHERE project=?", (self.config["project"],)
            )
            self.db.execute("DELETE FROM discussions WHERE project=?", (self.config["project"],))
            self.db.execute("DELETE FROM discovery_runs WHERE project=?", (self.config["project"],))
            inventory.forget(self.db, self.config["project"])
        self.discard()

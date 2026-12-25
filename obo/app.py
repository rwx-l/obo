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
    return {k: config[k] for k in ("project", "source", "worktrees", "skills", "scope")}


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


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
        self.db.executescript(DB + inventory.SCHEMA + links.SCHEMA + libraries.SCHEMA)
        self.db.execute("PRAGMA secure_delete=ON")
        self.history = History(self.db)
        self.config = self.setting("active", {})
        self.profiles = self.setting("projects", {})
        self.draft: dict[str, Any] = dict(self.config)
        self.previewed: tuple[str, dict[str, Any], dict[str, str], dict[str, Any], bool] | None = (
            None
        )
        self.link_plan: tuple[str, dict[str, str]] | None = None
        self.discovery_plan: tuple[str, str, list[str], str] | None = None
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
            for key in ("project", "source", "skills")
            if config.get(key)
            and folders.existing(Path(config[key]), self.home) != Path(config[key])
        ]

    def draft_view(self, defaults=None):
        if defaults is None:
            defaults = folders.suggestions(self.draft.get("project"), self.home)
        roots = {k: str(v) for k, v in folders.detected_roots(self.home).items()}
        missing = self.missing_folders(self.draft)
        missing.extend(
            k
            for k, v in self.draft.get("roots", {}).items()
            if folders.existing(Path(v), self.home) != Path(v)
        )
        return {
            **self.draft,
            "defaults": defaults,
            "history_hint": str(folders.codex_home() / "sessions"),
            "detected": roots,
            "missing": missing,
        }

    def start_project(self, project):
        defaults = folders.suggestions(project, self.home)
        if project in self.profiles:
            self.draft = dict(self.profiles[project])
        else:
            self.draft = {"personal": True, **defaults}
            if project:
                self.draft["project"] = project
        return self.draft_view(defaults)

    @staticmethod
    def codex_status():
        return codex.status()

    def choose(self, kind, path):
        # Called only with the native folder chooser result.
        require(
            kind in ("project", "skills", "source", "worktree", "extra", *folders.personal_roots()),
            "Unknown folder type.",
        )
        if kind == "extra":
            paths = path if isinstance(path, list) else [path]
            selected = {str(folders.validate(p, self.home)) for p in paths}
            self.draft["extra"] = sorted(selected.union(self.draft.get("extra", [])))
            return self.draft_view()
        resolved = folders.validate(path, self.home)
        if kind == "worktree":
            self.draft["worktrees"] = sorted({*self.draft.get("worktrees", []), str(resolved)})
        elif kind in folders.personal_roots():
            self.draft["roots"] = {**self.draft.get("roots", {}), kind: str(resolved)}
        elif kind == "project":
            if str(resolved) != self.draft.get(kind):
                return self.start_project(str(resolved))
        else:
            self.draft[kind] = str(resolved)
            if kind == "skills" and self.draft.get("project"):
                self.draft["scope"] = folders.review_scope(Path(self.draft["project"]), resolved)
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
        if kind in folders.personal_roots():
            self.draft["roots"] = {
                k: v for k, v in self.draft.get("roots", {}).items() if k != kind
            }
        else:
            require(kind in ("source", "skills"), "Unknown folder type.")
            defaults = folders.suggestions(self.draft.get("project"), self.home)
            require(kind in defaults, "No readable default found. Choose a folder.")
            self.draft[kind] = defaults[kind]
            if kind == "skills":
                self.draft["scope"] = defaults["scope"]
            return self.draft_view(defaults)
        return self.draft_view()

    def remove_folder(self, kind, index):
        require(kind in ("skills", "extra"), "Unknown folder type.")
        if kind == "skills":
            self.draft["skills"] = ""
            self.draft["scope"] = "shared"
        else:
            extra = self.draft.get("extra", [])
            require(isinstance(index, int) and 0 <= index < len(extra), "Unknown folder.")
            self.draft["extra"] = extra[:index] + extra[index + 1 :]
        return self.draft_view()

    def configure(self, scope, connection, personal=False):
        cfg = dict(self.draft)
        require(
            all(cfg.get(k) for k in ("project", "source")), "Choose a project and history folder."
        )
        require(
            not self.missing_folders(cfg),
            "A selected folder is unavailable or moved. Choose it again.",
        )
        cfg.setdefault("skills", "")
        cfg["personal"] = personal is True
        if not cfg["skills"]:
            scope = "shared"
        require(scope in ("project", "shared"), "Choose a skill scope.")
        cfg.update(
            scope=scope, connection=model.validate(connection), worktrees=cfg.get("worktrees", [])
        )
        for worktree in cfg["worktrees"]:
            skills.worktree(Path(cfg["project"]), Path(worktree))
        if cfg["skills"]:
            list(skills.tracked(Path(cfg["skills"])))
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

    def discoveries(self):
        return discovery.cards(self.db, self.config, self.history)

    def discovery(self, key):
        rows = discovery.groups(self.db).get(key)
        require(rows, "This pattern is no longer present. Refresh discoveries.")
        examples = []
        for row in rows[:8]:
            request, reply, correction = self.evidence([row["question"], row["answer"], row["ref"]])
            examples.append(
                {
                    "request": request,
                    "reply": reply,
                    "correction": correction,
                }
            )
        inventory.annotate_examples(self.db, self.config, self.home, examples)
        _, diagnosis = discovery.feedback(self.db, self.config, key)
        return {
            "id": key,
            "examples": examples,
            "diagnosis": diagnosis,
            "version": discovery.version(rows),
        }

    def dismiss_discovery(self, key, dismissed):
        require(type(dismissed) is bool and key in discovery.groups(self.db), "Unknown discovery.")
        self.discard()
        with self.db:
            self.db.execute(
                """INSERT INTO discovery_feedback(project,source,pattern,dismissed) VALUES(?,?,?,?)
                   ON CONFLICT(project,source,pattern) DO UPDATE SET dismissed=excluded.dismissed""",
                (self.config["project"], self.config["source"], key, dismissed),
            )

    def discovery_request(self, key, refs):
        self.refresh()
        detail = self.discovery(key)
        settings = self.config["connection"]
        data = model.request(settings, discovery.context(detail, refs), discovery.PROMPT)
        return (
            data,
            detail["version"],
            digest([target(self.config), settings, detail["version"], data]),
        )

    def preview_discovery(self, key, refs):
        self.discard()
        require(isinstance(refs, list) and 0 < len(refs) <= 8, "Select up to eight examples.")
        data, _, signature = self.discovery_request(key, refs)
        token = secrets.token_hex(24)
        self.discovery_plan = (token, key, list(refs), signature)
        return {
            "token": token,
            "endpoint": self.config["connection"]["endpoint"],
            "data": data,
            "allowed": False,
        }

    def analyse_discovery(self, token):
        plan, self.discovery_plan = self.discovery_plan, None
        if plan is None or plan[0] != token:
            raise Problem("Preview expired. Review the request again.")
        _, key, refs, signature = plan
        data, version, current = self.discovery_request(key, refs)
        require(current == signature, "Evidence changed. Review the request again.")
        settings = self.config["connection"]
        result = discovery.validate(self.sender(settings, data), refs)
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

    def catalog(self, refs, focus=""):
        selected = self.evidence(refs)
        turn = (
            self.history.resolve(self.config, focus)
            if focus
            else (selected[0] if selected else None)
        )
        return inventory.catalog(self.db, self.config, selected, turn, self.home)

    def library_folders(self):
        return [row[0] for row in self.db.execute("SELECT folder FROM libraries ORDER BY folder")]

    def register_library(self, path):
        # Only the native chooser supplies this path.
        key = libraries.register(self.db, self.home, path)
        self.cancel_link()
        self.cancel_update()
        return key

    def unregister_library(self, key):
        libraries.unregister(self.db, key)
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
        for entry in result["libraries"]:
            if not entry.get("unavailable"):
                try:
                    entry.update(updates.status(Path(entry["root"])))
                except folders.UNAVAILABLE:
                    entry["unavailable"] = True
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

    def source_item(self, key, focus):
        catalog = self.catalog([], focus)
        item = next((s for s in catalog["skills"] if s["id"] == key), None)
        require(item, "Source no longer available. Refresh the inventory.")
        return item

    def read_source(self, key, focus):
        item = self.source_item(key, focus)
        require(not item.get("missing"), "Only recorded metadata is available.")
        text = inventory.read_text(Path(item["absolute"]))
        require(digest(text.encode()) == item["sha256"], "Source changed. Refresh the inventory.")
        return {"text": text, "sha256": item["sha256"]}

    def assess(self, key, focus, judgement):
        require(focus and judgement in inventory.JUDGEMENTS, "Choose a turn and assessment.")
        self.source_item(key, focus)
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO assessments VALUES(?,?,?,?)",
                (self.config["project"], focus, key, judgement),
            )

    def skill(self, key, refs=None):
        require(self.config.get("skills"), "Choose a tracked review folder first.")
        skill = skills.skill(self.config, key)
        if refs is not None:
            skill["usage"] = self.skill_usage(skill["path"], self.evidence(refs))
        return skill

    def skill_usage(self, path, turns):
        source = str(Path(self.config["skills"]) / path)
        return inventory.usage(self.db, self.config, turns, source)

    def save(self, r):
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO reviews VALUES(?,?,?)",
                (r["id"], r["target"]["project"], json.dumps(r)),
            )
        return r

    def reviews(self):
        if not self.config:
            return []
        rows = self.db.execute(
            "SELECT data FROM reviews WHERE project=? ORDER BY rowid DESC",
            (self.config["project"],),
        )
        keys = ("id", "name", "skill", "created", "status", "intent", "outcome")
        return [{key: r[key] for key in keys} for r in (json.loads(row[0]) for row in rows)]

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
        if r["target"] != target(self.config):
            errors.append("Project settings changed. Restore the original folders and scope.")
        else:
            for ref in r["refs"]:
                try:
                    evidence.append(self.history.resolve(self.config, ref))
                except Problem as exc:
                    errors.append(str(exc))
            try:
                current = self.skill(r["skill"])
                expected = r["after"] if r["status"] == "applied" else r["before"]
                if current["text"] != expected or current["mode"] != r["mode"]:
                    errors.append("Working file or mode changed. Review again before writing.")
                    r["external"] = skills.diff(expected, current["text"], r["path"])
            except (Problem, OSError, UnicodeError):
                errors.append("The selected skill is missing, invalid or no longer tracked.")
        if r["status"] in ("applied", "conflict"):
            r["reverse"] = skills.diff(r["after"], r["before"], r["path"])
        return {
            "review": r,
            "evidence": evidence,
            "errors": list(dict.fromkeys(errors)),
            "current": current,
        }

    def preview(self, refs, contrary, key, intent):
        self.discard()
        require(
            intent in INTENTS and refs and set(contrary) < set(refs),
            "Choose an intention and at least one supporting turn.",
        )
        self.refresh()
        turns = self.evidence(refs)
        skill = self.skill(key)
        r = {
            "usage": self.skill_usage(skill["path"], turns),
            "id": secrets.token_hex(16),
            "created": now(),
            "target": target(self.config),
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
        if intent == "exception":
            return {"saved": self.save(r)["id"]}
        allowed = intent == "standing" and self.config["scope"] == "project"
        context = {
            "intent": intent,
            "scope": self.config["scope"],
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
        self.discovery_plan = None

    def check_inputs(self, r):
        require(r["target"] == target(self.config), "Project settings changed. Start a new review.")
        self.refresh()
        turns = self.evidence(r["refs"])
        if "usage" in r:
            require(
                self.skill_usage(r["path"], turns) == r["usage"],
                "Source evidence changed. Start a new review.",
            )
        for t in turns:
            require(
                t["checksum"] == r["checksums"][t["ref"]], "Evidence changed. Start a new review."
            )
        current = self.skill(r["skill"])
        require(
            (current["path"], current["text"], current["mode"])
            == (r["path"], r["before"], r["mode"]),
            "Working file changed. Inspect the difference and start a new review.",
        )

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
            and r["target"]["scope"] == "project"
            and r["proposal"]["decision"] == "edit",
            "Only a validated project edit can be decided.",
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
            and self.config["scope"] == "project"
            and r["target"] == target(self.config)
            and r["acceptance"] == binding(r),
            "The selected review does not authorize this write.",
        )
        if undo:
            original, desired = r["after"], r["before"]
            current = self.skill(r["skill"])
            require(
                current["path"] == r["path"]
                and current["text"] == original
                and current["mode"] == r["mode"],
                "Working file changed. Inspect the reverse diff for manual recovery.",
            )
        else:
            self.check_inputs(r)
            original, desired = r["before"], r["after"]
            r["result_digest"] = digest(desired.encode())
        r["status"] = "undoing" if undo else "applying"
        self.save(r)  # Durable intent and both byte strings before any working-tree write.
        try:
            skills.write(self.config, r["path"], original, desired, r["mode"])
        finally:
            self.reconcile(r)
        require(
            r["status"] == ("undone" if undo else "applied"),
            "Write could not be verified. Inspect the working file.",
        )

    def reconcile(self, r):
        undo = r["status"] == "undoing"
        try:
            current = self.skill(r["skill"])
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
                if r["target"] == target(self.config):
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
            require(r["target"] == target(self.config), "Restore the original project settings.")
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
            inventory.forget(self.db, self.config["project"])
        self.discard()

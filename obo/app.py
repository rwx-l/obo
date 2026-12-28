"""Single-user state and review transitions. No browser-supplied filesystem paths."""

import fcntl
import json
import os
import secrets
import sqlite3
import threading
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from . import (
    automatic,
    benchmark,
    codex,
    configuration,
    deployments,
    discovery,
    discussion,
    drafts,
    folders,
    git_workspace,
    guidance,
    harnesses,
    inventory,
    libraries,
    links,
    model,
    publish,
    review_files,
    skills,
    subscription,
    updates,
    verification,
    workflow,
)
from .common import Problem, digest, require
from .history import History

DB = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS reviews(id TEXT PRIMARY KEY, project TEXT, data TEXT);
"""
OUTCOMES = ("untested", "worked", "recurred", "inconclusive")
INTENTS = ("standing", "exception", "uncertain")


def pending_review(entry):
    return (
        not entry.get("pattern")
        and entry["status"] == "applied"
        and entry["outcome"] in ("untested", "inconclusive")
    )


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
    def __init__(self, home, sender=model.send, *, guard=None):
        self.home = state_directory(home)
        # A replacement instance can inherit the same open file description.
        # Keep the exclusive lock continuously held across a development reload.
        self.guard = (
            (home / "lock").open("a") if guard is None else os.fdopen(os.dup(guard.fileno()), "a")
        )
        try:
            fcntl.flock(self.guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            self.guard.close()
            raise Problem("Obo is already open.") from exc
        self.db = sqlite3.connect(home / "private.sqlite", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(
            DB
            + drafts.SCHEMA
            + verification.SCHEMA
            + automatic.SCHEMA
            + benchmark.SCHEMA
            + subscription.SCHEMA
            + harnesses.SCHEMA
            + configuration.SCHEMA
            + review_files.SCHEMA
            + discussion.SCHEMA
            + inventory.SCHEMA
            + links.SCHEMA
            + libraries.SCHEMA
        )
        columns = {row["name"] for row in self.db.execute("PRAGMA table_info(libraries)")}
        if "kind" not in columns:
            self.db.execute("ALTER TABLE libraries ADD COLUMN kind TEXT DEFAULT 'git'")
        if "skills_sh_repo" not in columns:
            self.db.execute("ALTER TABLE libraries ADD COLUMN skills_sh_repo TEXT")
        self.db.execute("PRAGMA secure_delete=ON")
        self.configuration: configuration.Configuration | None = None
        self.history = History(self.db)
        self.config = self.setting("active", {})
        with self.db:
            self._upgrade_discoveries()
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
        self.publication: tuple[str, publish.Publication] | None = None
        self.install_plan: tuple[str, drafts.Install] | None = None
        self.link_plan: tuple[str, dict[str, str]] | None = None
        self.clone_plan: tuple[str, libraries.Clone] | None = None
        self.active_scan: tuple[str, str, int] | None = None
        self.stop_scan = threading.Event()
        self.automatic_total = 0
        self.scan_plan: discovery.Plan | None = None
        self.benchmark_plan: tuple[str, str] | None = None
        self.discussion_plan: discussion.Plan | None = None
        self.discovery_plan: tuple[str, str, list[str], str, bool] | None = None
        self.skill_draft_plan: tuple[str, str, list[str], str] | None = None
        self.update_plan: tuple[str, dict[str, Any]] | None = None
        self.workflow_plan = None
        self.report = None
        self.sender = sender
        self.cancel = threading.Event()
        self.progress = {"scanned": 0}
        self.recover()
        # A local commit may have been published while the app was closed.
        # Recheck pending commits even when resuming outside Discoveries.
        if (
            self.config
            and self.db.execute(
                """SELECT 1 FROM discovery_fixes WHERE project=? AND source=?
               AND json_extract(data,'$.commit') IS NOT NULL
               AND json_extract(data,'$.auto_resolved') IS NULL
               AND json_extract(data,'$.outcome')='untested' LIMIT 1""",
                (self.config["project"], self.config["source"]),
            ).fetchone()
            and not self.missing_folders(self.config)
        ):
            self.discoveries()

    def close(self):
        self.db.close()
        self.guard.close()

    def setting(self, key, default):
        row = self.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def schedule_scope(self):
        if self.config.get("schedule", {}).get("mode", "manual") != "manual":
            return digest([self.scan_scope(), self.config["schedule"]])
        return None

    def info(self):
        status = None
        if self.schedule_scope() and self.report:
            status, _ = automatic.evaluate(self.db, self.config, now())
        return self._info(status)

    def _info(self, status):
        return {
            "schedule_scope": self.schedule_scope(),
            "schedule_status": status,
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
            "schedule": self.draft.get("schedule", automatic.DEFAULTS),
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

    def codex_reserve(self):
        return self.setting("reserve:" + self.config["project"], 0)

    def set_codex_reserve(self, project, percent):
        require(
            project == self.config.get("project")
            and self.config.get("connection", {}).get("provider") == "codex",
            "Select a project with a Codex subscription.",
        )
        require(type(percent) is int and 0 <= percent <= 99, "Choose a reserve from 0 to 99%.")
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO settings VALUES(?,?)",
                ("reserve:" + project, json.dumps(percent)),
            )
        return percent

    def _send(self, settings, data, sender=None):
        reply = (sender or self.sender)(settings, data)
        if settings.get("provider") == "codex":
            subscription.record(self.db, self.config["project"], now(), reply)
        return reply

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

    def configure(self, connection, schedule=None):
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
        cfg["schedule"] = automatic.validate(schedule, cfg["connection"])
        for worktree in cfg["worktrees"]:
            skills.worktree(Path(cfg["project"]), Path(worktree))
        return self.activate(cfg)

    def switch(self, project):
        require(project in self.profiles, "Unknown project.")
        if self.missing_folders(self.profiles[project]):
            return {"draft": self.start_project(project)}
        return self.activate(self.profiles[project])

    def activate(self, cfg):
        self.configuration = None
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

    def _upgrade_discoveries(self):
        if self.db.execute(
            """SELECT 1 FROM discovery_decisions WHERE basis IS NULL
               UNION ALL SELECT 1 FROM discovery_assessments WHERE project=? AND source=?
               AND json_type(data,'$.dependencies') IS NULL LIMIT 1""",
            (self.config.get("project"), self.config.get("source")),
        ).fetchone():
            discovery.upgrade_decisions(
                self.db, self.config, discovery.registry(self.db, self.home)
            )
        if self.config.get("project") and self.config.get("source"):
            drafts.upgrade(self.db, self.config)

    def _index(self, rebuild=False):
        require(self.config, "Choose a project first.")
        with self.db:
            self.report = self.history.refresh(self.config, rebuild)
            self._upgrade_discoveries()
            inventory.observe(self.db, self.config, now(), self.home)

    def refresh(self, rebuild=False):
        self._index(rebuild)
        return self.info()

    def metrics(self):
        require(self.report, "Refresh project history first.")
        today = date.fromisoformat(now()[:10])
        days = [(today - timedelta(days=i)).isoformat() for i in reversed(range(30))]
        # Match the date filters in conversation search, including at day boundaries.
        activity = {
            row["day"]: row
            for row in self.db.execute(
                """SELECT substr(stamp,1,10) AS day, count(*) AS turns,
                          sum(role='user') AS requests FROM turns
                   WHERE substr(stamp,1,10) BETWEEN ? AND ? GROUP BY day""",
                (days[0], days[-1]),
            )
        }
        _, pending, scanned, candidates = discovery.pending(self.db, self.config, 0)
        cards, reviews = self.discoveries(), self.reviews()
        return {
            "activity": [
                {
                    "day": day,
                    "turns": activity[day]["turns"] if day in activity else 0,
                    "requests": activity[day]["requests"] if day in activity else 0,
                }
                for day in days
            ],
            "scanned": scanned,
            "pending": len(pending),
            "performance": discovery.scan_metrics(self.db, self.config, today, len(pending)),
            "candidates": candidates,
            "discoveries": Counter(card["bucket"] for card in cards),
            "standalone_pending": sum(pending_review(r) for r in reviews),
            "last_run": next(iter(discovery.runs(self.db, self.config)), None),
            "outcomes": Counter(r["outcome"] for r in reviews if r["status"] == "applied"),
            "quality": benchmark.quality(self.db, self.config, cards, reviews),
            "benchmarks": benchmark.history(self.db, self.config),
        }

    def selection_experiment(self, job, flag, data):
        return benchmark.selection_experiment(job, flag, data)

    def preview_benchmark(self):
        self.discard()
        require(self.config.get("connection"), "Configure a model in Settings before benchmarking.")
        token = secrets.token_hex(24)
        self.benchmark_plan = (token, self.scan_scope())
        return {
            "token": token,
            "endpoint": self.config["connection"]["endpoint"],
            "model": self.config["connection"]["model"],
            "cases": benchmark.reference(),
            "requests": benchmark.REQUESTS,
            "prompt": discovery.SCAN_PROMPT,
            "context": discovery.current_obo([], []),
        }

    def run_benchmark(self, token):
        plan, self.benchmark_plan = self.benchmark_plan, None
        require(
            plan and plan == (token, self.scan_scope()),
            "Preview expired. Review the benchmark again.",
        )
        self.stop_scan.clear()

        def progress(count):
            require(not self.stop_scan.is_set(), "Benchmark stopped. No scores saved.")
            self.active_scan = (token, "waiting", count)

        try:
            result = benchmark.run(self.config, self._send, progress)
            benchmark.save(self.db, self.config, {**result, "created": now()})
            return benchmark.history(self.db, self.config)
        finally:
            self.active_scan = None

    def check_discovery(self, scope, send, *, resume=False):
        require(scope and scope == self.schedule_scope(), "Discovery settings changed.")
        require(not self.active_scan, "Discovery is already running.")
        cfg = self.config
        project = cfg["project"]
        unattended = cfg["schedule"]["mode"] == "automatic"
        self._index()
        if not unattended or self.missing_folders(cfg) or not cfg["connection"]:
            return self.info()
        if resume:
            with self.db:
                automatic.pause(self.db, project, None)
        status, refs = automatic.evaluate(self.db, cfg, now())
        if status["paused"] or not status["reason"] or not status["remaining"]:
            return self._info(status)

        # Use the same snapshot, size limits and evidence checks as manual discovery.
        # Start with the oldest exchanges so a daily cap cannot starve older work.
        refs.reverse()
        try:
            plan, _ = discovery.preview(
                self.db,
                cfg,
                self.history,
                refs,
                True,
                "automatic",
                self.scan_scope(),
                discovery.registry(self.db, self.home),
                max_parts=status["remaining"],
            )
            self.automatic_total = sum(len(part.refs) for part in plan.parts)
            # Keep the last pending ref until saved, so a short remainder can resume
            # even if it no longer meets the threshold that started the batch.
            self._run_scan(plan, send, status["reason"], refs[-1])
            if self.stop_scan.is_set():
                with self.db:
                    automatic.pause(self.db, project, "Stopped after this request.")
        except (Problem, OSError, sqlite3.Error, ValueError, KeyError, TypeError) as exc:
            message = (
                str(exc) if isinstance(exc, Problem) else "Discovery failed. Check the connection."
            )
            with self.db:
                automatic.pause(self.db, project, message)
        finally:
            self.automatic_total = 0
        return self.info()

    def scan_batch(self, offset=0, recheck=False):
        require(
            type(offset) is int and offset >= 0 and type(recheck) is bool, "Choose a valid page."
        )
        rows, refs, scanned, candidates = discovery.pending(self.db, self.config, offset, recheck)

        def snippet(ref):
            return discovery.excerpt(self.history.resolve(self.config, ref)["text"], 180)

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
                    "reply": snippet(row["answer"]),
                    "text": snippet(row["ref"]),
                }
                for row in rows
            ],
        }

    def scan_scope(self):
        return digest([target(self.config), self.config["connection"]])

    def preview_scan(self, refs, include_previous=True, all_pending=False, recheck=False):
        self.discard()
        require(
            isinstance(refs, list)
            and refs
            and all(isinstance(ref, str) for ref in refs)
            and len(set(refs)) == len(refs)
            and type(include_previous) is bool
            and type(all_pending) is bool
            and type(recheck) is bool
            and not (recheck and all_pending),
            "Select distinct exchanges.",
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
            recheck=recheck,
        )
        if selection and set(selection["refs"]) != set(refs):
            preview["selection"] = selection
        return preview

    def analyse_scan(self, token):
        plan, self.scan_plan = self.scan_plan, None
        if plan is None or plan.token != token:
            raise Problem("Preview expired. Review the request again.")
        self._run_scan(plan, self.sender)

    def _run_scan(self, plan, send, reason=None, deferred=None):
        token = plan.token
        total = sum(len(part.refs) for part in plan.parts)
        run = discovery.start_run(self.db, self.config, now(), total, reason)
        completed = 0
        found = {}
        self.stop_scan.clear()
        try:
            for part in plan.parts:
                self.active_scan = (token, "checking", completed)
                if self.stop_scan.is_set():
                    break
                self._index()
                require(self.scan_scope() == plan.scope, "Settings changed. Preview again.")
                sources = discovery.registry(self.db, self.home)
                data, context, rows, matches = discovery.prepare_part(
                    self.db, self.config, self.history, part, {**found, **plan.previous}, sources
                )
                if self.stop_scan.is_set():
                    break
                if reason:
                    if self.config["connection"].get("provider") == "codex" and (
                        floor := self.codex_reserve()
                    ):
                        subscription.check_reserve(floor)
                        if self.stop_scan.is_set():
                            break
                    automatic.reserve(self.db, self.config, now())
                self.active_scan = (token, "waiting", completed)
                result = self._send(self.config["connection"], data, send)
                self.active_scan = (token, "saving", completed)
                saved = completed + len(rows)
                with self.db:
                    discovery.count_request(self.db, run, result)
                    labels = discovery.save_scan(
                        self.db,
                        self.config,
                        context,
                        rows,
                        matches,
                        result,
                        now(),
                        sources,
                        recheck=part.recheck,
                    )
                    if reason:
                        self.db.execute(
                            "UPDATE discovery_schedule SET paused=NULL,deferred=? WHERE project=?",
                            (None if deferred in part.refs else deferred, self.config["project"]),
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
        cards = discovery.cards(self.db, self.config, discovery.registry(self.db, self.home))
        verification.reconcile(self, cards)
        return cards

    def verification_queue(self, project, source):
        require(
            project
            and project == self.config.get("project")
            and source == self.config.get("source"),
            "The active project changed. Recheck verification.",
        )
        cards = self.discoveries()
        reviews = []
        for entry in self.reviews():
            if not pending_review(entry):
                continue
            review = self.get(entry["id"])
            matches = target(review["target"]) == target(
                self.config
            ) and verification.matches_review(self, review)
            reviews.append({**entry, "matches": matches})
        return {"cards": cards, "reviews": reviews, "checked": now()}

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

    def discovery_bucket(self, key, version, report, sources, rows):
        if discovery.feedback(self.db, self.config, key)[0]:
            return "dismissed"
        bucket, _, _ = discovery.placement(
            discovery.decision(self.db, self.config, key), version, report, sources, rows
        )
        card = {
            "id": key,
            "classification": (report or {}).get("classification"),
            "version": version,
            "bucket": bucket,
        }
        verification.reconcile(self, [card])
        return card["bucket"]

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
        report = discovery.assessment(self.db, self.config, key)
        version = discovery.version(rows, sources, report)
        bucket = self.discovery_bucket(key, version, report, sources, rows)
        draft = drafts.saved(self.db, self.config, key, report)
        options = drafts.options(self.db, self.home, self.config, draft)
        return {
            "id": key,
            "examples": examples,
            "instructions": instructions,
            "files": review_files.listing(
                self.db, self.home, self.config, key, (report or {}).get("classification"), tokens
            ),
            "assessment": report,
            "draft": draft,
            "can_draft": bool(
                report
                and discovery.proposes_skill(report)
                and not draft
                and report["version"] == version
                and bucket in ("verify", "inbox")
            ),
            "confirmed": bucket == "inbox",
            "fixes": verification.history(self, key),
            "destinations": options,
            "installed_draft": next((c["path"] for c in options["choices"] if c["installed"]), None)
            if options
            else None,
            "diagnosis": diagnosis,
            "sources": sources,
            "version": version,
        }

    def _draft_request(self, key, refs):
        self.refresh()
        detail = self.discovery(key)
        require(detail["can_draft"], "Choose a current new skill proposal without a draft.")
        report = detail["assessment"]
        examples = discovery.context(detail, refs)["examples"]
        require(
            discovery.distinct_requests(examples), "Select two distinct requests for a skill draft."
        )
        context = {"examples": examples}
        # A recommendation may summarize excluded conversations.
        if set(report["citations"]) <= set(refs):
            context["recommendation"] = report["recommendation"]
        settings = self.config["connection"]
        data = model.request(settings, context, drafts.PROMPT)
        return data, digest([target(self.config), settings, report, data]), detail["version"]

    def preview_skill_draft(self, key, refs):
        self.discard()
        require(isinstance(refs, list) and 2 <= len(refs) <= 8, "Choose two to eight examples.")
        data, signature, _ = self._draft_request(key, refs)
        token = secrets.token_hex(24)
        self.skill_draft_plan = (token, key, list(refs), signature)
        return {
            "token": token,
            "skillDraft": True,
            "allowed": False,
            "endpoint": self.config["connection"]["endpoint"],
            "data": data,
        }

    def generate_skill_draft(self, token):
        plan, self.skill_draft_plan = self.skill_draft_plan, None
        if plan is None or plan[0] != token:
            raise Problem("Preview expired. Review the draft request again.")
        _, key, refs, signature = plan
        data, current, version = self._draft_request(key, refs)
        require(current == signature, "Evidence changed. Preview the draft request again.")
        settings = self.config["connection"]
        draft = drafts.validate(self._send(settings, data), refs)
        with self.db:
            drafts.save(
                self.db,
                self.config,
                key,
                version,
                {
                    **draft,
                    "model": settings["model"],
                    "created": now(),
                },
            )

    def preview_skill_install(self, key, version, text, scope="project", library=""):
        self.publication = None
        self.install_plan = None
        plan = drafts.preview(self, key, version, text, scope, library)
        token = secrets.token_hex(24)
        self.install_plan = (token, plan)
        return {"token": token, "path": str(plan.destination)}

    def install_skill_draft(self, token):
        pending, self.install_plan = self.install_plan, None
        if not pending or pending[0] != token:
            raise Problem("Installation preview expired. Review the draft again.")
        plan = pending[1]
        current = drafts.preview(
            self,
            plan.key,
            plan.version,
            plan.text,
            plan.target.scope,
            plan.target.library,
        )
        require(current == plan, "The destination changed. Review the draft again.")
        drafts.create(plan)
        verification.installed(self, plan, "Installed", plan.text)
        self.discard()

    def git_workspace(self):
        require(self.config, "Choose a project first.")
        return git_workspace.listing(self)

    def preview_git_change(self, item, library=""):
        self.publication = None
        return self._review_publication(git_workspace.preview(self, item, library))

    def preview_skill_commit(self, key, version, text, scope, library, operation="installed"):
        self.publication = None
        plan = publish.preview(self, key, version, text, scope, library, operation)
        return self._review_publication(plan)

    def _review_publication(self, plan):
        self.discard()
        token = secrets.token_hex(24)
        self.publication = (token, plan)
        prefer_ssh = (plan.pending and plan.pending.prefer_ssh) or self.setting(
            "push_ssh:" + digest(plan.url), False
        )
        return {
            "token": token,
            **plan.summary(),
            "preferSsh": bool(prefer_ssh and publish.ssh_url(plan.url)),
        }

    def revise_skill_merge(self, token, omitted):
        pending = self.publication
        if not pending or pending[0] != token:
            raise Problem("Git preview expired. Review the skill again.")
        plan = pending[1].select_sections(omitted)
        token = secrets.token_hex(24)
        self.publication = (token, plan)
        return {"token": token, **plan.summary()}

    def commit_skill_draft(self, token, push, ssh=False):
        pending, self.publication = self.publication, None
        if not pending or pending[0] != token:
            raise Problem("Git preview expired. Review the skill again.")
        plan = pending[1]
        current = (
            git_workspace.preview(self, *plan.workspace)
            if plan.workspace
            else publish.preview(
                self,
                plan.key,
                plan.version,
                plan.text,
                plan.target.scope,
                plan.target.library,
                "push"
                if plan.pending
                else "merge"
                if plan.merge
                else "add"
                if plan.install
                else "installed",
            )
        )
        if plan.merge and plan.merge.omitted:
            current = current.select_sections(plan.merge.omitted)
        require(current == plan, "Git destination changed. Review the skill again.")
        message, commit, pushed = publish.apply(plan, push, ssh)
        if pushed and publish.ssh_url(plan.url):
            with self.db:
                self.db.execute(
                    "INSERT OR REPLACE INTO settings VALUES(?,?)",
                    ("push_ssh:" + digest(plan.url), json.dumps(ssh)),
                )
        publication = {
            "action": "Pushed" if pushed else "Committed",
            "pushed": pushed,
            "push_requested": push,
            "push_ssh": ssh,
            "push_ref": plan.ref,
            "upstream": plan.ref.removeprefix("refs/heads/") if pushed else None,
            "commit_url": publish.commit_link(plan.url, commit) if pushed else "",
            "message": message,
        }
        if plan.workspace:
            git_workspace.remember(self, plan, commit, publication)
            return message
        if plan.pending:
            fix = verification.history(self, plan.key)[0]
            require(fix["id"] == plan.pending.fix_id, "Refresh Discoveries to check the push.")
            verification.save(self, plan.key, {**fix, **publication})
            return message
        verification.installed(
            self,
            plan,
            content=plan.result,
            commit=commit,
            repository=str(plan.root),
            branch=plan.branch,
            remote_id=digest(plan.url) if plan.url else None,
            partial=bool(plan.merge and plan.merge.omitted),
            **publication,
        )
        return message

    def agent_configuration(self):
        require(self.config, "Choose a project.")
        self.configuration = configuration.Configuration(self)
        return self.configuration.listing()

    def configuration_detail(self, asset):
        if self.configuration is None:
            raise Problem("Refresh Agent Configuration.")
        return self.configuration.detail(self, asset)

    def preview_configuration(self, asset, sha256, draft):
        if self.configuration is None:
            raise Problem("Refresh Agent Configuration.")
        return self.configuration.preview(self, asset, sha256, draft)

    def save_configuration(self, token, acknowledgment=""):
        if self.configuration is None:
            raise Problem("Refresh Agent Configuration.")
        self.configuration.save(self, token, acknowledgment)
        self.configuration = None
        self.discard()

    def attach_configuration(self, key, version, asset):
        if self.configuration is None:
            raise Problem("Refresh Agent Configuration.")
        return self.configuration.attach(self, key, version, asset)

    def _harness_detail(self, key, version):
        detail = self.discovery(key)
        require(
            detail["version"] == version
            and (detail["assessment"] or {}).get("classification") == harnesses.CATEGORY,
            "Harness discovery changed. Refresh Discoveries.",
        )
        return detail

    def harness_library(self, key=None, version=None):
        examples = self._harness_detail(key, version)["examples"] if key else []
        return harnesses.listing(self, examples)

    def register_harness(self, path):
        # Only invoked by the native picker.
        return harnesses.register(self, path)

    def save_harness(self, key, file_id):
        source = review_files.resolve(
            self.db, self.home, self.config, file_id, key, harnesses.CATEGORY
        )
        return harnesses.register(self, source.folder / source.path, source.identity)

    def unregister_harness(self, harness_id):
        with self.db:
            self.db.execute("DELETE FROM harnesses WHERE id=?", (harness_id,))

    def harness_text(self, file_id, sha256, pattern=None):
        source = (
            review_files.resolve(
                self.db, self.home, self.config, file_id, pattern, harnesses.CATEGORY
            )
            if pattern
            else harnesses.resolve(self, file_id)
        )
        data = review_files.read(source)
        require(data["sha256"] == sha256, "Harness changed. Refresh before viewing it.")
        return data["text"]

    def attach_harness(self, key, version, harness_id, sha256):
        self._harness_detail(key, version)
        source = harnesses.resolve(self, harness_id)
        self.discard()
        return review_files.register(
            self.db,
            self.home,
            self.config,
            key,
            harnesses.CATEGORY,
            source.folder / source.path,
            expected=(source.identity, sha256),
        )

    def attach_file(self, key, version, path):
        detail = self.discovery(key)
        require(detail["version"] == version and detail["assessment"], "Refresh Discoveries.")
        self.discard()
        return review_files.register(
            self.db, self.home, self.config, key, detail["assessment"]["classification"], path
        )

    def detach_file(self, key, file_id):
        self.discard()
        with self.db:
            self.db.execute(
                "DELETE FROM review_files WHERE project=? AND source=? AND pattern=? AND id=?",
                (self.config["project"], self.config["source"], key, file_id),
            )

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

    def confirm_discovery(self, key, version, action, expected=None):
        require(
            isinstance(action, str) and 0 < len(action.strip()) <= 2000,
            "Enter a next step of up to 2,000 characters.",
        )
        self._save_decision(key, version, False, None, action.strip(), expected)

    def verify_discovery_fix(self, key, fix_id, outcome, note):
        verification.verify(self, key, fix_id, outcome, note)

    def resolve_discovery(self, key, version, resolved, registration=None):
        require(type(resolved) is bool, "Choose a resolution.")
        if resolved:
            report = discovery.assessment(self.db, self.config, key)
            rows = discovery.groups(self.db, self.config).get(key)
            sources = discovery.registry(self.db, self.home)
            require(
                rows and version == discovery.version(rows, sources, report),
                "Evidence changed. Refresh Discoveries.",
            )
            require(
                not report and registration and not verification.history(self, key),
                "A detected fix and successful verification are required.",
            )
        self._save_decision(key, version, resolved, registration, None)
        if (
            not resolved
            and (fixes := verification.history(self, key))
            and (fixes[0]["outcome"] in ("worked", "recurred") or fixes[0].get("auto_resolved"))
            and version == fixes[0]["version"]
            and not fixes[0].get("missing")
        ):
            verification.retest(self, key, fixes[0])

    def _save_decision(
        self, key, version, resolved, registration, action, expected=None, *, automatic=False
    ):
        sources = discovery.registry(self.db, self.home)
        rows = discovery.groups(self.db, self.config).get(key)
        report = discovery.assessment(self.db, self.config, key)
        require(
            rows and version == discovery.version(rows, sources, report),
            "Evidence changed. Refresh Discoveries.",
        )
        saved = discovery.decision(self.db, self.config, key)
        bucket, _, current = discovery.placement(saved, version, report, sources, rows)
        previous = current or (saved and (saved["action"] or saved["previous_action"]))
        if action:
            card = next(c for c in self.discoveries() if c["id"] == key)
            bucket, current = card["bucket"], card["action"]
            editing = expected is not None
            require(
                (bucket == "inbox" and expected == current if editing else bucket == "verify")
                and not discovery.feedback(self.db, self.config, key)[0]
                and report
                and report["version"] == version,
                "Evidence changed. Refresh Discoveries.",
            )
            # Keep the live resolution check even after the user edits its wording.
            registration = (
                saved["registration"]
                if editing and saved
                else discovery.registration_target(report, sources)
            )
            previous = None
        elif registration is not None:
            require(
                resolved
                and isinstance(registration, str)
                and discovery.registered(sources, registration),
                "Choose one available registered source.",
            )
        basis = discovery.basis(rows[0]["title"], report, sources)
        if not automatic:
            self.discard()
        with self.db:
            self.db.execute(
                """INSERT OR REPLACE INTO discovery_decisions
                   (project,source,pattern,version,resolved,registration,action,basis,decided,previous_action)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    self.config["project"],
                    self.config["source"],
                    key,
                    version,
                    resolved,
                    registration,
                    action,
                    basis,
                    datetime.now(UTC).isoformat(),
                    previous,
                ),
            )

    def _check_shared_step(self, key, step):
        card = next((c for c in self.discoveries() if c["id"] == key), None)
        require(
            card and card["bucket"] == "inbox" and step == card["action"],
            "The next step changed. Reopen the discovery before sharing it.",
        )

    def discussion(self, key, refs, step=None):
        self.discard()
        require(isinstance(refs, list) and 0 < len(refs) <= 8, "Choose one to eight examples.")
        detail = self.discovery(key)
        context = discussion.evidence(detail, refs)
        if step is not None:
            self._check_shared_step(key, step)
            context["inbox_step"] = step
        return self.prepare_discussion(key, refs, context, detail["sources"])

    def prepare_discussion(self, key, refs, context, sources):
        state, signature, _ = discussion.prepare(self.db, self.config, key, context, sources)
        token = secrets.token_hex(24)
        self.discussion_plan = discussion.Plan(
            token, key, list(refs), signature, state["context"], sources
        )
        return {**state, "token": token}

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
        if "inbox_step" in plan.context:
            self._check_shared_step(key, plan.context["inbox_step"])
            context["inbox_step"] = plan.context["inbox_step"]
        state, current, fingerprint = discussion.prepare(
            self.db, self.config, key, context, sources
        )
        require(current == signature, "Discussion context changed. Review it before sending.")
        settings = self.config["connection"]
        question = question.strip()
        data = model.request(
            settings, discussion.payload(state["context"], sources, question), discussion.PROMPT
        )
        result = self._send(settings, data)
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
        return self.discussion(key, refs, plan.context.get("inbox_step"))

    def discovery_request(self, key, refs, assess):
        self.refresh()
        detail = self.discovery(key)
        settings = self.config["connection"]
        prompt = discovery.ASSESS_PROMPT if assess else discovery.PROMPT
        context = discovery.context(detail, refs)
        data = model.request(settings, context, prompt)
        return (
            data,
            detail,
            digest([target(self.config), settings, detail["version"], detail["sources"], data]),
            context["examples"],
        )

    def preview_discovery(self, key, refs, assess=False):
        self.discard()
        require(isinstance(refs, list) and 0 < len(refs) <= 8, "Select up to eight examples.")
        require(
            type(assess) is bool and (not assess or len(refs) >= 2),
            "Choose at least two examples for an assessment.",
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
        data, detail, current, examples = self.discovery_request(key, refs, assess)
        require(current == signature, "Evidence changed. Review the request again.")
        settings = self.config["connection"]
        response = self._send(settings, data)
        category = (detail["assessment"] or {}).get("classification")
        if assess:
            report = discovery.validate_assessment(response, refs)
            if report is None:
                return None
            require(
                category not in discovery.CLASSES or report["classification"] == category,
                "Assessment changed the target category. Review the examples.",
            )
            require(
                not (detail["assessment"] or {}).get("new_asset") or report.get("new_asset"),
                "Assessment changed the creation proposal. Review the examples.",
            )
            proposals = discovery.new_skill_keys(self.db, self.config)
            if discovery.proposes_skill(report):
                proposals.add(key)
            with self.db:
                return discovery.save_assessment(
                    self.db,
                    self.config,
                    key,
                    report,
                    refs,
                    discovery.groups(self.db, self.config, proposals)[key],
                    detail["sources"],
                    now(),
                    examples,
                )
        result = discovery.validate(response, refs)
        if result is None:
            return None
        require(
            category not in discovery.CLASSES or result["classification"] == category,
            "Analysis changed the target category. Review the examples.",
        )
        diagnosis = {
            **result,
            "model": settings["model"],
            "created": now(),
            "version": detail["version"],
        }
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
        if action == "consolidate":
            return links.consolidation(self.db, self.config, self.home, key, sha256)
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
        backup = None
        if current["action"] == "consolidate":
            backup = links.consolidate(self.db, self.config, self.home, current)
            self.configuration = None
        else:
            links.apply(self.db, self.config, current)
        self.discard()
        return backup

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

    def file_target(self, key, pattern, category):
        source = review_files.resolve(self.db, self.home, self.config, key, pattern, category)
        return {
            **review_files.read(source),
            "target": {
                **target(self.config),
                "folder": str(source.folder),
                "scope": "file",
                "identity": source.identity,
                "classification": category,
                "pattern": pattern,
            },
        }

    def reviewed_target(self, review):
        if review["target"]["scope"] == "file":
            current = self.file_target(review["skill"], review["pattern"], review["classification"])
        else:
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
            {
                **{key: r[key] for key in keys},
                **(
                    {"pattern": r["pattern"]}
                    if r.get("pattern") and r["target"]["source"] == self.config["source"]
                    else {}
                ),
                "classification": r.get("classification", "Skill improvement"),
            }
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
                current = self.reviewed_target(r)
                expected = r["after"] if r["status"] == "applied" else r["before"]
                if current["text"] != expected or current["mode"] != r["mode"]:
                    errors.append("Working file or mode changed. Review again before writing.")
                    r["external"] = skills.diff(expected, current["text"], r["path"])
            except (Problem, OSError, UnicodeError):
                errors.append(
                    "The selected file is unavailable or changed. Check its attachment in Discoveries."
                    if r["target"]["scope"] == "file"
                    else "The original registered source is unavailable or changed. Check registration and start a new review."
                )
        if r["status"] in ("applied", "conflict"):
            r["reverse"] = skills.diff(r["after"], r["before"], r["path"])
        check = None
        if not errors and r["status"] in ("proposed", "accepted"):
            check = self.review_check(r).report
        return {
            "workflow": check,
            "review": r,
            "evidence": evidence,
            "errors": list(dict.fromkeys(errors)),
            "current": current,
        }

    def review_check(self, r):
        target = r["target"]
        folder = target["folder"] if target["scope"] == "file" else target["skills"]
        return configuration.checked_edit(
            self,
            Path(folder) / r["path"],
            r.get("classification"),
            r["before"],
            r["after"],
            r.get("lines"),
        )

    def draft_check(self, kind, key, signature):
        if kind == "manual" and self.configuration:
            check = self.configuration.draft_check(self, key)
        elif kind == "review":
            r = self.get(key)
            require(r["status"] in ("proposed", "accepted"), "Reopen the proposed change.")
            self.check_inputs(r)
            check = self.review_check(r)
        else:
            raise Problem("Preview a proposed edit first.")
        require(check.report["signature"] == signature, "Draft changed. Review the new diff.")
        return check

    def preview_workflow(self, kind, key, signature, include=False, goal=""):
        self.workflow_plan = None
        draft = (kind, key, signature)
        check = self.draft_check(*draft)
        settings = self.config["connection"]
        data = check.request(settings, include, goal)
        token = secrets.token_hex(24)
        self.workflow_plan = token, draft, dict(settings), data
        return {"token": token, "endpoint": settings["endpoint"], "data": data, "allowed": False}

    def analyse_workflow(self, token):
        plan, self.workflow_plan = self.workflow_plan, None
        if not plan or plan[0] != token or plan[2] != self.config.get("connection"):
            raise Problem("Preview the workflow check again.")
        _, draft, settings, data = plan
        self.draft_check(*draft)
        result = workflow.validate(self._send(settings, data))
        self.draft_check(*draft)
        return result

    def preview(self, refs, contrary, key, intent, origin=None):
        self.discard()
        require(
            intent in INTENTS and refs and set(contrary) < set(refs),
            "Choose an intention and at least one supporting turn.",
        )
        self.refresh()
        turns = self.evidence(refs)
        category = "Skill improvement"
        pattern = None
        if origin is not None:
            require(
                isinstance(origin, dict) and isinstance(origin.get("id"), str),
                "Choose a discovery.",
            )
            pattern = origin["id"]
            report = discovery.assessment(self.db, self.config, pattern)
            rows = discovery.groups(self.db, self.config).get(pattern, [])
            require(
                rows
                and discovery.version(
                    rows,
                    discovery.registry(self.db, self.home),
                    report,
                )
                == origin.get("version"),
                "Evidence changed. Refresh Discoveries.",
            )
            allowed_refs = {row[k] for row in rows[:8] for k in ("question", "answer", "ref")}
            require(set(refs) <= allowed_refs, "Choose evidence from the current discovery.")
            category = (report or {}).get("classification")
            require(
                category in discovery.CLASSES, "Reassess this discovery before reviewing a file."
            )
        is_file = category != "Skill improvement"
        selected = self.file_target(key, pattern, category) if is_file else self.skill(key)
        if origin is not None:
            require(
                selected["sha256"] == origin.get("sha256"),
                "The file changed. Reopen the review."
                if is_file
                else "The skill changed. Reopen the review.",
            )
        r: dict[str, Any] = {
            "classification": category,
            "id": secrets.token_hex(16),
            "created": now(),
            "target": selected["target"],
            "refs": refs,
            "contrary": contrary,
            "skill": key,
            "path": selected["path"],
            "name": selected["name"],
            "before": selected["text"],
            "mode": selected["mode"],
            "after": None,
            "intent": intent,
            "status": "exception",
            "outcome": "untested",
            "acceptance": None,
            "proposal": None,
            "checksums": {t["ref"]: t["checksum"] for t in turns},
        }
        if pattern and origin:
            r["pattern"] = pattern
            r["pattern_version"] = origin["version"]
        if not is_file:
            r["usage"] = self.skill_usage(selected, turns)
        if intent == "exception":
            return {"saved": self.save(r)["id"]}
        allowed = intent == "standing"
        context = {
            "intent": intent,
            "classification": category,
            "scope": "One user-selected file."
            if is_file
            else "Registered skill. Changes affect every project linked to this file.",
            "edits_allowed": allowed,
            ("file" if is_file else "skill"): selected["text"],
            "evidence": [
                {
                    "id": t["ref"],
                    "role": t["role"],
                    "contrary": t["ref"] in contrary,
                    **({} if is_file else {"source_signals": r["usage"][t["ref"]]}),
                    "text": t["text"],
                }
                for t in turns
            ],
        }
        if origin and origin.get("inbox_step") is not None:
            self._check_shared_step(pattern, origin["inbox_step"])
            context["inbox_step"] = origin["inbox_step"]
        if is_file and origin is not None and origin.get("lines") is not None:
            r["lines"] = origin["lines"]
            context["file"] = review_files.selection(selected["text"], r["lines"])
            context["selected_lines"] = r["lines"]
        if is_file and allowed:
            path = Path(selected["target"]["folder"]) / selected["path"]
            if scope := workflow.role(workflow.document(self.config, path)):
                context["workflow_scope"] = scope
            view = configuration.route_view(self, path, category, r.get("lines"))
            if view and view.paths:
                context["possible_routes"] = view.context()
                r["route_evidence"] = digest([view.context(), view.evidence])
        settings = self.config["connection"]
        prompt = guidance.compose(guidance.FILE if is_file else guidance.SKILL, context)
        data = model.request(settings, context, prompt)
        token = secrets.token_hex(24)
        self.previewed = (token, r, settings, data, allowed)
        return {"token": token, "endpoint": settings["endpoint"], "data": data, "allowed": allowed}

    def discard(self):
        self.workflow_plan = None
        self.publication = None
        self.install_plan = None
        self.previewed = None
        self.benchmark_plan = None
        self.scan_plan = None
        self.discussion_plan = None
        self.discovery_plan = None
        self.skill_draft_plan = None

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
        current = self.reviewed_target(r)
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
        if "route_evidence" in r:
            path = Path(r["target"]["folder"]) / r["path"]
            view = configuration.route_view(self, path, r["classification"], r.get("lines"))
            require(
                view and digest([view.context(), view.evidence]) == r["route_evidence"],
                "Workflow changed. Preview the request again.",
            )
        value = model.recommendation(self._send(settings, data), r["refs"], allowed)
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
        if "lines" in r:
            excerpt = review_files.selection(r["before"], r["lines"])
            require(
                p["old"].replace("\r\n", "\n") in excerpt.replace("\r\n", "\n"),
                "The proposed edit is outside the selected lines.",
            )
        r["after"] = skills.substitute(
            r["before"], p["old"], replacement, skill=r["target"]["scope"] != "file"
        )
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
            "Only a validated file edit can be decided."
            if r["target"]["scope"] == "file"
            else "Only a validated skill edit can be decided.",
        )
        if action == "reject":
            require(value.strip(), "Enter a reason for rejection.")
            r.update(status="rejected", reason=value)
        elif action == "revise":
            self.propose(r, value)
        elif action == "accept":
            self.check_inputs(r)
            check = self.review_check(r)
            check.confirm(value)
            r["workflow_signature"] = check.report["signature"]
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
            if r["target"]["scope"] == "file":
                path = Path(r["target"]["folder"]) / r["path"]
                if workflow.document(self.config, path) in guidance.LABELS:
                    reverse = workflow.check(self, path, original, desired)
                    require(not reverse.report["errors"], "Fix prompt assembly errors before undo.")
            current = self.reviewed_target(r)
            require(
                current["path"] == r["path"]
                and current["text"] == original
                and current["mode"] == r["mode"],
                "Working file changed. Inspect the reverse diff for manual recovery.",
            )
        else:
            current = self.check_inputs(r)
            check = self.review_check(r)
            if r.get("workflow_signature") or check.report["warnings"]:
                require(
                    r.get("workflow_signature") == check.report["signature"],
                    "Workflow context changed. Revise and accept the diff again.",
                )
            original, desired = r["before"], r["after"]
            r["result_digest"] = digest(desired.encode())
        r["status"] = "undoing" if undo else "applying"
        self.save(r)  # Durable intent and both byte strings before any working-tree write.
        try:
            if r["target"]["scope"] == "file":
                source = review_files.resolve(
                    self.db, self.home, self.config, r["skill"], r["pattern"], r["classification"]
                )
            else:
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
            current = self.reviewed_target(r)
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
        if state == "applied" and not undo and r.get("pattern_version"):
            verification.patch(self, r, r["pattern_version"])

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
        if r.get("pattern"):
            fixes = verification.history(self, r["pattern"])
            if not fixes:
                self.discoveries()
                fixes = verification.history(self, r["pattern"])
            require(
                fixes and fixes[0].get("review") == rid,
                "The fix changed. Review the current discovery.",
            )
            verification.verify(self, r["pattern"], fixes[0]["id"], outcome, note, ref, rid)
        self.save({**r, "outcome": outcome, "note": note, "follow_ref": ref})

    def delete(self, confirmation):
        require(
            confirmation == "DELETE", "Type DELETE to erase reviews and undo data for this project."
        )
        self.configuration = None
        with self.db:
            self.db.execute(
                "DELETE FROM configuration_versions WHERE project=?", (self.config["project"],)
            )
            self.db.execute(
                "DELETE FROM configuration_edits WHERE project=?", (self.config["project"],)
            )
            self.db.execute("DELETE FROM review_files WHERE project=?", (self.config["project"],))
            self.db.execute("DELETE FROM reviews WHERE project=?", (self.config["project"],))
            self.db.execute(
                "DELETE FROM discovery_fixes WHERE project=?", (self.config["project"],)
            )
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
                "DELETE FROM discovery_drafts WHERE project=?", (self.config["project"],)
            )
            self.db.execute(
                "DELETE FROM discovery_decisions WHERE project=?", (self.config["project"],)
            )
            self.db.execute("DELETE FROM discussions WHERE project=?", (self.config["project"],))
            self.db.execute("DELETE FROM discovery_runs WHERE project=?", (self.config["project"],))
            self.db.execute("DELETE FROM benchmarks WHERE project=?", (self.config["project"],))
            self.db.execute("DELETE FROM codex_usage WHERE project=?", (self.config["project"],))
            self.db.execute(
                "DELETE FROM discovery_ratings WHERE project=?", (self.config["project"],)
            )
            self.db.execute(
                "UPDATE discovery_schedule SET deferred=NULL WHERE project=?",
                (self.config["project"],),
            )
            if self.config.get("schedule", {}).get("mode") == "automatic":
                automatic.pause(
                    self.db,
                    self.config["project"],
                    "Reviews deleted. Check pending history before resuming.",
                )
            inventory.forget(self.db, self.config["project"])
        self.discard()

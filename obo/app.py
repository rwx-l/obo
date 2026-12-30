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
    auto_review,
    automatic,
    benchmark,
    codex,
    comparison,
    configuration,
    contracts,
    deployments,
    discovery,
    discussion,
    drafts,
    evaluation_watch,
    evolution,
    folders,
    guidance,
    harness_steps,
    harnesses,
    improvements,
    integration,
    integrity,
    inventory,
    journal,
    libraries,
    live_audit,
    model,
    outcomes,
    practice,
    review_files,
    self_improvement,
    semantics,
    skills,
    subscription,
    verification,
    workflow,
)
from . import discovery_harness as harness
from .common import Problem, digest, directory, require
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
            + auto_review.SCHEMA
            + automatic.SCHEMA
            + journal.SCHEMA
            + self_improvement.SCHEMA
            + practice.SCHEMA
            + integration.SCHEMA
            + outcomes.SCHEMA
            + live_audit.SCHEMA
            + benchmark.SCHEMA
            + comparison.SCHEMA
            + evaluation_watch.SCHEMA
            + subscription.SCHEMA
            + harnesses.SCHEMA
            + configuration.SCHEMA
            + review_files.SCHEMA
            + discussion.SCHEMA
            + inventory.SCHEMA
        )
        with directory(self.home) as fd:
            try:
                os.mkdir("skills", 0o700, dir_fd=fd)
            except FileExistsError:
                with directory(self.home / "skills") as child:
                    require(os.fstat(child).st_uid == os.getuid(), "Unsafe Library directory.")
        self.db.execute("PRAGMA secure_delete=ON")
        self.configuration: configuration.Configuration | None = None
        self.history = History(self.db)
        self.config = self.setting("active", {})
        with self.db:
            self._upgrade_discoveries()
        self.profiles = self.setting("projects", {})
        stale = set()
        retired = set()
        for profile in [self.config, *self.profiles.values()]:
            if "discovery" in profile:
                harness.validate(profile["discovery"])
            for key in ("skills", "previous_folder", "scope", "personal", "roots", "extra"):
                profile.pop(key, None)
            schedule = profile.get("schedule") or {}
            if schedule.get("experiments") in automatic.RETIRED:
                schedule["experiments"] = automatic.RETIRED[schedule["experiments"]]
                retired.add((profile["project"], profile["source"]))
            if not integration.applies(profile):
                # The installed guidance changed, for example after saving an adopted edit.
                profile.pop("guidance")
                stale.add((profile["project"], profile["source"]))
        with self.db:
            integration.retire_trials(self.db, now())
        if stale or retired:
            with self.db:
                self.db.executemany(
                    "INSERT OR REPLACE INTO settings VALUES(?,?)",
                    [("active", json.dumps(self.config)), ("projects", json.dumps(self.profiles))],
                )
                for project, source in sorted(retired):
                    journal.record(
                        self.db,
                        {"project": project, "source": source},
                        now(),
                        "settings",
                        "Experiment policy changed to Compare with model",
                        {
                            "reason": "Batch trials were retired. Supported changes are offered "
                            "for you to adopt, as before.",
                            "changes": {},
                        },
                    )
                for project, source in sorted(stale):
                    journal.record(
                        self.db,
                        {"project": project, "source": source},
                        now(),
                        "settings",
                        "Adopted guidance edits removed",
                        {
                            "reason": "The installed guidance changed, so the saved edits no "
                            "longer apply. Requests use the installed text.",
                            "changes": {},
                        },
                    )
        self.draft: dict[str, Any] = dict(self.config)
        self.previewed: tuple[str, dict[str, Any], dict[str, str], dict[str, Any], bool] | None = (
            None
        )
        self.install_plan: tuple[str, drafts.Install] | None = None
        self.active_scan: tuple[str, str, int] | None = None
        self.stop_scan = threading.Event()
        self.auditor = live_audit.Sampler()
        self.automatic_total = 0
        self.scan_plan: discovery.Plan | None = None
        self.harness_plan: tuple[str, str, dict[str, int], str | None] | None = None
        self.benchmark_plan: tuple[str, str] | None = None
        self.discussion_plan: discussion.Plan | None = None
        self.discovery_plan: (
            tuple[str, str, list[str], str, bool, list[dict[str, object]] | None] | None
        ) = None
        self.skill_draft_plan: tuple[str, str, list[str], str] | None = None
        self.step_request = None
        self.workflow_plan = None
        self.integrity_plan = None
        self.integrity_cache = {}
        self.integrity_summary = None
        self.report = None
        self.sender = sender
        self.cancel = threading.Event()
        self.progress = {"scanned": 0}
        self.recover()

    def close(self):
        self.auditor = live_audit.Sampler()
        self.db.close()
        self.guard.close()

    def setting(self, key, default):
        row = self.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def schedule_scope(self):
        schedule = self.config.get("schedule", {})
        if schedule.get("mode") == "notify" or automatic.scheduled(schedule):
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
            "skill_folder": str(self.home / "skills"),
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

    def configure(self, connection, schedule=None, check=None):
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
        # An optional second model for the practice case blind check.
        check = model.validate(check) if check else {}
        require(not check or cfg["connection"], "Connect a model before choosing a check model.")
        if check and check != cfg["connection"]:
            cfg["check"] = check
        else:
            cfg.pop("check", None)
        for worktree in cfg["worktrees"]:
            folders.worktree(Path(cfg["project"]), Path(worktree))
        return self.activate(cfg)

    def switch(self, project):
        require(project in self.profiles, "Unknown project.")
        if self.missing_folders(self.profiles[project]):
            return {"draft": self.start_project(project)}
        return self.activate(self.profiles[project])

    def activate(self, cfg):
        self.auditor = live_audit.Sampler()
        self.integrity_cache.clear()
        self.integrity_summary = None
        self.configuration = None
        profiles = {**self.profiles, cfg["project"]: cfg}
        with self.db:
            if not self.config or target(self.config) != target(cfg):
                self.history.clear()
            self.db.executemany(
                "INSERT OR REPLACE INTO settings VALUES(?,?)",
                [("active", json.dumps(cfg)), ("projects", json.dumps(profiles))],
            )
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
            discovery.upgrade_decisions(self.db, self.config)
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

    def overview(self):
        require(self.report, "Refresh project history first.")
        stamp = now()
        return {
            **outcomes.dashboard(self, stamp),
            "evaluations": evaluation_watch.panel(self.db, self.config),
        }

    def rate_execution(self, key, verdict):
        outcomes.rate(self.db, self.config, now(), key, verdict)
        return self.overview()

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

    def discovery_harness(self):
        require(self.config, "Choose a project first.")
        return comparison.panel(self.db, self.config, now())

    def harness_scope(self):
        return digest([self.scan_scope(), comparison.snapshot(self.config), comparison.SUITE])

    def preview_harness(self, version, settings):
        self.discard()
        require(
            version == comparison.snapshot(self.config)["version"], "Refresh the active harness."
        )
        values = harness.validate(settings)
        require(values != harness.effective(self.config), "Change at least one setting.")
        candidate = {**self.config, "discovery": values}
        preview = comparison.preview(self.config, candidate)
        token, adoption = secrets.token_hex(24), secrets.token_hex(24)
        self.harness_plan = (adoption, self.harness_scope(), values, token)
        return {**preview, "token": token, "adoption": adoption}

    def compare_harness(self, token):
        plan, self.harness_plan = self.harness_plan, None
        require(
            plan and token and token == plan[3] and plan[1] == self.harness_scope(),
            "Preview expired. Review the settings again.",
        )
        require(self.config["connection"], "Configure a model before comparing settings.")
        assert plan is not None
        self.stop_scan.clear()
        completed = 0

        def progress():
            nonlocal completed
            require(not self.stop_scan.is_set(), "Comparison stopped. No scores saved.")
            self.active_scan = (token, "waiting", completed)
            completed += 1

        try:
            result = comparison.run(
                self.config, {**self.config, "discovery": plan[2]}, self._send, progress, now()
            )
            require(not self.stop_scan.is_set(), "Comparison stopped. No scores saved.")
            comparison.save(self.db, self.config, result)
            self.harness_plan = (*plan[:3], None)
            return result
        finally:
            self.active_scan = None

    def adopt_harness(self, token):
        plan, self.harness_plan = self.harness_plan, None
        require(
            plan and token == plan[0] and plan[1] == self.harness_scope(),
            "Preview expired. Review the settings again.",
        )
        assert plan is not None
        cfg = {**self.config, "discovery": harness.validate(plan[2])}
        if cfg["discovery"] == harness.DEFAULTS:
            del cfg["discovery"]
        return self.adopt_configuration(cfg, "Discovery settings adopted")

    def adopt_configuration(self, cfg, title, details=None):
        """Activate Discovery settings or guidance and record the boundary for live follow-up."""
        before = comparison.snapshot(self.config)
        previous_scope = outcomes.identity(self.config)
        watches = self_improvement.watches(
            self.db, self.config, comparison.snapshot(cfg)["version"], now()
        )
        comparison.observe(self.db, self.config, now())
        restore_inventory = self.configuration is not None
        info = self.activate(cfg)
        if restore_inventory:
            self.agent_configuration()
        comparison.observe(self.db, self.config, now())
        after = comparison.snapshot(self.config)
        if before != after:
            with self.db:
                journal.record(
                    self.db,
                    self.config,
                    now(),
                    "settings",
                    title,
                    {
                        **(details or {}),
                        "tracking": {
                            "watches": watches,
                            "before": previous_scope,
                            "after": outcomes.identity(self.config),
                            "boundary": self.db.execute(
                                "SELECT coalesce(max(id),0) FROM discovery_executions"
                            ).fetchone()[0],
                        },
                        "baseline": before["version"],
                        "candidate": after["version"],
                        "changes": {
                            k: [before["settings"][k], v]
                            for k, v in after["settings"].items()
                            if before["settings"][k] != v
                        },
                    },
                )
        return info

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
            "requests": sum(map(len, benchmark.replay_batches(self.config))),
            "prompt": discovery.SCAN_PROMPT,
            "context": discovery.current_obo(),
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
        evaluate = cfg["schedule"].get("evaluate")
        if (
            not automatic.scheduled(cfg["schedule"])
            or self.missing_folders(cfg)
            or not cfg["connection"]
        ):
            return self.info()
        if resume:
            with self.db:
                automatic.pause(self.db, project, None)
        status, refs = automatic.evaluate(self.db, cfg, now())
        if status["paused"] or not status["remaining"]:
            return self._info(status)

        # Use the same snapshot, size limits and evidence checks as manual discovery.
        # Start with the oldest exchanges so a daily cap cannot starve older work.
        refs.reverse()
        try:
            if not unattended or not status["reason"]:
                if unattended and cfg["schedule"].get("review", "off") != "off":
                    auto_review.run_one(self, send, now)
                if evaluate and not self.automatic_total:
                    evaluation_watch.run_one(self, send, now)
                if cfg["schedule"].get("audit") and not self.automatic_total:
                    live_audit.run_one(self, send, now)
                if automatic.experiments(cfg["schedule"]) and not self.automatic_total:
                    _, state = self._improvement_cycle(*outcomes.location(cfg))
                    self_improvement.run_one(self, state, send, now)
                return self.info()
            plan, _ = discovery.preview(
                self.db,
                cfg,
                self.history,
                refs,
                True,
                "automatic",
                self.scan_scope(),
                max_parts=status["remaining"],
            )
            self.automatic_total = sum(len(part.refs) for part in plan.parts)
            # Keep the last pending ref until saved, so a short remainder can resume
            # even if it no longer meets the threshold that started the batch.
            self._run_scan(plan, send, status["reason"], refs[-1], queued=len(refs))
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
            "size": discovery.batch_size(self.config),
            "previous_limit": harness.effective(self.config)["previous_pattern_limit"],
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
        return digest(
            [target(self.config), self.config["connection"], harness.effective(self.config)]
        )

    def preview_scan(
        self, refs, include_previous=True, all_pending=False, recheck=False, assets=None
    ):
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
            require(selection["pending"], "No exchanges pending. Refresh Evolution.")
        self.scan_plan, preview = discovery.preview(
            self.db,
            self.config,
            self.history,
            selection["refs"] if selection else refs,
            include_previous,
            secrets.token_hex(24),
            self.scan_scope(),
            recheck=recheck,
            assets=configuration.discovery_assets(self, assets),
        )
        self.scan_plan.asset_selection = assets
        if selection and set(selection["refs"]) != set(refs):
            preview["selection"] = selection
        return preview

    def analyse_scan(self, token):
        plan, self.scan_plan = self.scan_plan, None
        if plan is None or plan.token != token:
            raise Problem("Preview expired. Review the request again.")
        self._run_scan(plan, self.sender)

    def _run_scan(self, plan, send, reason=None, deferred=None, *, queued=None):
        runtime = self.config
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
                data, context, rows, matches = discovery.prepare_part(
                    self.db,
                    runtime,
                    self.history,
                    part,
                    found | {k: v for k, v in plan.previous.items() if k not in found},
                    configuration.discovery_assets(self, plan.asset_selection),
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
                with outcomes.execution(
                    self.db,
                    runtime,
                    now(),
                    "scan",
                    data,
                    len(rows),
                    sampler=self.auditor,
                    automatic=bool(reason),
                    overflow=(queued or total) > completed + len(rows),
                ) as record:
                    result = self._send(runtime["connection"], data, send)
                    self.active_scan = (token, "saving", completed)
                    saved = completed + len(rows)
                    with self.db:
                        discovery.count_request(self.db, run, result)
                        labels = discovery.save_scan(
                            self.db,
                            runtime,
                            context,
                            rows,
                            matches,
                            result,
                            now(),
                            recheck=part.recheck,
                        )
                        if reason:
                            self.db.execute(
                                "UPDATE discovery_schedule SET paused=NULL,deferred=? WHERE project=?",
                                (
                                    None if deferred in part.refs else deferred,
                                    self.config["project"],
                                ),
                            )
                        combined = {**found, **labels}
                        discovery.update_run(
                            self.db,
                            run,
                            "complete" if saved == total else "running",
                            saved,
                            len(combined),
                        )
                    completed, found = saved, combined
                    record["refs"] = part.refs
                    outcomes.result(record, result, f"{len(labels)} findings", labels)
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
        cards = discovery.cards(self.db, self.config)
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
        entries = self.reviews()
        for entry in entries:
            if not pending_review(entry):
                continue
            review = self.get(entry["id"])
            matches = target(review["target"]) == target(
                self.config
            ) and verification.matches_review(self, review)
            reviews.append({**entry, "matches": matches})
        return {"cards": cards, "reviews": reviews, "entries": entries, "checked": now()}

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
        require(row, "Citation unavailable. Refresh Evolution.")
        return self._exchange(row)

    def discovery_bucket(self, key, version, report, rows):
        if discovery.feedback(self.db, self.config, key)[0]:
            return "dismissed"
        bucket, _, _ = discovery.placement(
            discovery.decision(self.db, self.config, key), version, report, rows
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
                text = skills.skill(source)["text"]
                instructions[skill_id] = discovery.instruction(text, tokens)
            except inventory.ERRORS:
                continue
        _, diagnosis = discovery.feedback(self.db, self.config, key)
        report = discovery.assessment(self.db, self.config, key)
        version = discovery.version(rows, report)
        bucket = self.discovery_bucket(key, version, report, rows)
        draft = drafts.saved(self.db, self.config, key, report)
        path = drafts.destination(self.home, draft["skill_draft"]) if draft else None
        # Older assessments can be the only record of an observation.
        legacy_observation = report.pop("observation", None) if report else None
        observation = rows[0]["observation"]
        if not observation and report and report["version"] == version:
            observation = legacy_observation
        return {
            "id": key,
            "examples": examples,
            "finding": {
                "observation": observation,
                "expected_behavior": rows[0]["expected_behavior"],
            }
            if observation
            else None,
            "assessment_limits": harness.limits(self.config, True),
            "diagnosis_limits": harness.limits(self.config, False),
            "instructions": instructions,
            "files": review_files.listing(
                self.db, self.home, self.config, key, (report or {}).get("classification"), tokens
            ),
            "assessment": report,
            "automatic_review": auto_review.status(self, key, version),
            "assessment_attempt": discovery.assessment_attempt(self.db, self.config, key, version),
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
            "skill_path": str(path) if path else None,
            "installed_draft": str(path)
            if path and drafts.matches(path, draft["skill_draft"])
            else None,
            "diagnosis": diagnosis,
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
        if not report.get("asset_context") and set(report["citations"]) <= set(refs):
            context["recommendation"] = report["recommendation"]
        settings = self.config["connection"]
        data = model.request(settings, context, guidance.compose(guidance.DRAFT, context))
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

    def preview_skill_install(self, key, version, text):
        self.install_plan = None
        plan = drafts.preview(self, key, version, text)
        token = secrets.token_hex(24)
        self.install_plan = (token, plan)
        return {"token": token, "path": str(plan.destination)}

    def install_skill_draft(self, token):
        pending, self.install_plan = self.install_plan, None
        if not pending or pending[0] != token:
            raise Problem("Installation preview expired. Review the draft again.")
        plan = pending[1]
        current = drafts.preview(self, plan.key, plan.version, plan.text)
        require(current == plan, "The destination changed. Review the draft again.")
        drafts.create(plan)
        verification.record(
            self,
            plan.key,
            plan.version,
            plan.destination,
            plan.text,
            "Saved to Library",
            draft=digest(plan.text.encode()),
        )
        self.discard()

    def evolution(self, project, source):
        _, state = self._improvement_cycle(project, source)
        return evolution.panel(self.db, self.config, state)

    def adopt_study(self, project, source, study):
        """Adopt a supported study Obo offered. Delegated adoption uses the same checks."""
        require((project, source) == outcomes.location(self.config), "Refresh the active project.")
        integration.approve(self, study, now())
        return self.evolution(project, source)

    def retire_practice(self, project, source, key):
        """Stop replaying one practice case. Recorded results stay in History."""
        require((project, source) == outcomes.location(self.config), "Refresh the active project.")
        practice.retire(self.db, self.config, key, now())
        return self.evolution(project, source)

    def restore_adoption(self, project, source, key):
        """Undo a change Self-Improvement adopted. Later changes to other values stay."""
        require((project, source) == outcomes.location(self.config), "Refresh the active project.")
        integration.restore(self, key, now())
        return self.evolution(project, source)

    def save_mandate(self, project, source, revision, goals):
        self.check_integrity(project, source)
        evolution.save(self.db, self.config, now(), revision, goals)
        return self.evolution(project, source)

    def check_improvements(self, project, source):
        return self._improvement_cycle(project, source)[0]

    def _improvement_cycle(self, project, source):
        summary = self.check_integrity(project, source)
        stamp = now()
        integration.maintain(self, stamp)
        review = improvements.review(self.db, self.config, stamp)
        state = evolution.observe(self.db, self.config, review, summary["counts"])
        state["audit"]["pending"] = self.auditor.pending()
        state["studies"] = self_improvement.observe(self.db, self.config, state)
        state["practice"] = practice.panel(self.db, self.config, state["version"], stamp)
        state["adoptions"] = integration.panel(self.db, self.config)
        return {**summary, "review": review}, state

    def check_integrity(self, project, source):
        require(
            project
            and (project, source) == (self.config.get("project"), self.config.get("source")),
            "Refresh the active project.",
        )
        # A background scan must not invalidate an editor or a pending preview.
        config = configuration.Configuration(self, track=False)
        version = digest(
            [
                {key: item["sha256"] for key, item in config.items.items()},
                {str(path): digest(code) for path, code in config.modules.items()},
                sorted(config.warnings),
            ]
        )
        if self.integrity_summary is None or self.integrity_summary["version"] != version:
            report = integrity.audit(config, self)
            self.integrity_summary = {
                "version": version,
                "created": now(),
                "assets": len(config.items),
                "variants": report["variants"],
                "warnings": len(config.warnings),
                "counts": dict(Counter(item["status"] for item in report["findings"])),
            }
        return self.integrity_summary

    def agent_configuration(self):
        require(self.config, "Choose a project.")
        self.configuration = configuration.Configuration(self)
        return {
            **self.configuration.listing(),
            "integrity": integrity.audit(self.configuration, self),
        }

    def preview_integrity(self, selection):
        self.integrity_plan = None
        data, context = integrity.request(self, selection)
        settings = dict(self.config["connection"])
        signature = digest([selection, settings, data])
        if signature in self.integrity_cache:
            return {"cached": self.integrity_cache[signature]}
        token = secrets.token_hex(24)
        self.integrity_plan = token, selection, settings, signature, context
        return {"token": token, "endpoint": settings["endpoint"], "data": data, "allowed": False}

    def analyse_integrity(self, token):
        plan, self.integrity_plan = self.integrity_plan, None
        if not plan or plan[0] != token or plan[2] != self.config.get("connection"):
            raise Problem("Preview the integrity review again.")
        _, selection, settings, signature, context = plan

        def current():
            data, _ = integrity.request(self, selection)
            require(
                digest([selection, settings, data]) == signature, "Evidence changed. Preview again."
            )
            return data

        result = integrity.validate(self._send(settings, current()), context, selection)
        current()
        if len(self.integrity_cache) >= 32:
            self.integrity_cache.pop(next(iter(self.integrity_cache)))
        self.integrity_cache[signature] = result
        return result

    def configuration_detail(self, asset):
        if self.configuration is None:
            raise Problem("Refresh the Library.")
        return self.configuration.detail(self, asset)

    def harness_step(self, step, trail):
        return harness_steps.Step(self, step, trail).detail()

    def preview_step_request(self, step, trail, version, goal, note=False):
        self.step_request = None
        current = harness_steps.Step(self, step, trail)
        require(current.version == version, harness_steps.REFRESH)
        data, context = current.request(goal, note)
        token = secrets.token_hex(24)
        settings = dict(self.config["connection"])
        self.step_request = token, step, trail, version, settings, data, context
        return {
            "token": token,
            "endpoint": settings["endpoint"],
            "data": data,
            "allowed": True,
            "harnessDraft": True,
        }

    def propose_step(self, token):
        plan, self.step_request = self.step_request, None
        if not plan or plan[0] != token or plan[4] != self.config.get("connection"):
            raise Problem("Preview the harness request again.")
        _, step, trail, version, settings, data, context = plan
        require(harness_steps.Step(self, step, trail).version == version, harness_steps.REFRESH)
        result = self._send(settings, data)
        current = harness_steps.Step(self, step, trail)
        require(current.version == version, harness_steps.REFRESH)
        proposal = current.proposal(result, context)
        if changes := proposal["changes"]:
            proposal["preview"] = self.preview_step(step, trail, version, changes)
        return proposal

    def preview_step(self, step, trail, version, changes):
        current = harness_steps.Step(self, step, trail)
        current.config.step_plan = None
        require(current.version == version, harness_steps.REFRESH)
        edits, warnings = current.edits(changes)
        token = secrets.token_hex(24)
        current.config.step_plan = token, step, trail, version, changes, edits, warnings
        return {
            "token": token,
            "warnings": warnings,
            "changes": current.comparison,
        }

    def save_step(self, token, acknowledged=False):
        config = self.configuration
        if not config or not config.step_plan or config.step_plan[0] != token:
            raise Problem("Preview the step changes again.")
        _, step, trail, version, changes, edits, warnings = config.step_plan
        require(
            not warnings or acknowledged is True, "Review the impact on this harness before saving."
        )
        config.step_plan = None
        current = harness_steps.Step(self, step, trail)
        require(
            current.version == version and current.edits(changes) == (edits, warnings),
            harness_steps.REFRESH,
        )
        configuration.apply_edits(self, config.context, edits)
        self.configuration = None
        self.discard()

    def preview_configuration(self, asset, sha256, draft):
        if self.configuration is None:
            raise Problem("Refresh the Library.")
        return self.configuration.preview(self, asset, sha256, draft)

    def save_configuration(self, token, acknowledgment=""):
        if self.configuration is None:
            raise Problem("Refresh the Library.")
        self.configuration.save(self, token, acknowledgment)
        self.configuration = None
        self.discard()

    def preview_study_guidance(self, study):
        """Prepare the Library edit for a supported guidance study. Saving stays manual."""
        require(self.config, "Choose a project.")
        name, after = self_improvement.adoption(self.db, self.config, study)
        self.configuration = configuration.Configuration(self)
        matches = [
            item
            for item in self.configuration.items.values()
            if item["origin"] == "Project"
            and not item["symbol"]
            and Path(item["absolute"]).as_posix().endswith("/obo/agent/" + name)
        ]
        require(
            matches,
            "Installed Obo guidance is read-only. Open an Obo checkout as the project to apply "
            "this edit.",
        )
        require(len(matches) == 1, "Several Obo checkouts contain this file. Narrow the project.")
        (item,) = matches
        before, _ = self.configuration.current(self, item["id"])
        require(
            before == guidance.SOURCES[name],
            "This checkout's copy differs from the guidance Obo tested. Run Obo from this "
            "checkout or apply the edit manually.",
        )
        return {
            **self.configuration.preview(self, item["id"], item["sha256"], after),
            "file": name,
        }

    def attach_configuration(self, key, version, asset):
        if self.configuration is None:
            raise Problem("Refresh the Library.")
        return self.configuration.attach(self, key, version, asset)

    def _harness_detail(self, key, version):
        detail = self.discovery(key)
        require(
            detail["version"] == version
            and (detail["assessment"] or {}).get("classification") == harnesses.CATEGORY,
            "Harness discovery changed. Refresh Evolution.",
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

    def harness_behavior(self, file_id, sha256, pattern=None):
        source = (
            review_files.resolve(
                self.db, self.home, self.config, file_id, pattern, harnesses.CATEGORY
            )
            if pattern
            else harnesses.resolve(self, file_id)
        )
        data = review_files.read(source)
        require(data["sha256"] == sha256, "Harness changed. Refresh before viewing it.")
        return semantics.analyse(source.path, data["text"])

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
        require(detail["version"] == version and detail["assessment"], "Refresh Evolution.")
        self.discard()
        return review_files.register(
            self.db, self.home, self.config, key, detail["assessment"]["classification"], path
        )

    def detach_file(self, key, file_id):
        self.discard()
        with self.db:
            removed = self.db.execute(
                "DELETE FROM review_files WHERE project=? AND source=? AND pattern=? AND id=?",
                (self.config["project"], self.config["source"], key, file_id),
            )
            if removed.rowcount and (saved := discovery.decision(self.db, self.config, key)):
                auto_review.remember(
                    self,
                    {"id": key, "version": saved["version"]},
                    detached=True,
                    reason="File detached. Choose a file to resume automatic review.",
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

        outcomes.action(self, now(), "Dismissed" if dismissed else "Restored", key)

    def confirm_discovery(self, key, version, action, expected=None):
        require(
            isinstance(action, str) and 0 < len(action.strip()) <= 2000,
            "Enter a next step of up to 2,000 characters.",
        )
        self._save_decision(key, version, False, action.strip(), expected)
        outcomes.action(self, now(), "Edited step" if expected is not None else "Confirmed", key)

    def verify_discovery_fix(self, key, fix_id, outcome, note):
        verification.verify(self, key, fix_id, outcome, note)
        outcomes.action(self, now(), outcome, key)

    def resolve_discovery(self, key, version, resolved):
        require(type(resolved) is bool, "Choose a resolution.")
        if resolved:
            report = discovery.assessment(self.db, self.config, key)
            rows = discovery.groups(self.db, self.config).get(key)
            require(
                rows and version == discovery.version(rows, report),
                "Evidence changed. Refresh Evolution.",
            )
            raise Problem("A detected fix and successful verification are required.")
        self._save_decision(key, version, False, None)
        outcomes.action(self, now(), "Reopened", key)
        if (
            not resolved
            and (fixes := verification.history(self, key))
            and not fixes[0].get("judgment")
            and (fixes[0]["outcome"] in ("worked", "recurred") or fixes[0].get("auto_resolved"))
            and version == fixes[0]["version"]
            and not fixes[0].get("missing")
        ):
            verification.retest(self, key, fixes[0])

    def _save_decision(self, key, version, resolved, action, expected=None):
        rows = discovery.groups(self.db, self.config).get(key)
        report = discovery.assessment(self.db, self.config, key)
        require(
            rows and version == discovery.version(rows, report),
            "Evidence changed. Refresh Evolution.",
        )
        saved = discovery.decision(self.db, self.config, key)
        bucket, _, current = discovery.placement(saved, version, report, rows)
        previous = current or (saved and (saved["action"] or saved["previous_action"]))
        if action:
            card = next(c for c in self.discoveries() if c["id"] == key)
            bucket, current = card["bucket"], card["action"]
            editing = expected is not None
            require(
                (bucket == "inbox" and expected == current if editing else bucket == "verify")
                and not discovery.feedback(self.db, self.config, key)[0]
                and report
                # A user can supply their own step for the current evidence even when
                # the previous recommendation is stale. Never infer a missing category.
                and report.get("classification") in discovery.CLASSES,
                "Evidence changed. Refresh Evolution.",
            )
            previous = None
        basis = discovery.basis(rows[0]["title"], report)
        self.discard()
        with self.db:
            self.db.execute(
                "DELETE FROM automatic_reviews WHERE project=? AND source=? AND pattern=?",
                (self.config["project"], self.config["source"], key),
            )
            self.db.execute(
                """INSERT OR REPLACE INTO discovery_decisions
                   (project,source,pattern,version,resolved,action,basis,decided,previous_action)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (
                    self.config["project"],
                    self.config["source"],
                    key,
                    version,
                    resolved,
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

    def discussion(self, key, refs, step=None, assets=None):
        self.discard()
        require(isinstance(refs, list) and 0 < len(refs) <= 8, "Choose one to eight examples.")
        detail = self.discovery(key)
        context = discussion.evidence(detail, refs, configuration.discovery_assets(self, assets))
        if step is not None:
            self._check_shared_step(key, step)
            context[guidance.STEP_FIELD] = step
        return self.prepare_discussion(key, refs, context, assets)

    def _discussion_context(self, key, context):
        return discussion.prepare(
            self.db,
            self.config,
            key,
            context,
            measure_to=len(comparison.discussion_history(self.config)),
        )

    def prepare_discussion(self, key, refs, context, assets):
        state, signature, _ = self._discussion_context(key, context)
        state.pop("history_fit", None)
        token = secrets.token_hex(24)
        self.discussion_plan = discussion.Plan(
            token, key, list(refs), signature, state["context"], assets
        )
        return {**state, "token": token}

    def preview_discussion(self, token, question):
        plan = self.discussion_plan
        if plan is None or plan.token != token:
            raise Problem("Discussion expired. Reopen it to review the context.")
        require(isinstance(question, str) and len(question) <= 8000, "Invalid message.")
        return discussion.payload(plan.context, question.strip())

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
        context = discussion.evidence(
            detail, refs, configuration.discovery_assets(self, plan.asset_selection)
        )
        if guidance.STEP_FIELD in plan.context:
            self._check_shared_step(key, plan.context[guidance.STEP_FIELD])
            context[guidance.STEP_FIELD] = plan.context[guidance.STEP_FIELD]
        state, current, fingerprint = self._discussion_context(key, context)
        require(current == signature, "Discussion context changed. Review it before sending.")
        settings = self.config["connection"]
        question = question.strip()
        data = model.request(
            settings, discussion.payload(state["context"], question), state["prompt"]
        )
        with outcomes.execution(
            self.db,
            self.config,
            now(),
            "discussion",
            data,
            len(refs),
            pattern=key,
            sampler=self.auditor,
        ) as record:
            result = self._send(settings, data)
            discussion.save(self.db, self.config, key, fingerprint, now(), question, result)
            if "history_fit" in state:
                record["history_fit"] = state["history_fit"]
            outcomes.result(record, result, "Reply saved")
        return self.prepare_discussion(key, refs, context, plan.asset_selection)

    def clear_discussion(self, token):
        plan = self.discussion_plan
        if plan is None or plan.token != token:
            raise Problem("Discussion expired. Reopen it before clearing.")
        key, refs = plan.key, plan.refs
        self.auditor.discard_discussions()
        with self.db:
            self.db.execute(
                "DELETE FROM discussions WHERE project=? AND source=? AND pattern=?",
                (self.config["project"], self.config["source"], key),
            )
        return self.discussion(
            key, refs, plan.context.get(guidance.STEP_FIELD), plan.asset_selection
        )

    def discovery_request(self, key, refs, assess, assets=None):
        self.refresh()
        detail = self.discovery(key)
        settings = self.config["connection"]
        context = discovery.context(detail, refs, configuration.discovery_assets(self, assets))
        prompt = guidance.compose(
            harness.PROMPTS["assessment" if assess else "diagnosis"],
            context,
            sources=harness.sources(self.config),
        )
        data = model.request(settings, context, prompt)
        return (
            data,
            detail,
            digest([target(self.config), settings, detail["version"], data]),
            context,
        )

    def preview_discovery(self, key, refs, assess=False, assets=None):
        self.discard()
        low, high = harness.limits(self.config, assess)
        require(
            isinstance(refs, list) and type(assess) is bool and low <= len(refs) <= high,
            "Choose at least two examples for an assessment."
            if assess and low == 2 and isinstance(refs, list) and len(refs) < 2
            else f"Select {low} to {high} examples.",
        )
        data, _, signature, _ = self.discovery_request(key, refs, assess, assets)
        token = secrets.token_hex(24)
        self.discovery_plan = (token, key, list(refs), signature, assess, assets)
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
        _, key, refs, signature, assess, assets = plan
        data, detail, current, context = self.discovery_request(key, refs, assess, assets)
        require(current == signature, "Evidence changed. Review the request again.")
        settings = self.config["connection"]
        category = (detail["assessment"] or {}).get("classification")
        if assess:
            try:
                with outcomes.execution(
                    self.db,
                    self.config,
                    now(),
                    "assessment",
                    data,
                    len(refs),
                    pattern=key,
                    sampler=self.auditor,
                ) as record:
                    response = self._send(settings, data)
                    report = self._assess_discovery(key, refs, detail, context, response)
                    outcomes.result(
                        record, response, "Assessed" if report else "Insufficient evidence"
                    )
                    return report
            except Problem as exc:
                discovery.record_attempt(
                    self.db, self.config, key, detail["version"], now(), str(exc)
                )
                raise
        with outcomes.execution(
            self.db,
            self.config,
            now(),
            "diagnosis",
            data,
            len(refs),
            pattern=key,
            sampler=self.auditor,
        ) as record:
            response = self._send(settings, data)
            result = discovery.validate(response, refs)
            if result is None:
                outcomes.result(record, response, "No finding")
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
            if context.get("current_assets"):
                diagnosis["asset_context"] = digest(context["current_assets"])
            with self.db:
                self.db.execute(
                    """INSERT INTO discovery_feedback(project,source,pattern,diagnosis) VALUES(?,?,?,?)
                       ON CONFLICT(project,source,pattern) DO UPDATE SET diagnosis=excluded.diagnosis""",
                    (self.config["project"], self.config["source"], key, json.dumps(diagnosis)),
                )
            outcomes.result(record, response, "Diagnosed")
            return diagnosis

    def _assess_discovery(self, key, refs, detail, context, response):
        category = (detail["assessment"] or {}).get("classification")
        report = discovery.validate_assessment(response, refs)
        if report is None:
            discovery.record_attempt(self.db, self.config, key, detail["version"], now())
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
                now(),
                context["examples"],
                assets=context.get("current_assets"),
            )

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

    def deployments(self):
        return deployments.matrix(self.db, self.profiles, self.home)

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
        source = libraries.resolve(self.home, key)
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
        require(
            current["target"] == original,
            "Project or local file changed. Start a new review.",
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
                    "The selected file is unavailable or changed. Check its attachment in Evolution."
                    if r["target"]["scope"] == "file"
                    else "The original file is unavailable or changed. Start a new review."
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

    def preview_workflow(self, kind, key, signature, include=False, goal="", diagram=False):
        self.workflow_plan = None
        draft = (kind, key, signature)
        check = self.draft_check(*draft)
        settings = self.config["connection"]
        data = check.request(settings, include, goal, diagram)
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

    @staticmethod
    def review_record(selected, key, category, turns, intent, contrary) -> dict[str, Any]:
        return {
            "classification": category,
            "id": secrets.token_hex(16),
            "created": now(),
            "target": selected["target"],
            "refs": [t["ref"] for t in turns],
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
                    report,
                )
                == origin.get("version"),
                "Evidence changed. Refresh Evolution.",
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
        r = self.review_record(selected, key, category, turns, intent, contrary)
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
            else "Local Library skill. Project copies stay unchanged.",
            contracts.EDITS: allowed,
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
            context[guidance.STEP_FIELD] = origin["inbox_step"]
        start, end = 0, len(selected["text"])
        if is_file and origin is not None and origin.get("lines") is not None:
            r["lines"] = origin["lines"]
            start, end = review_files.selection_span(selected["text"], r["lines"])
            context["file"] = selected["text"][start:end]
            context[contracts.LINES] = r["lines"]
        if category == "Harness improvement" and origin is not None:
            include = origin.get("diagram", False)
            require(type(include) is bool, "Choose whether to include the diagram.")
            parts = review_files.review_parts(selected["text"], start, end)
            if len(parts) > 1:
                r["diagram"] = include
                if not include:
                    require(
                        any(part.strip() for part in parts[::2]),
                        "The selection contains only a diagram. Include it or change the range.",
                    )
                    context["file"] = review_files.without_diagrams(parts)
        if is_file and allowed:
            path = Path(selected["target"]["folder"]) / selected["path"]
            if scope := workflow.role(workflow.document(self.config, path)):
                context[contracts.SCOPE] = scope
            view = configuration.route_view(self, path, category, r.get("lines"))
            if view and view.paths:
                context[guidance.ROUTES_FIELD] = view.context()
                r["route_evidence"] = digest([view.context(), view.evidence])
        settings = self.config["connection"]
        prompt = guidance.compose(guidance.FILE if is_file else guidance.SKILL, context)
        data = model.request(settings, context, prompt)
        token = secrets.token_hex(24)
        self.previewed = (token, r, settings, data, allowed)
        return {
            "token": token,
            "endpoint": settings["endpoint"],
            "data": data,
            "allowed": allowed,
            **({"diagram": r["diagram"]} if "diagram" in r else {}),
        }

    def discard(self):
        self.integrity_plan = None
        self.step_request = None
        self.workflow_plan = None
        self.install_plan = None
        self.previewed = None
        self.benchmark_plan = None
        self.harness_plan = None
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
        if r.get("automatic") and r["intent"] == "standing":
            self._check_shared_step(r["pattern"], r["confirmed_step"])
            saved = discovery.decision(self.db, self.config, r["pattern"])
            require(
                saved
                and saved["decided"] == r["confirmation"]
                and saved["version"] == r["pattern_version"],
                "The confirmed improvement changed. Start a new review.",
            )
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
        return self.save_proposal(r, settings, value)

    def save_proposal(self, r, settings, value):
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
        if r.get("diagram") is False:
            require(
                review_files.review_parts(r["before"])[1::2]
                == review_files.review_parts(r["after"])[1::2],
                "The proposed edit changes an excluded diagram. Review the file again.",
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
        if r.get("pattern"):
            outcomes.action(self, now(), action, r["pattern"])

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
                source = libraries.resolve(self.home, r["skill"])
            require(
                source.identity == current["target"]["identity"] and source.path == r["path"],
                "Local file changed.",
            )
            skills.write(source, original, desired, r["mode"])
        finally:
            self.reconcile(r)
        require(
            r["status"] == ("undone" if undo else "applied"),
            "Write could not be verified. Inspect the working file.",
        )

        if r.get("pattern"):
            outcomes.action(self, now(), r["status"], r["pattern"])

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
            outcomes.action(self, now(), outcome, r["pattern"])
        self.save({**r, "outcome": outcome, "note": note, "follow_ref": ref})

    def delete(self, confirmation):
        require(
            confirmation == "DELETE", "Type DELETE to erase reviews and undo data for this project."
        )
        self.auditor = live_audit.Sampler()
        self.configuration = None
        self.integrity_cache.clear()
        self.integrity_summary = None
        with self.db:
            self.db.execute(
                "DELETE FROM configuration_versions WHERE project=?", (self.config["project"],)
            )
            self.db.execute(
                "DELETE FROM diagram_baselines WHERE project=?", (self.config["project"],)
            )
            self.db.execute(
                "DELETE FROM configuration_edits WHERE project=?", (self.config["project"],)
            )
            self.db.execute("DELETE FROM review_files WHERE project=?", (self.config["project"],))
            self.db.execute(
                "DELETE FROM automatic_reviews WHERE project=?", (self.config["project"],)
            )
            self.db.execute(
                "DELETE FROM improvement_studies WHERE project=?", (self.config["project"],)
            )
            self.db.execute("DELETE FROM practice_cases WHERE project=?", (self.config["project"],))
            self.db.execute("DELETE FROM adoptions WHERE project=?", (self.config["project"],))
            self.db.execute(
                "DELETE FROM evolution_events WHERE project=?", (self.config["project"],)
            )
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
                "DELETE FROM discovery_attempts WHERE project=?", (self.config["project"],)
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
            self.db.execute(
                "DELETE FROM discussion_trials WHERE project=?", (self.config["project"],)
            )
            self.db.execute("DELETE FROM discussions WHERE project=?", (self.config["project"],))
            self.db.execute("DELETE FROM discovery_runs WHERE project=?", (self.config["project"],))
            self.db.execute(
                "DELETE FROM discovery_executions WHERE project=?", (self.config["project"],)
            )
            self.db.execute(
                "DELETE FROM discovery_actions WHERE project=?", (self.config["project"],)
            )
            self.db.execute(
                "DELETE FROM discovery_pilots WHERE project=?", (self.config["project"],)
            )
            self.db.execute(
                "DELETE FROM harness_versions WHERE project=?", (self.config["project"],)
            )
            self.db.execute(
                "DELETE FROM harness_comparisons WHERE project=?", (self.config["project"],)
            )
            self.db.execute(
                "DELETE FROM evaluation_watch WHERE project=?", (self.config["project"],)
            )
            self.db.execute(
                "DELETE FROM discovery_audits WHERE project=?", (self.config["project"],)
            )
            self.db.execute("DELETE FROM benchmarks WHERE project=?", (self.config["project"],))
            self.db.execute("DELETE FROM codex_usage WHERE project=?", (self.config["project"],))
            self.db.execute(
                "DELETE FROM discovery_ratings WHERE project=?", (self.config["project"],)
            )
            self.db.execute(
                "UPDATE discovery_schedule SET deferred=NULL WHERE project=?",
                (self.config["project"],),
            )
            schedule = self.config.get("schedule", {})
            if automatic.scheduled(schedule):
                automatic.pause(
                    self.db,
                    self.config["project"],
                    "Reviews deleted. Check pending history before resuming.",
                )
            inventory.forget(self.db, self.config["project"])
        self.discard()

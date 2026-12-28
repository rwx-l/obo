"""Search only completed visible messages. Keep instruction metadata in a separate index."""

import hashlib
import json
import os
import re
import sqlite3
import sys
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from . import discovery, signals
from .common import Problem, digest, directory, open_regular, require

if sys.version_info >= (3, 14):
    from compression import zstd
else:
    from backports import zstd

SCHEMA = """
CREATE TABLE IF NOT EXISTS instruction_events(path TEXT, line INTEGER, cwd TEXT, data TEXT);
CREATE INDEX IF NOT EXISTS events_by_line ON instruction_events(path,line);
CREATE INDEX IF NOT EXISTS events_by_source ON instruction_events(json_extract(data,'$.path'))
 WHERE json_extract(data,'$.event') IS NOT 'Listed';
CREATE TABLE IF NOT EXISTS sources(
 path TEXT PRIMARY KEY, inode TEXT, pos INTEGER, lines INTEGER, prefix TEXT,
 session TEXT, family TEXT, warnings INTEGER, pending INTEGER, running INTEGER,
 reason TEXT, mirrors INTEGER, compacted INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS turns(
 id INTEGER PRIMARY KEY, ref TEXT UNIQUE, path TEXT, pos INTEGER, line INTEGER,
 session TEXT, native TEXT, role TEXT, stamp TEXT, checksum TEXT);
CREATE INDEX IF NOT EXISTS by_session ON turns(path, pos);
CREATE INDEX IF NOT EXISTS by_reply ON turns(path,line) WHERE role='assistant';
CREATE VIRTUAL TABLE IF NOT EXISTS words USING fts5(body, content='', contentless_delete=1);
"""
PAGE = 40


def record(raw):
    obj = json.loads(raw)
    p = obj["payload"]
    if not isinstance(obj["type"], str) or not isinstance(p, dict):
        raise TypeError
    return obj["type"], p, obj.get("timestamp", "")


def message(payload):
    kind = payload.get("type")
    if kind == "item_completed":
        item = payload["item"]
        role = {"UserMessage": "user", "AgentMessage": "assistant"}.get(item["type"])
        if role is None:
            return None
        text = "\n".join(
            chunk["text"] for chunk in item["content"] if chunk["type"] in ("text", "Text")
        )
        native = item.get("id")
        family = "items"
    elif kind in ("user_message", "agent_message"):
        role = "user" if kind == "user_message" else "assistant"
        text = payload["message"]
        native = payload.get("item_id") or payload.get("id")
        family = "messages"
    else:
        return None
    if not isinstance(text, str) or not isinstance(native, (str, type(None))):
        raise TypeError
    text.encode()
    if text.strip():
        return family, role, native, text
    return None


def in_scope(cwd, roots):
    if not isinstance(cwd, str) or not Path(cwd).is_absolute():
        return False
    # Reject parent traversal and paths that escape via a symlink.
    if ".." in Path(cwd).parts or not any(Path(cwd).is_relative_to(root) for root in roots):
        return False
    path = Path(cwd).resolve()
    return any(path.is_relative_to(root) for root in roots)


def check_header(state, kind, p, roots):
    if state["lines"] == 1 and kind != "session_meta":
        state["reason"] = "Missing session metadata"
    if kind == "session_meta":
        sid = p.get("id") or p.get("session_id")
        workspace_roots = p.get("runtime_workspace_roots", [])
        if p.get("thread_source") == "guardian_review":
            state["reason"] = "Internal Codex approval review"
        elif (
            state["lines"] != 1
            or not isinstance(sid, str)
            or not sid
            or p.get("session_id", sid) != sid
        ):
            state["reason"] = "Ambiguous metadata"
        elif not in_scope(p.get("cwd"), roots):
            state["reason"] = "Outside project"
        elif not isinstance(workspace_roots, list) or not all(
            in_scope(w, roots) for w in workspace_roots
        ):
            state["reason"] = "Mixed or unknown project"
        else:
            sid.encode()
            state["session"] = sid
    elif kind == "turn_context" and not in_scope(p.get("cwd"), roots):
        state["reason"] = "Mixed or unknown project"
    if kind == "event_msg":
        if p.get("type") == "task_started":
            state["running"] = 1
        if p.get("type") in ("task_complete", "turn_aborted"):
            state["running"] = 0
        if p.get("thread_id", state["session"]) != state["session"]:
            state["reason"] = "Mixed session IDs"
    if kind == "compacted" or (
        kind == "event_msg"
        and (
            p.get("type") == "context_compacted"
            or (p.get("type") == "item_completed" and p["item"]["type"] == "ContextCompaction")
        )
    ):
        state["compacted"] = state["lines"]
    if kind == "response_item" and p.get("type") == "message":
        state["mirrors"] = 1


@contextmanager
def open_rollout(path):
    # Index and seek in JSONL bytes, even when the underlying file is compressed.
    with directory(path.parent) as fd, open_regular(fd, path.name) as raw:
        if path.name.endswith(".jsonl.zst"):
            try:
                with zstd.open(raw, "rb") as stream:
                    yield stream
            except (EOFError, zstd.ZstdError) as exc:
                raise OSError("Invalid Zstandard rollout") from exc
        else:
            yield raw


def prefix_hash(stream, count):
    # Reading the prefix catches even same-inode edits followed by appends.
    hasher = hashlib.sha256()
    while count:
        data = stream.read(min(count, 1024 * 1024))
        if not data:
            return None  # The source shrank. Reindex from the beginning.
        hasher.update(data)
        count -= len(data)
    return hasher


class History:
    def __init__(self, db):
        require(sqlite3.sqlite_version_info >= (3, 43, 0), "SQLite 3.43 or newer is required.")
        try:
            upgrade = (
                db.execute(
                    "SELECT count(*) FROM sqlite_master WHERE type='table' AND name='instruction_events'"
                ).fetchone()[0]
                != 1
            )
            db.executescript(SCHEMA + discovery.INDEX)
            if "compacted" not in {r[1] for r in db.execute("PRAGMA table_info(sources)")}:
                db.execute("ALTER TABLE sources ADD COLUMN compacted INTEGER DEFAULT 0")
                # Preserve indexed evidence for decision migration until the next refresh.
                with db:
                    db.execute("UPDATE sources SET prefix=''")
            run_columns = {r[1] for r in db.execute("PRAGMA table_info(discovery_runs)")}
            for column in ("requests", "metered", "inputs", "outputs"):
                if column not in run_columns:
                    db.execute(f"ALTER TABLE discovery_runs ADD COLUMN {column} INTEGER")
            if "trigger_reason" not in run_columns:
                db.execute("ALTER TABLE discovery_runs ADD COLUMN trigger_reason TEXT")
            scan_columns = {r[1] for r in db.execute("PRAGMA table_info(discovery_scans)")}
            for column in ("classification", "observation", "expected_behavior"):
                if column not in scan_columns:
                    db.execute(f"ALTER TABLE discovery_scans ADD COLUMN {column} TEXT")
            columns = {r[1] for r in db.execute("PRAGMA table_info(discovery_decisions)")}
            for column in ("action", "basis", "decided", "recurrence", "previous_action"):
                if column not in columns:
                    db.execute(f"ALTER TABLE discovery_decisions ADD COLUMN {column} TEXT")
            if "completed" not in run_columns:
                db.execute("ALTER TABLE discovery_runs ADD COLUMN completed INTEGER DEFAULT 0")
                db.execute("UPDATE discovery_runs SET completed=size WHERE state='complete'")
                db.commit()
        except sqlite3.OperationalError as exc:
            raise Problem("SQLite with FTS5 contentless-delete is required.") from exc
        self.db = db
        # Reparse old checkpoints once to populate all derived indexes.
        if upgrade:
            with db:
                self.clear()

    def clear(self, path=None):
        if path is None:
            self.db.execute("DELETE FROM instruction_events")
            self.db.execute("DELETE FROM words")
            self.db.execute("DELETE FROM turns")
            self.db.execute("DELETE FROM sources")
        else:
            self.db.execute(
                "DELETE FROM words WHERE rowid IN (SELECT id FROM turns WHERE path=?)", (path,)
            )
            self.db.execute("DELETE FROM instruction_events WHERE path=?", (path,))
            self.db.execute("DELETE FROM turns WHERE path=?", (path,))
            self.db.execute("DELETE FROM sources WHERE path=?", (path,))

    def add(self, state, start, stamp, body):
        family, role, native, text = body
        if state["family"] and state["family"] != family:
            # Don't guess whether interleaved event dialects are mirrors.
            state["reason"] = "Mixed message formats"
            return
        state["family"] = family
        checksum = digest([role, stamp, native, text])
        ref = digest([state["path"], state["session"], start, checksum])
        item = self.db.execute(
            "INSERT INTO turns VALUES(NULL,?,?,?,?,?,?,?,?,?)",
            (
                ref,
                state["path"],
                start,
                state["lines"],
                state["session"],
                native,
                role,
                stamp,
                checksum,
            ),
        )
        self.db.execute("INSERT INTO words(rowid,body) VALUES(?,?)", (item.lastrowid, text))

    def ingest(self, path, stream, roots):
        info = os.fstat(stream.fileno())
        inode = f"{info.st_dev}:{info.st_ino}"
        old = self.db.execute("SELECT * FROM sources WHERE path=?", (path,)).fetchone()
        hasher = prefix_hash(stream, old["pos"]) if old and old["inode"] == inode else None
        state: dict[str, Any]
        if hasher is not None and hasher.hexdigest() == old["prefix"]:
            state = dict(old)
        else:
            self.clear(path)
            stream.seek(0)
            hasher = hashlib.sha256()
            state = {
                "path": path,
                "inode": inode,
                "pos": 0,
                "lines": 0,
                "prefix": "",
                "session": "",
                "family": "",
                "warnings": 0,
                "pending": 0,
                "running": 0,
                "reason": "",
                "mirrors": 0,
                "compacted": 0,
            }
        state["pending"] = 0
        while raw := stream.readline():
            if not raw.endswith(b"\n"):
                state["pending"] = 1
                break
            start = state["pos"]
            state["pos"] = stream.tell()
            hasher.update(raw)
            state["lines"] += 1
            if state["reason"]:
                continue
            try:
                kind, p, stamp = record(raw)
                check_header(state, kind, p, roots)
                signals.record(self.db, state, kind, p)
                if kind == "event_msg" and (body := message(p)):
                    if not isinstance(stamp, str) or not stamp:
                        raise ValueError
                    self.add(state, start, stamp, body)
            except (ValueError, TypeError, AttributeError, KeyError, RecursionError):
                state["warnings"] += 1
                if state["lines"] == 1 or b"turn_context" in raw or b"session_meta" in raw:
                    state["reason"] = "Invalid project metadata"
        if state["reason"]:
            self.clear(path)
        state["prefix"] = hasher.hexdigest()
        self.db.execute(
            """INSERT OR REPLACE INTO sources VALUES(
            :path,:inode,:pos,:lines,:prefix,:session,:family,:warnings,:pending,:running,:reason,:mirrors,:compacted)""",
            state,
        )

    def refresh(self, config, rebuild=False):
        root = Path(config["source"])
        roots = [config["project"], *config["worktrees"]]
        seen = set()
        notes = Counter()
        samples = []

        def note(label, path):
            notes[label] += 1
            if len(samples) < 30:
                samples.append(f"{path} · {label}")

        if rebuild:
            self.clear()
        available = root.is_dir() and root.resolve() == root and os.access(root, os.R_OK | os.X_OK)
        if available:

            def failed(_):
                notes["Unreadable directory"] += 1

            for folder, _, filenames in os.walk(root, onerror=failed):
                for name in sorted(filenames):
                    path = str((Path(folder) / name).relative_to(root))
                    if not name.endswith((".jsonl", ".jsonl.zst")):
                        if ".jsonl." in name or name.endswith(".json"):
                            note("Unsupported file format", path)
                        continue
                    try:
                        with open_rollout(Path(folder) / name) as f:
                            self.ingest(path, f, roots)
                        seen.add(path)
                    except (OSError, Problem, RuntimeError):
                        self.clear(path)
                        note("Unreadable or unsafe source", path)
        stale = {r[0] for r in self.db.execute("SELECT path FROM sources")} - seen
        for path in stale:
            self.clear(path)
        # The same ID in two originals is ambiguous. Drop both checkpoints so
        # removing a duplicate makes the remaining source eligible next refresh.
        duplicate_paths = list(
            self.db.execute("""
            SELECT path FROM sources WHERE session IN (
              SELECT session FROM sources WHERE session != '' AND reason = ''
              GROUP BY session HAVING count(*) > 1)
        """)
        )
        for row in duplicate_paths:
            self.clear(row[0])
            note("Duplicate session ID", row[0])
        for s in self.db.execute("SELECT * FROM sources"):
            if s["reason"]:
                note(s["reason"], s["path"])
                continue
            if not s["family"]:
                note("Unsupported messages" if s["mirrors"] else "No visible turns", s["path"])
            if s["warnings"]:
                note("Malformed records", s["path"])
                notes["Malformed records"] += s["warnings"] - 1
            if s["pending"] or s["running"]:
                note("Incomplete session", s["path"])
        count, sessions = self.db.execute(
            "SELECT count(*),count(DISTINCT path) FROM turns"
        ).fetchone()
        return {
            "available": available,
            "count": count,
            "sessions": sessions,
            "notes": notes,
            "samples": samples,
        }

    def read(self, config, row):
        require(
            row is not None, "Evidence is missing or changed. Refresh and select the turns again."
        )
        path = Path(config["source"]) / row["path"]
        try:
            with open_rollout(path) as stream:
                stream.seek(row["pos"])
                raw = stream.readline()
            kind, p, stamp = record(raw)
            _, role, native, text = message(p)
            if (
                kind != "event_msg"
                or not raw.endswith(b"\n")
                or digest([role, stamp, native, text]) != row["checksum"]
            ):
                raise ValueError
        except (ValueError, TypeError, KeyError, AttributeError, OSError, RecursionError) as exc:
            raise Problem("Evidence changed or is unavailable. Refresh and review again.") from exc
        return {**dict(row), "text": text}

    def resolve(self, config, ref):
        return self.read(
            config, self.db.execute("SELECT * FROM turns WHERE ref=?", (ref,)).fetchone()
        )

    def context(self, config, ref):
        item = self.resolve(config, ref)
        rows = []
        for op, order in [("<", "DESC"), (">=", "ASC")]:
            part = self.db.execute(
                f"SELECT * FROM turns WHERE path=? AND pos {op} ? ORDER BY pos {order} LIMIT 12",
                (item["path"], item["pos"]),
            )
            rows.extend(self.read(config, row) for row in part)
            if order == "DESC":
                rows.reverse()
        return rows

    def search(self, config, filters, cancelled, progress, related=None):
        literal = filters.get("literal", False)
        q = filters.get("q", "")
        if not literal:
            q = q.strip()
        offset = max(0, int(filters.get("offset", 0)))
        clause = ["1"]
        args = []
        table = "turns t"
        order = "stamp DESC, t.id DESC"
        if related is not None:
            clause.append("t.id IN (SELECT value FROM json_each(?))")
            args.append(json.dumps(list(related)))
        if q and not literal:
            terms = re.findall(r'"([^"]+)"|([^\s"]+)', q)
            parts = ['"' + (a or b) + '"' for a, b in terms if re.search(r"\w", a or b)]
            require(
                parts and len(parts) <= 32,
                "Use up to 32 terms or switch to Literal for punctuation.",
            )
            table += " JOIN words ON t.id=words.rowid"
            clause.append("words MATCH ?")
            args.append(" AND ".join(parts))
            order = "rank, " + order
        for key, expr in [
            ("role", "role=?"),
            ("session", "instr(session,?)>0"),
            ("after", "substr(stamp,1,10)>=?"),
            ("before", "substr(stamp,1,10)<=?"),
        ]:
            if filters.get(key):
                clause.append(expr)
                args.append(filters[key])
        sql = f"SELECT t.* FROM {table} WHERE {' AND '.join(clause)} ORDER BY {order}"
        if not literal or not q:
            sql += " LIMIT ? OFFSET ?"
            args.extend([PAGE + 1, offset])
            offset = 0
        items = []
        skipped = 0
        self.db.set_progress_handler(lambda: int(cancelled.is_set()), 1000)
        try:
            for row in self.db.execute(sql, args):
                if cancelled.is_set():
                    break
                progress["scanned"] += 1
                try:
                    item = self.read(config, row)
                except Problem:
                    skipped += 1
                    continue
                text = item["text"]
                if literal and q and q.casefold() not in text.casefold():
                    continue
                if offset:
                    offset -= 1
                    continue
                hits = [
                    text.lower().find(term.lower())
                    for term in ([q] if literal else re.findall(r"[\w]+", q))
                ]
                start = max(0, min((n for n in hits if n >= 0), default=0) - 44)
                item["text"] = ("…" if start else "") + text[start : start + 225]
                if related is not None:
                    item["signal"] = related[item["id"]]
                items.append(item)
                if len(items) > PAGE:
                    break
        except sqlite3.OperationalError as exc:
            if not cancelled.is_set():
                raise Problem("Search failed. Try a shorter query or Literal mode.") from exc
        finally:
            self.db.set_progress_handler(None, 0)
        return {
            "items": items[:PAGE],
            "more": len(items) > PAGE,
            "skipped": skipped,
            "cancelled": cancelled.is_set(),
        }

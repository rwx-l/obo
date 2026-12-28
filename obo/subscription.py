"""Read only Codex account counters. Never start a turn or inspect credentials."""

import json
import os
import signal
import subprocess
import threading
import time
from datetime import date, timedelta

from . import codex
from .common import MeteredReply, Problem, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS codex_usage (
 project TEXT, day TEXT, requests INTEGER, metered INTEGER, tokens INTEGER,
 PRIMARY KEY(project,day));
"""
TIMEOUT = 15
UNAVAILABLE = "Codex usage unavailable. Check your ChatGPT sign-in, CLI version and connection."


def _read_server(limits_only):
    # Keep stdout open until both replies arrive. Closing stdin early can stop the server.
    with subprocess.Popen(
        ["codex", "app-server", "--stdio", "--forced-login-method", "chatgpt"],
        cwd="/",
        env=codex.environment(),
        start_new_session=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as proc:
        stdin, stdout = proc.stdin, proc.stdout
        assert stdin is not None and stdout is not None

        def kill():
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

        def write(message):
            stdin.write(json.dumps(message).encode() + b"\n")
            stdin.flush()

        timer = threading.Timer(TIMEOUT, kill)
        timer.start()
        replies = {}
        try:
            write(
                {
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "clientInfo": {"name": "obo", "title": "Obo", "version": "0.1.0"},
                        "capabilities": {"experimentalApi": True},
                    },
                }
            )
            while line := stdout.readline(2**20):
                message = json.loads(line)
                if not isinstance(message, dict) or "method" in message:
                    continue
                key = message.get("id")
                if key == 1:
                    require("result" in message, UNAVAILABLE)
                    write({"method": "initialized"})
                    write({"method": "account/rateLimits/read", "id": 2})
                    if not limits_only:
                        write({"method": "account/usage/read", "id": 3})
                elif key in (2, 3):
                    replies[key] = message.get("result")
                    if 2 in replies and (limits_only or 3 in replies):
                        break
        finally:
            timer.cancel()
            stdin.close()
            try:
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                kill()
        return replies.get(2), replies.get(3)


def number(value):
    return value if type(value) is int and 0 <= value <= 2**53 - 1 else None


def snapshot(limits, usage, now):
    limits = limits if isinstance(limits, dict) else {}
    usage = usage if isinstance(usage, dict) else {}
    buckets = limits.get("rateLimitsByLimitId") or {}
    fallback = limits.get("rateLimits") or {}
    if fallback:
        buckets = {fallback.get("limitId") or "codex": fallback, **buckets}
    main = buckets.get("codex") or fallback
    windows = []
    for label, bucket in buckets.items():
        for field in ("primary", "secondary"):
            window = bucket.get(field) or {}
            used = window.get("usedPercent")
            if not isinstance(used, (float, int)) or isinstance(used, bool) or not 0 <= used <= 100:
                continue
            minutes = number(window.get("windowDurationMins"))
            reset = number(window.get("resetsAt"))
            if reset is not None and (reset <= now or reset > now + 366 * 86400):
                continue
            windows.append(
                {"bucket": label, "remaining": 100 - used, "minutes": minutes, "reset": reset}
            )
    credits = main.get("credits") or {}
    balance = credits.get("balance")
    days = {}
    for row in usage.get("dailyUsageBuckets") or []:
        if not isinstance(row, dict) or not isinstance(row.get("startDate"), str):
            continue
        try:
            day = date.fromisoformat(row["startDate"][:10])
        except ValueError:
            continue
        tokens = number(row.get("tokens"))
        if tokens is not None:
            days[day.isoformat()] = tokens
    summary = usage.get("summary") or {}
    plan = main.get("planType")
    return {
        "checked": now,
        "windows": windows,
        "plan": plan if isinstance(plan, str) else None,
        "credits": "Unlimited"
        if credits.get("unlimited") is True
        else (str(balance) if isinstance(balance, str) or number(balance) is not None else None),
        "resets": number((limits.get("rateLimitResetCredits") or {}).get("availableCount")),
        "lifetime": number(summary.get("lifetimeTokens")),
        "peak": number(summary.get("peakDailyTokens")),
        "days": days,
    }


def read(limits_only=False):
    try:
        limits, usage = _read_server(limits_only)
        result = snapshot(limits, usage, int(time.time()))
        require(limits or usage, UNAVAILABLE)
        return result
    except (
        OSError,
        ValueError,
        TypeError,
        AttributeError,
        RecursionError,
        subprocess.SubprocessError,
    ) as exc:
        raise Problem(UNAVAILABLE) from exc


def check_reserve(minimum):
    windows = [w for w in read(limits_only=True)["windows"] if w["bucket"] == "codex"]
    require(windows, UNAVAILABLE)
    left = min(w["remaining"] for w in windows)
    require(left > minimum, f"Codex has {left:g}% left. Resume when more than {minimum}% remains.")


def record(db, project, stamp, reply):
    day = stamp[:10]
    counted = isinstance(reply, MeteredReply)
    tokens = reply.inputs + reply.outputs if counted else 0
    with db:
        db.execute(
            """INSERT INTO codex_usage VALUES(?,?,1,?,?)
                    ON CONFLICT(project,day) DO UPDATE SET requests=requests+1,
                    metered=metered+excluded.metered,tokens=tokens+excluded.tokens""",
            (project, day, int(counted), tokens),
        )
        db.execute(
            "DELETE FROM codex_usage WHERE day<?",
            ((date.fromisoformat(day) - timedelta(days=30)).isoformat(),),
        )


def project_usage(db, project):
    return {
        row["day"]: dict(row)
        for row in db.execute(
            "SELECT day,requests,metered,tokens FROM codex_usage WHERE project=?", (project,)
        )
    }

"""Per-project discovery triggers and a durable budget for unattended requests."""

from datetime import datetime
from math import ceil

from . import discovery
from .common import require

SCHEMA = """
CREATE TABLE IF NOT EXISTS discovery_schedule(
 project TEXT PRIMARY KEY, day TEXT, used INTEGER DEFAULT 0, paused TEXT, deferred TEXT);
"""
DEFAULTS = {
    "mode": "manual",
    "review": "off",
    "evaluate": False,
    "audit": False,
    "recheck_empty": False,
    # Programmatic self-improvement (L3) by default. Without a model, local checks only.
    "experiments": "adopt",
    "practice": True,
    "conversations": 5,
    "exchanges": discovery.BATCH,
    "compaction": True,
    "idle": 15,
    "daily": 10,
}


POLICIES = ("off", "compare", "adopt")
# Batch trials were replaced by direct adoption. Keep their autonomy: offer, never adopt.
RETIRED = {"trial": "compare"}


def experiments(settings):
    return settings.get("experiments") in ("compare", "adopt")


def adopts(settings):
    """Self-Improvement may adopt a supported change without asking each time."""
    return settings.get("experiments") == "adopt"


def scheduled(settings):
    return (
        settings.get("mode") == "automatic"
        or settings.get("evaluate")
        or settings.get("audit")
        or experiments(settings)
    )


def validate(options, connection):
    options = {} if options is None else options
    require(isinstance(options, dict) and options.keys() <= DEFAULTS.keys(), "Invalid schedule.")
    settings = {**DEFAULTS, **options}
    settings["experiments"] = RETIRED.get(settings["experiments"], settings["experiments"])
    if "experiments" not in options and not connection:
        # Comparisons need a model. Choosing one later restores the default policy.
        settings["experiments"] = "off"
    require(type(settings["audit"]) is bool, "Choose whether to audit Discovery.")
    require(not settings["audit"] or connection, "Connect a model to audit Discovery.")
    require(type(settings["evaluate"]) is bool, "Choose whether to evaluate Discovery.")
    require(not settings["evaluate"] or connection, "Connect a model to evaluate Discovery.")
    require(settings["experiments"] in POLICIES, "Choose a valid experiment policy.")
    require(not experiments(settings) or connection, "Connect a model to run experiments.")
    require(type(settings["recheck_empty"]) is bool, "Choose whether to recheck empty scans.")
    require(type(settings["practice"]) is bool, "Choose whether to write practice cases.")
    require(
        not settings["recheck_empty"] or experiments(settings),
        "Enable model comparisons before rechecking empty scans.",
    )
    mode = settings["mode"]
    require(mode in ("manual", "notify", "automatic"), "Choose a discovery mode.")
    require(settings["review"] in ("off", "propose", "resolve"), "Invalid review mode.")
    if mode != "automatic":
        settings["review"] = "off"
    require(mode == "manual" or connection, "Connect a model to schedule discovery.")
    require(type(settings["compaction"]) is bool, "Choose whether to check compactions.")
    for name in ("conversations", "exchanges", "idle", "daily"):
        value = settings[name]
        minimum = 1 if name == "daily" else 0
        require(
            type(value) is int and minimum <= value <= 10000,
            "Use whole numbers up to 10,000 and a positive daily request limit.",
        )
    require(
        mode == "manual"
        or settings["review"] != "off"
        or any(settings[k] for k in ("conversations", "exchanges", "idle", "compaction")),
        "Enable at least one discovery trigger.",
    )
    return settings


def evaluate(db, config, now):
    settings = config["schedule"]
    row = db.execute(
        "SELECT * FROM discovery_schedule WHERE project=?", (config["project"],)
    ).fetchone()
    used = row["used"] if row and row["day"] == now[:10] else 0
    remaining = max(0, settings["daily"] - used)
    compacted = dict(db.execute("SELECT path,compacted FROM sources WHERE compacted>0"))
    sessions = set()
    refs = []
    compact = False
    for item in discovery.exchanges(db, config):
        if item["pattern"] is None:
            refs.append(item["ref"])
            sessions.add(item["session"])
            if item["line"] < compacted.get(item["path"], 0):
                compact = True

    idle = None
    if refs and settings["idle"]:
        stamp = db.execute("SELECT max(unixepoch(stamp)) FROM turns").fetchone()[0]
        if stamp is not None:
            elapsed = datetime.fromisoformat(now).timestamp() - stamp
            idle = max(0, ceil(settings["idle"] - elapsed / 60))
    reason = None
    if settings["mode"] == "automatic" and row and row["deferred"] in refs:
        reason = "Unfinished batch"
    elif settings["compaction"] and compact:
        reason = "Context compacted"
    elif settings["conversations"] and len(sessions) >= settings["conversations"]:
        reason = "Conversation threshold"
    elif settings["exchanges"] and len(refs) >= settings["exchanges"]:
        reason = "Exchange threshold"
    elif idle == 0:
        reason = "Inactivity"
    return {
        "reason": None if settings["mode"] == "manual" else reason,
        "pending": len(refs),
        "conversations": len(sessions),
        "idle": idle,
        "remaining": remaining,
        "paused": row["paused"] if row and scheduled(settings) else None,
    }, refs


def pause(db, project, message):
    db.execute(
        """INSERT INTO discovery_schedule(project,paused) VALUES(?,?)
           ON CONFLICT(project) DO UPDATE SET paused=excluded.paused""",
        (project, message),
    )


def reserve(db, config, now):
    # Commit before sending. A crash may consume quota and must not trigger a silent retry.
    with db:
        attempt = db.execute(
            """INSERT INTO discovery_schedule(project,day,used,paused) VALUES(?,?,1,?)
               ON CONFLICT(project) DO UPDATE SET day=excluded.day, paused=excluded.paused,
               used=CASE WHEN day=excluded.day THEN used+1 ELSE 1 END
               WHERE day IS NOT excluded.day OR used < ?""",
            (
                config["project"],
                now[:10],
                "Previous request interrupted.",
                config["schedule"]["daily"],
            ),
        )
        require(attempt.rowcount == 1, "Daily request limit reached.")

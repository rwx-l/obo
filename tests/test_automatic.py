import json
import threading

import pytest

from obo import automatic
from obo.app import App
from obo.common import Problem
from obo.desktop import Bridge

from .support import CONNECTION, Fixture, conversation, package_pattern, project


@pytest.fixture
def f(tmp_path):
    f = Fixture(tmp_path)
    f.file.unlink()
    f.setup()

    def send(_, data):
        f.calls.append(data)
        return package_pattern(data)

    f.app.sender = send
    try:
        yield f
    finally:
        f.app.close()


def enable(f, **settings):
    return f.app.configure(CONNECTION, {"mode": "automatic", "idle": 0, **settings})[
        "schedule_scope"
    ]


def check(f, resume=False):
    result = Bridge(f.app, None).invoke(
        "resume_discovery" if resume else "check_discovery", [f.app.schedule_scope()]
    )
    return result["value"]["schedule_status"]


def restart(f):
    sender = f.app.sender
    f.app.close()
    f.app = App(f.home, sender)


def test_manual_default_notify_and_project_isolation(f):
    conversation(f, "one", repeat=3)
    # Scans are manual by default. Self-Improvement still gives a connected project a schedule.
    assert f.app.settings()["schedule"]["mode"] == "manual"
    assert f.app.refresh()["schedule_scope"]
    assert "error" in Bridge(f.app, None).invoke("check_discovery", [None])
    old = enable(f, mode="notify", exchanges=3)
    assert check(f)["reason"] == "Exchange threshold"
    assert f.app.scan_batch()["pending"] == 3
    scope = enable(f, exchanges=3)
    assert "error" in Bridge(f.app, None).invoke("check_discovery", [old])
    project(f, "other")
    assert "error" in Bridge(f.app, None).invoke("check_discovery", [scope])
    assert f.app.schedule_scope() not in (None, scope) and not f.calls
    f.app.switch(str(f.project))
    assert check(f)["pending"] == 0 and len(f.calls) == 1
    assert f.app.scan_batch()["runs"][0]["trigger_reason"] == "Exchange threshold"


def test_conversations_distinct_pending_only_and_startup_catch_up(f):
    enable(f, conversations=2)
    conversation(f, "first", repeat=3)
    assert check(f)["conversations"] == 1 and not f.calls
    conversation(f, "second")
    restart(f)
    assert check(f)["pending"] == 0
    assert len(f.calls) == 1 and len(f.app.discoveries()) == 1
    assert not f.app.metrics()["quality"]["ratings"]
    assert "rating" not in f.app.discovery(f.app.discoveries()[0]["id"])["assessment"]
    conversation(f, "third")
    f.app.refresh(True)
    assert check(f)["pending"] == 1 and len(f.calls) == 1


@pytest.mark.parametrize(
    ("kind", "payload"),
    [
        ("compacted", {"message": "hidden summary"}),
        ("event_msg", {"type": "context_compacted"}),
        ("event_msg", {"type": "item_completed", "item": {"type": "ContextCompaction"}}),
    ],
)
def test_compaction_only_triggers_for_earlier_pending_exchanges_in_that_session(f, kind, payload):
    enable(f, conversations=0, exchanges=0)
    path = conversation(f, "active")
    unrelated = conversation(f, "other", repeat=0)
    marker = json.dumps({"type": kind, "payload": payload})
    with unrelated.open("a") as file:
        file.write(marker + "\n")
    with path.open("a") as file:
        file.write(marker)
    assert check(f)["pending"] == 1 and not f.calls
    with path.open("a") as file:
        file.write("\n")
    assert check(f)["pending"] == 0
    assert "hidden summary" not in json.dumps(f.calls)
    assert f.app.scan_batch()["runs"][0]["trigger_reason"] == "Context compacted"
    with path.open("a") as file:
        for role in ("agent_message", "user_message"):
            file.write(
                json.dumps(
                    {
                        "type": "event_msg",
                        "timestamp": "2026-12-03T00:00:00Z",
                        "payload": {"type": role, "message": "After compaction"},
                    }
                )
                + "\n"
            )
    f.app.refresh(True)
    assert check(f)["pending"] == 1 and len(f.calls) == 1


def test_inactivity_tracks_latest_visible_turn(f, monkeypatch):
    conversation(f, "first")
    later = conversation(f, "later", repeat=0)
    later.write_text(later.read_text().replace("00:00:01Z", "00:08:00Z"))
    enable(f, idle=15)
    monkeypatch.setattr("obo.app.now", lambda: "2026-12-02T00:22:59+00:00")
    assert check(f)["idle"] == 1 and not f.calls
    monkeypatch.setattr("obo.app.now", lambda: "2026-12-02T00:23:00+00:00")
    assert check(f)["pending"] == 0 and len(f.calls) == 1


def test_daily_cap_persists_and_drains_below_threshold_remainder(f, monkeypatch):
    monkeypatch.setattr("obo.app.now", lambda: "2026-12-03T23:58:00+00:00")
    enable(f, daily=1)
    conversation(f, "many", repeat=13)
    assert check(f)["remaining"] == 0
    assert f.app.scan_batch()["scanned"] == 12
    restart(f)
    assert check(f)["pending"] == 1 and len(f.calls) == 1
    monkeypatch.setattr("obo.app.now", lambda: "2026-12-04T00:01:00+00:00")
    assert check(f)["pending"] == 0 and len(f.calls) == 2
    assert f.app.scan_batch()["runs"][0]["size"] == 1


def test_failure_no_retry_until_resume_and_delete_pauses(f):
    enable(f, exchanges=1)
    conversation(f, "one")
    send = f.app.sender

    def limited(_, data):
        f.calls.append(data)
        raise Problem("Usage limit reached.")

    f.app.sender = limited
    assert check(f)["paused"] == "Usage limit reached."
    restart(f)
    f.app.sender = send
    assert check(f)["remaining"] == 9 and len(f.calls) == 1
    assert check(f, resume=True)["pending"] == 0 and len(f.calls) == 2
    f.app.delete("DELETE")
    assert check(f)["paused"] and len(f.calls) == 2


def test_crash_during_request_requires_resume(f):
    enable(f, exchanges=1)
    conversation(f, "one")
    automatic.reserve(f.app.db, f.app.config, "2026-12-03T00:00:00+00:00")
    restart(f)
    assert check(f)["paused"] and not f.calls


def test_browse_and_stop_during_request_without_overlapping_runs(f):
    scope = enable(f)
    conversation(f, "many", repeat=15)
    bridge = Bridge(f.app, None)
    started, release = threading.Event(), threading.Event()
    send = f.app.sender

    def wait(connection, data):
        started.set()
        assert release.wait(5)
        return send(connection, data)

    f.app.sender = wait
    worker = threading.Thread(target=bridge.invoke, args=("check_discovery", [scope]))
    worker.start()
    try:
        assert started.wait(5)
        assert "value" in bridge.invoke("search", [{}])
        for action, args in [
            ("check_discovery", [scope]),
            ("configure", [CONNECTION]),
            ("delete", ["DELETE"]),
            ("analyse_scan", ["automatic"]),
        ]:
            assert "error" in bridge.invoke(action, args)
        assert bridge.invoke("stop_scan", ["automatic"])["value"] == {
            "phase": "waiting",
            "completed": 0,
            "total": 15,
        }
    finally:
        release.set()
        worker.join(5)
    assert not worker.is_alive() and check(f)["paused"]
    assert f.app.scan_batch()["pending"] == 3 and len(f.calls) == 1
    f.app.sender = send
    assert check(f, resume=True)["pending"] == 0 and len(f.calls) == 2


@pytest.mark.parametrize(
    "options",
    [
        {"mode": "unknown"},
        {"idle": -1},
        {"daily": 0},
        {"conversations": True},
        {"exchanges": 1.5},
        {"compaction": 1},
        {"conversations": 0, "exchanges": 0, "compaction": False},
    ],
)
def test_reject_invalid_options_and_local_only(f, options):
    before = f.app.schedule_scope()
    with pytest.raises(Problem):
        enable(f, **options)
    with pytest.raises(Problem):
        f.app.configure({"model": "", "endpoint": "", "secret": ""}, {"mode": "automatic"})
    assert f.app.schedule_scope() == before
    assert f.app.settings()["schedule"]["mode"] == "manual"


def test_connected_projects_default_to_adoption(f):
    local = {"model": "", "endpoint": "", "secret": ""}
    assert f.app.settings()["schedule"]["experiments"] == "adopt"
    f.app.configure(local)
    assert f.app.settings()["schedule"]["experiments"] == "off"
    assert f.app.schedule_scope() is None
    with pytest.raises(Problem):
        f.app.configure(local, {"experiments": "adopt"})
    f.app.configure(CONNECTION)
    assert f.app.settings()["schedule"]["experiments"] == "adopt"
    assert f.app.schedule_scope()


def test_upgrade_reindexes_compactions_and_keeps_approved_results(f):
    conversation(f, "approved")
    f.app.refresh()
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    path = conversation(f, "pending")
    with path.open("a") as file:
        file.write('{"type":"compacted","payload":{}}\n')
    f.app.refresh()
    with f.app.db:
        f.app.db.execute("ALTER TABLE sources DROP COLUMN compacted")
        f.app.db.execute("ALTER TABLE discovery_runs DROP COLUMN trigger_reason")
        f.app.db.execute(
            "UPDATE settings SET value=json_remove(value,'$.schedule') WHERE key='active'"
        )
    restart(f)
    assert f.app.refresh()["schedule_scope"] is None
    assert f.app.settings()["schedule"]["mode"] == "manual"
    assert f.app.scan_batch()["scanned"] == 1 and len(f.calls) == 1
    enable(f)
    assert check(f)["pending"] == 0 and len(f.calls) == 2
    automatic_run, manual_run = f.app.scan_batch()["runs"]
    assert automatic_run["trigger_reason"] == "Context compacted"
    assert manual_run["trigger_reason"] is None

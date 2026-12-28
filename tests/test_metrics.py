import pytest

from .support import Fixture, conversation, package_pattern, project


@pytest.fixture
def sample(tmp_path, monkeypatch):
    monkeypatch.setattr("obo.app.now", lambda: "2026-12-30T00:01:00+00:00")
    f = Fixture(tmp_path)
    try:
        f.setup()
        yield f
    finally:
        f.app.close()


def test_activity_matches_search_and_only_counts_current_project(sample):
    f = sample
    conversation(f, "second")
    older = conversation(f, "older")
    older.write_text(older.read_text().replace("2026-12-02", "2026-11-30"))
    f.app.refresh()
    metrics = f.app.metrics()
    days = metrics["activity"]
    assert len(days) == 30
    assert days[0] == {"day": "2026-12-01", "turns": 3, "requests": 2}
    assert days[1] == {"day": "2026-12-02", "turns": 4, "requests": 2}
    assert days[-1] == {"day": "2026-12-30", "turns": 0, "requests": 0}
    assert sum(d["turns"] for d in days) == 7
    assert metrics["pending"] == 3 and metrics["scanned"] == 0
    project(f, "other")
    empty = f.app.metrics()
    assert not any(d["turns"] for d in empty["activity"])
    assert empty["pending"] == empty["scanned"] == 0
    assert not f.calls


def test_metrics_track_repeated_patterns_and_current_applied_fixes(sample):
    f = sample
    rid = f.accept()
    assert not f.app.metrics()["outcomes"]
    f.app.change(rid)
    assert f.app.metrics()["outcomes"] == {"untested": 1}
    assert f.app.metrics()["standalone_pending"] == 1
    f.app.follow(rid, "worked", "Checked in a new session.", "")
    assert f.app.metrics()["outcomes"] == {"worked": 1}
    assert f.app.metrics()["standalone_pending"] == 0
    f.app.change(rid, undo=True)
    assert not f.app.metrics()["outcomes"]

    f.app.sender = lambda _, data: package_pattern(data)
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    single = f.app.metrics()
    assert single["candidates"] == 1 and not single["discoveries"]
    conversation(f, "second")
    f.app.refresh()
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    repeated = f.app.metrics()
    assert repeated["scanned"] == 2 and repeated["pending"] == repeated["candidates"] == 0
    assert repeated["discoveries"] == {"verify": 1}
    f.app.dismiss_discovery(f.app.discoveries()[0]["id"], True)
    assert f.app.metrics()["discoveries"] == {"dismissed": 1}


def test_scan_performance_uses_recent_completed_runs_and_provider_limits(sample):
    f = sample
    empty = f.app.metrics()["performance"]
    assert empty["median_seconds"] is None and empty["per_minute"] is None
    assert empty["pending_requests"] == 1
    conversation(f, "pending", repeat=12)
    f.app.refresh()
    with f.app.db:
        f.app.db.executemany(
            """INSERT INTO discovery_runs
               (project,source,started,provider,state,completed,duration,error)
               VALUES(?,?,?,?,?,?,?,?)""",
            [
                (str(f.project), str(f.source), f"2026-12-{day}T00:00:00+00:00", *run)
                for day, *run in [
                    (23, "API", "complete", 10, 500, None),
                    (24, "API", "complete", 12, 40, None),
                    (24, "API", "complete", 2, 20, None),
                    (30, "API", "complete", 1, 30, None),
                    (30, "API", "failed", 12, 120, "API quota exhausted (HTTP 429)."),
                    (30, "API", "failed", 0, 5, "API rate limit or quota reached (HTTP 429)."),
                    (30, "API", "failed", 0, 1, "Model connection failed."),
                    (30, "API", "stopped", 12, 400, None),
                    (30, "API", "interrupted", 0, None, None),
                    (30, "Codex", "failed", 0, 5, "Codex reported a subscription usage limit."),
                ]
            ],
        )
    assert f.app.metrics()["performance"] == {
        "provider": "API",
        "completed": 3,
        "failures": 3,
        "limits": 2,
        "exchanges": 15,
        "median_seconds": 30,
        "p95_seconds": 40,
        "requests": 0,
        "counted": 0,
        "metered": 0,
        "inputs": 0,
        "outputs": 0,
        "peak_seconds": 60,
        "per_minute": 10,
        "pending_requests": 2,
    }
    f.app.configure({"provider": "codex"})
    assert f.app.metrics()["performance"]["limits"] == 1
    project(f, "other")
    assert f.app.metrics()["performance"]["completed"] == 0
    assert not f.calls

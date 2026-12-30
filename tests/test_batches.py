"""Larger scheduled batches: the Diagnose signal and the held-out batch replay."""

import json
from itertools import count
from types import SimpleNamespace

import pytest

from obo import assurance, benchmark, improvements, outcomes
from obo import discovery_harness as harness
from obo.app import now
from obo.desktop import Bridge

from .support import (
    CONNECTION,
    conversation,
    diagnosis,
    package_pattern,
    project,
)
from .test_benchmark import perfect


@pytest.fixture(autouse=True)
def measured_clock(monkeypatch):
    clock = SimpleNamespace(monotonic=count().__next__)
    monkeypatch.setattr(assurance, "time", clock)
    monkeypatch.setattr(outcomes, "time", clock)


def labelled(settings, data):
    context = json.loads(data["messages"][1]["content"])
    assert "current_assets" not in context
    for row in context["exchanges"]:
        assert "expected" not in row and row["request"] != "Install pytest."
    return perfect(settings, data, benchmark.CASES + assurance.HOLDOUT)


def signal(f):
    return improvements.batch_signal(f.app.db, f.app.config, now())


def baseline(f, **schedule):
    """Two full scheduled scans, one of which left exchanges waiting."""
    app = f.app
    app.configure(CONNECTION, {"mode": "automatic", "exchanges": 1, "daily": 9, **schedule})
    conversation(f, "baseline", repeat=22)
    app.refresh()
    app.sender = lambda *_: {"patterns": []}
    app.analyse_scan(app.preview_scan(app.scan_batch()["refs"])["token"])
    found = signal(f)
    assert found["samples"] == 2 and found["splits"] == 1
    assert (found["base"], found["size"]) == (12, 24)
    return found["signature"]


def scheduled(f):
    return f.app.check_discovery(f.app.schedule_scope(), f.app.sender)["schedule_status"]


def batch_sender(settings, data):
    if "Self-Improvement" in data["messages"][0]["content"]:
        return {"field": "scan_batch", "value": 18, "hypothesis": "Group 18 exchanges in one call."}
    return labelled(settings, data)


def adopted_batch(f, policy="adopt"):
    """Support 12 → 18 exchanges per scan, then adopt it as Obo or as the operator."""
    from .test_automatic import check
    from .test_evolution import read, save

    # Isolate scan spending even when the batch objective retires.
    goals = read(f)["mandate"]
    save(f, goals, [dict(g, enabled=g["id"] != "capability") for g in goals["goals"]])
    baseline(f)
    f.app.configure(
        CONNECTION, {"mode": "automatic", "exchanges": 1, "daily": 40, "experiments": policy}
    )
    f.app.sender = batch_sender
    for _ in range(13):
        assert not check(f)["paused"]
    view = read(f)
    if policy != "adopt":
        (offer,) = view["adoptions"]["offers"]
        view = f.app.adopt_study(str(f.project), str(f.source), offer["study"])
    (adopted,) = view["adoptions"]["items"]
    assert adopted["changes"] == {"scan_batch": [12, 18]}
    f.app.sender = lambda *_: {"patterns": []}
    return adopted


def test_waiting_exchanges_suggest_a_larger_batch_only_for_the_same_configuration(workspace):
    f = workspace
    baseline(f)
    review = improvements.review(f.app.db, f.app.config, now())
    (item,) = [s for s in review["suggestions"] if s["key"] == "batch"]
    assert item["evidence"] == "1 of 2 full requests left exchanges waiting."
    assert "Compare limits of 12 and 24" in item["action"]
    # A different model is a different configuration with no comparable scans yet.
    f.app.configure({**CONNECTION, "model": "different"})
    assert signal(f) is None
    project(f, "different")
    assert signal(f) is None
    assert not f.calls


def test_no_signal_without_a_model_or_outside_the_supported_range(workspace):
    f = workspace
    baseline(f)
    f.app.configure({"endpoint": "", "model": "", "secret": ""})
    assert signal(f) is None
    cfg = {**f.app.config, "connection": CONNECTION}
    for size in (5, 24):
        sized = {**cfg, "discovery": {**harness.DEFAULTS, "scan_batch": size}}
        assert improvements.batch_signal(f.app.db, sized, now()) is None


def test_real_operation_records_and_decisions(workspace):
    app = workspace.app
    app.sender = lambda _, data: package_pattern(data)
    refs = app.scan_batch()["refs"]
    app.analyse_scan(app.preview_scan(refs)["token"])
    key = app.discoveries()[0]["id"]
    app.sender = lambda *_: {"assessment": None, "citations": refs}
    app.analyse_discovery(app.preview_discovery(key, refs, True)["token"])
    app.sender = diagnosis
    app.analyse_discovery(app.preview_discovery(key, refs)["token"])
    app.sender = lambda *_: {"reply": "Fine"}
    app.send_discussion(app.discussion(key, refs)["token"], "Sensitive message")
    app.dismiss_discovery(key, True)
    view = Bridge(app, None).invoke("overview", [])["value"]
    assert [r["operation"] for r in view["executions"]] == [
        "discussion",
        "diagnosis",
        "assessment",
        "scan",
    ]
    assert all(
        r["data"]["components"] and r["data"]["prompt"] and r["data"]["contract"]
        for r in view["executions"]
    )
    assert "Sensitive message" not in json.dumps(view)
    assert "pilot" not in view
    assert view["current"]["actions"] == {"Dismissed": 1}
    assert view["decisions"][0]["execution"] == view["executions"][0]["id"]
    app.delete("DELETE")
    assert not app.overview()["decisions"]


@pytest.mark.parametrize("size", [6, 12, 18, 23])
def test_generated_boundary_cases_preserve_pairs_and_reject_slow_candidate(
    workspace, size, monkeypatch
):
    config = {**workspace.app.config, "discovery": {**harness.DEFAULTS, "scan_batch": size}}
    limit = min(24, 2 * size)
    candidate = {**config, "discovery": {**config["discovery"], "scan_batch": limit}}
    ticks = iter([0, 1, 1, 5, 5, 9, 9, 10] * 2)
    monkeypatch.setattr(assurance, "time", SimpleNamespace(monotonic=ticks.__next__))
    report = assurance.audit(config, candidate, labelled)
    assert report["failures"] == ["Total replay time exceeded the latency limit."]
    assert all(
        t["candidate"]["matched"] == 5
        and t["candidate"]["requests"] == 1
        and t["baseline"]["requests"] == 2
        for t in report["trials"]
    )

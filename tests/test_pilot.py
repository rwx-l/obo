import json
from itertools import count
from types import SimpleNamespace

import pytest

from obo import assurance, benchmark, outcomes, pilot
from obo.app import App, now
from obo.common import Problem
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


def baseline(f):
    app = f.app
    app.configure(CONNECTION, {"mode": "automatic", "exchanges": 1, "daily": 9})
    conversation(f, "baseline", repeat=22)
    app.refresh()
    app.sender = lambda *_: {"patterns": []}
    app.analyse_scan(app.preview_scan(app.scan_batch()["refs"])["token"])
    proposal = app.overview()["pilot"]["proposal"]
    assert proposal["samples"] == 2 and proposal["splits"] == 1
    return proposal["signature"]


def start(f):
    signature = baseline(f)
    app = f.app
    app.sender = labelled
    view = app.evaluate_pilot(signature)
    item = view["pilot"]["history"][0]
    assert item["state"] == "passed"
    assert len(view["executions"]) == 2
    assert all(t["candidate"]["matched"] == 5 for t in item["data"]["trials"])
    app.delegate_pilot(item["id"], True)
    app.sender = lambda *_: {"patterns": []}
    return item["id"]


def scheduled(f):
    return f.app.check_discovery(f.app.schedule_scope(), f.app.sender)["schedule_status"]


def test_opt_in_trial_promotion_and_recovery(workspace):
    f = workspace
    key = start(f)
    app = f.app
    conversation(f, "many", repeat=48)
    assert scheduled(f)["pending"] == 24
    assert app.scan_batch()["size"] == 12
    assert len(app.preview_scan(app.scan_batch()["refs"])["additional"]) == 1
    app.close()
    f.app = app = App(f.home, lambda *_: {"patterns": []})
    assert scheduled(f)["pending"] == 0
    assert app.overview()["pilot"]["history"][0]["state"] == "trial"
    conversation(f, "third", repeat=24)
    assert scheduled(f)["remaining"] == 6
    item = app.overview()["pilot"]["history"][0]
    assert item["state"] == "deployed" and item["live"]["exchanges"] == 72, item["data"]["events"]
    assert app.overview()["executions"][0]["data"]["version"] == item["data"]["candidate"]
    conversation(f, "failed", repeat=18)
    app.sender = lambda *_: {"invalid": True}
    assert scheduled(f)["paused"]
    assert app.overview()["pilot"]["history"][0]["state"] == "reverted"
    assert app.scan_batch()["pending"] == 18
    with pytest.raises(Problem):
        app.delegate_pilot(key, True)
    app.check_discovery(app.schedule_scope(), lambda *_: {"patterns": []}, resume=True)
    assert app.overview()["executions"][0]["units"] == 6


def test_heldout_failure_and_stale_approval(workspace):
    f = workspace
    signature = baseline(f)
    app = f.app

    def send(cfg, data):
        response = labelled(cfg, data)
        if (
            "Review backup criteria" in str(data)
            and len(json.loads(data["messages"][1]["content"])["exchanges"]) == 24
        ):
            return {"patterns": []}
        return response

    app.sender = send
    item = app.evaluate_pilot(signature)["pilot"]["history"][0]
    assert item["state"] == "blocked" and "Held out" in item["data"]["failures"][0]
    with pytest.raises(Problem):
        app.delegate_pilot(item["id"], True)
    app.configure({**CONNECTION, "model": "different"})
    with pytest.raises(Problem):
        app.evaluate_pilot(signature)
    assert app.overview()["pilot"]["proposal"] is None
    project(f, "different")
    assert not app.overview()["executions"] and not app.overview()["pilot"]["history"]


def test_stop_before_more_requests_and_scope_revocation(workspace):
    f = workspace
    signature = baseline(f)

    def stop(cfg, data):
        f.app.stop_scan.set()
        return labelled(cfg, data)

    f.app.sender = stop
    with pytest.raises(Problem, match="stopped"):
        f.app.evaluate_pilot(signature)
    assert not f.app.overview()["pilot"]["history"]
    f.app.sender = labelled
    item = f.app.evaluate_pilot(signature)["pilot"]["history"][0]
    f.app.delegate_pilot(item["id"], True)
    f.app.configure(CONNECTION)
    assert f.app.overview()["pilot"]["history"][0]["state"] == "expired"
    f.app.delete("DELETE")
    assert not f.app.overview()["executions"] and not f.app.overview()["pilot"]["history"]


def test_live_latency_rollback_and_manual_restore(workspace):
    key = start(workspace)
    app = workspace.app
    conversation(workspace, "slow", repeat=18)
    scheduled(workspace)
    with app.db:
        app.db.execute("UPDATE discovery_executions SET seconds=900 WHERE release=?", (key,))
    pilot.maintain(app.db, app.config, now())
    assert app.overview()["pilot"]["history"][0]["state"] == "reverted"
    app.sender = labelled
    next_item = app.evaluate_pilot(app.overview()["pilot"]["proposal"]["signature"])["pilot"][
        "history"
    ][0]
    app.delegate_pilot(next_item["id"], True)
    assert app.delegate_pilot(next_item["id"], False)["pilot"]["history"][0]["state"] == "reverted"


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
    assert view["current"]["actions"] == {"Dismissed": 1}
    assert view["decisions"][0]["execution"] == view["executions"][0]["id"]
    app.delete("DELETE")
    assert not app.overview()["decisions"]


def test_overview_window(workspace):
    import os

    from .test_configuration import configuration_page

    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    baseline(f)
    f.app.sender = labelled
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, Bridge(f.app, None).invoke)
        page.get_by_role("button", name="Evolution").click()
        page.get_by_role("button", name="Experiments").click()
        assert not f.calls
        if (folder := os.getenv("OBO_TEST_CAPTURE")) is not None:
            page.screenshot(path=f"{folder}/home.png")
        page.get_by_role("button", name="Run evaluation · 12 requests").click()
        page.get_by_role("button", name="Delegate scheduled scans").wait_for()
        page.locator("details.audit > summary").click()
        pw.expect(page.locator("details.audit > table tbody tr")).to_have_count(4)
        page.get_by_text("Held out · 24 synthetic exchanges and answer key").click()
        page.get_by_role("cell", name="Review backup criteria", exact=True).wait_for()
        for width in (800, 940, 1240):
            page.set_viewport_size({"width": width, "height": 800})
            for selector in ("nav", "main.overview", "details.audit"):
                assert page.locator(selector).evaluate("el=>el.scrollWidth<=el.clientWidth")
            if (folder := os.getenv("OBO_TEST_CAPTURE")) is not None:
                page.screenshot(path=f"{folder}/overview-{width}.png")
        page.get_by_role("button", name="Delegate scheduled scans").click()
        page.get_by_role("button", name="Restore original limit").click()
        page.get_by_text("User restored the original batch limit.", exact=True).first.wait_for()
        page.get_by_role("button", name="History", exact=True).click()
        page.get_by_text("Live requests ·", exact=False).first.click()
        page.locator(".overview details details summary").filter(has_text="· scan ·").first.click()
        page.get_by_label("Did this request meet its goal?").first.select_option("met")
        page.get_by_role("button", name="Direction", exact=True).click()
        page.get_by_text("1 / 1 rated goals met", exact=False).wait_for()
        browser.close()


def test_reported_miss_reverts_only_its_own_release(workspace):
    start(workspace)
    app = workspace.app
    conversation(workspace, "large", repeat=20)
    scheduled(workspace)
    key = app.overview()["executions"][0]["id"]
    view = app.rate_execution(key, "met")
    assert view["current"]["operations"][0]["met"] == 1
    assert view["pilot"]["history"][0]["state"] == "trial"
    view = app.rate_execution(key, "missed")
    assert view["current"]["operations"][0]["met"] == 0
    assert view["current"]["operations"][0]["missed"] == 1
    assert view["pilot"]["history"][0]["state"] == "reverted"
    assert app.rate_execution(key, "unknown")["pilot"]["history"][0]["state"] == "reverted"
    project(workspace, "other")
    with pytest.raises(Problem):
        app.rate_execution(key, "met")


def test_expired_or_interrupted_trial_cannot_resume(workspace):
    f = workspace
    release = start(f)
    conversation(f, "trial", repeat=14)
    scheduled(f)
    with f.app.db:
        f.app.db.execute(
            "UPDATE discovery_executions SET state='running' WHERE release=?", (release,)
        )
    f.app.close()
    f.app = App(f.home, labelled)
    f.app.refresh()
    assert f.app.overview()["pilot"]["history"][0]["state"] == "reverted"
    signature = f.app.overview()["pilot"]["proposal"]["signature"]
    next_item = f.app.evaluate_pilot(signature)["pilot"]["history"][0]
    f.app.delegate_pilot(next_item["id"], True)
    with f.app.db:
        f.app.db.execute(
            "UPDATE discovery_pilots SET created='2020-01-01T00:00:00+00:00' WHERE id=?",
            (next_item["id"],),
        )
    assert f.app.overview()["pilot"]["history"][0]["state"] == "expired"
    with pytest.raises(Problem):
        f.app.delegate_pilot(next_item["id"], True)


@pytest.mark.parametrize("size", [6, 12, 18, 23])
def test_generated_boundary_cases_preserve_pairs_and_reject_slow_candidate(
    workspace, size, monkeypatch
):
    from obo import discovery_harness as harness

    config = {**workspace.app.config, "discovery": {**harness.DEFAULTS, "scan_batch": size}}
    candidate = pilot.candidate(config)
    limit = min(24, 2 * size)
    assert candidate["discovery"] == {**config["discovery"], "scan_batch": limit}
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

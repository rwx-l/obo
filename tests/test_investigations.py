import json
from datetime import datetime, timedelta

import pytest

from obo import automatic, discovery_harness, outcomes
from obo.app import now
from obo.common import Problem
from obo.desktop import Bridge

from .support import CONNECTION, conversation
from .test_automatic import check, restart
from .test_benchmark import perfect
from .test_configuration import configuration_page
from .test_discovery_harness import proposal
from .test_evolution import read, save
from .test_problem_review import GAP, REVIEW, empty_scans


def start(f, recheck=False):
    empty_scans(f)
    f.app.configure(
        CONNECTION,
        {"experiments": "compare", "practice": False, "daily": 75, "recheck_empty": recheck},
    )
    f.app.sender = lambda *_: GAP
    assert check(f)["remaining"] == 74


def case(f):
    (item,) = read(f)["investigations"]
    return item


def detected():
    return {
        "patterns": [
            {
                "title": "Require checksums",
                "citations": ["E1"],
                "observation": "The rule says optional.",
                "expected_behavior": "Require checksums.",
            }
        ]
    }


def test_rechecks_are_opt_in_bounded_and_do_not_modify_history(workspace):
    f = workspace
    with pytest.raises(Problem, match="comparisons"):
        automatic.validate({"recheck_empty": True, "experiments": "off"}, CONNECTION)
    start(f, True)
    originals = f.app.overview()["executions"]

    def send(_, data):
        ctx = json.loads(data["messages"][1]["content"])
        assert not ctx["previous"] and "current_assets" not in ctx
        assert "Install pytest." in str(ctx)
        f.calls.append(ctx)
        return detected() if len(f.calls) == 2 else {"patterns": []}

    f.app.sender = send
    for n in range(3):
        if n == 1:
            restart(f)
            f.app.refresh()
        assert check(f)["remaining"] == 73 - n
        assert len(f.calls) == n + 1
    assert f.app.overview()["executions"] == originals and not f.app.discoveries()
    assert "Install pytest." not in str(read(f)["history"])
    assert sum(bool(r["positions"]) for r in case(f)["rechecks"].values()) == 1
    f.app.sender = lambda *_: detected()
    check(f)
    f.app.sender = lambda *_: {"patterns": []}
    check(f)
    assert case(f)["status"] == "Blocked" and "disagreed" in case(f)["action"]
    assert check(f)["remaining"] == 69
    for r in originals:
        f.app.rate_execution(r["id"], "met")
    assert case(f)["status"] == "Disproven"
    assert not read(f)["plan"]


def test_missing_evidence_and_revocation_do_not_resend_history(workspace):
    f = workspace
    start(f, True)
    for path in f.source.glob("*.jsonl"):
        path.write_text("")

    def send(_, data):
        f.calls.append(data)
        return {"patterns": []}

    f.app.sender = send
    assert check(f)["remaining"] == 74
    assert list(case(f)["rechecks"].values()) == [{"unavailable": True}]
    f.app.configure(CONNECTION, {"experiments": "compare", "practice": False, "daily": 75})
    assert check(f)["remaining"] == 73
    assert "checksum policy" in str(f.calls) and "Install pytest." not in str(f.calls)


def test_rated_miss_triggers_recall_study_and_new_evidence_waits(workspace, monkeypatch):
    from obo import app

    f = workspace
    start(f)
    original = case(f)
    f.app.sender = lambda *_: detected()
    check(f)
    f.app.sender = lambda *_: {"patterns": []}
    check(f)
    assert case(f)["status"] == "Blocked"
    f.app.rate_execution(original["examples"][0], "missed")
    study = next(s for s in read(f)["studies"] if s.get("investigation_id") == original["id"])
    assert study["target"] == "recall" and study["issue"] is None
    monkeypatch.setattr(app, "now", (datetime.fromisoformat(now()) + timedelta(days=8)).isoformat)
    for i in range(3):
        conversation(f, f"new-{i}")
        f.app.refresh()
        f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    item = next(i for i in read(f)["plan"] if i["key"] == "empty-scans")
    assert item["review_deferred"] and not item.get("review_pending")
    assert case(f)["attempts"] == [study["id"]]


def test_investigation_survives_retired_objective_tries_two_distinct_fixes_then_stops(workspace):
    f = workspace
    start(f)
    item = case(f)
    f.app.rate_execution(item["examples"][0], "met")
    assert not read(f)["plan"]
    policy = read(f)["mandate"]
    paused = save(f, policy, [dict(g, enabled=g["id"] != "quality") for g in policy["goals"]])
    assert case(f)["status"] == "Paused" and check(f)["remaining"] == 74
    save(f, paused["mandate"], policy["goals"])
    plans = []

    def send(settings, data):
        ctx = json.loads(data["messages"][1]["content"])
        assert "Install pytest." not in str(ctx)
        if "objective" in ctx:
            plans.append(ctx)
            return {
                "field": "scan_output_tokens",
                "value": 5100 - len(plans) * 100,
                "hypothesis": "Test output room.",
            }
        if "checksum policy" in ctx["exchanges"][0]["request"]:
            return {"patterns": []}
        return perfect(settings, data)

    f.app.sender = send
    for n in range(32):
        assert check(f)["remaining"] == 73 - n
        if n in (1, 12):
            restart(f)
            f.app.refresh()
    assert len(plans) == 2 and plans[1]["prior_results"][0]["value"] == 5000
    assert len(case(f)["attempts"]) == 2 and case(f)["status"] == "Blocked"
    assert check(f)["remaining"] == 42
    assert discovery_harness.effective(f.app.config) == discovery_harness.DEFAULTS
    f.app.delete("DELETE")
    assert not read(f)["investigations"]


def test_adoption_requires_live_results_and_reopens_on_recurrence(workspace):
    f = workspace
    start(f)

    def send(settings, data):
        ctx = json.loads(data["messages"][1]["content"])
        if "objective" in ctx:
            return {
                "field": "scan_output_tokens",
                "value": 4900,
                "hypothesis": "Test a smaller reply.",
            }
        if "checksum policy" in ctx["exchanges"][0]["request"]:
            if data["max_completion_tokens"] == 4900 and "optional" in ctx["exchanges"][0]["reply"]:
                return detected()
            return {"patterns": []}
        return perfect(settings, data)

    f.app.sender = send
    for _ in range(17):
        assert not check(f)["paused"]
    assert case(f)["status"] == "Needs approval"
    assert discovery_harness.effective(f.app.config) == discovery_harness.DEFAULTS
    f.app.adopt_harness(proposal(f.app, scan_output_tokens=4900)["adoption"])
    assert case(f)["status"] == "Monitoring"
    for i in range(3):
        conversation(f, f"after-{i}")
        f.app.refresh()
        f.app.sender = lambda *_: {"patterns": []}
        f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
        key = f.app.overview()["executions"][0]["id"]
        f.app.rate_execution(key, "met")
    assert case(f)["status"] == "Resolved"
    f.app.rate_execution(key, "missed")
    assert case(f)["status"] == "Reopened"


def test_repeated_corrections_follow_exact_findings(workspace):
    f = workspace
    for key in ("one", "two"):
        outcomes.action(f.app, now(), "Edited step", key)
    f.app.configure(CONNECTION, {"experiments": "compare", "practice": False})
    f.app.sender = lambda *_: REVIEW
    check(f)
    for key in ("other", "one"):
        outcomes.action(f.app, now(), "worked", key)
    assert case(f)["status"] == "Monitoring"
    outcomes.action(f.app, now(), "worked", "two")
    assert case(f)["status"] == "Resolved"
    outcomes.action(f.app, now(), "recurred", "one")
    assert case(f)["status"] == "Reopened"


def test_direction_can_rate_original_scans_and_inspect_history(workspace):
    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    start(f)
    f.app.configure(CONNECTION)
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, Bridge(f.app, None).invoke)
        page.get_by_text("Check original scans", exact=True).click()
        for key in case(f)["examples"]:
            page.get_by_label(f"Scan #{key}", exact=True).select_option("met")
        page.get_by_text("Self-Improvement · Disproven", exact=True).wait_for()
        page.get_by_role("button", name="Explain Investigations").click()
        page.get_by_role("note").wait_for()
        page.get_by_role("button", name="History", exact=True).click()
        page.get_by_label("Filter history").select_option(label="Investigations")
        page.get_by_text(
            "Check whether empty scans missed feedback · Disproven", exact=True
        ).first.wait_for()
        page.get_by_role("button", name="Settings", exact=True).click()
        page.get_by_label("Discovery experiments").select_option("compare")
        consent = page.get_by_label("Recheck empty scans", exact=True)
        assert not consent.is_checked()
        consent.check()
        page.get_by_label("Discovery experiments").select_option("off")
        page.get_by_label("Discovery experiments").select_option("compare")
        assert not consent.is_checked()
        browser.close()

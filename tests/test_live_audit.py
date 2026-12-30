import json

from obo.common import MeteredReply

from .support import CONNECTION
from .test_batches import scheduled
from .test_evolution import read


def judge(f, issue="clear", example=None):
    def send(_, body):
        f.calls.append(json.loads(body["messages"][1]["content"]))
        return MeteredReply({"issue": issue, "example": example}, 90, 10)

    f.app.sender = send
    return scheduled(f)


def test_auditor_must_recognise_known_defects_before_reviewing_live_work(workspace):
    f = workspace
    f.app.configure(CONNECTION, {"audit": True, "daily": 6})
    assert judge(f)["remaining"] == 5
    assert judge(f)["remaining"] == 4
    assert not judge(f)["paused"]
    assert len(f.calls) == 2
    panel = read(f)["audit"]
    assert panel["blocked"] and panel["checks"] == 2
    assert panel["expected"] == "missed" and panel["actual"] == "clear"
    assert "missed" not in str(f.calls)
    assert not panel["results"]


def calibrate(f, daily=15):
    f.app.configure(CONNECTION, {"audit": True, "daily": daily})
    for issue in ("clear", "missed", "inaccurate", "unsupported", "unnecessary"):
        assert not judge(f, issue, None if issue == "clear" else 1)["paused"]
    assert {sample["operation"] for sample in f.calls[-5:]} == {
        "scan",
        "assessment",
        "diagnosis",
        "discussion",
    }
    assert not read(f)["audit"]["blocked"]


def scan(f):
    from .support import package_pattern

    f.app.sender = lambda _, data: package_pattern(data)
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    return f.app.overview()["executions"][0]["id"]


def test_sample_uses_exact_approved_context_and_keeps_ratings_separate(workspace):
    f = workspace
    calibrate(f)
    key = scan(f)
    assert read(f)["audit"]["pending"] == 1
    assert judge(f, "unsupported", 2)["remaining"] == 9
    sample = f.calls[-1]
    assert sample["operation"] == "scan" and len(sample["input"]["exchanges"]) == 2
    assert "Install pytest." in str(sample) and sample["result"]["patterns"]
    assert judge(f)["remaining"] == 9
    view = read(f)
    (row,) = view["audit"]["results"]
    assert row["execution"] == key and row["issue"] == "unsupported" and row["example"] == 2
    assert row["tokens"] == 100 and row["human"] is None
    assert view["progress"][0]["missed"] == 0
    assert "Install pytest." not in str(view)
    f.app.rate_execution(key, "met")
    (row,) = read(f)["audit"]["results"]
    assert row["human"] == "met" and row["issue"] == "unsupported"
    assert not row["corroborated"]


def test_later_correction_supports_a_study_and_a_human_override_withdraws_it(workspace):
    f = workspace
    calibrate(f)
    key = scan(f)
    judge(f, "inaccurate", 1)
    assert not read(f)["studies"]
    (card,) = f.app.discoveries()
    args = card["id"], card["version"]
    f.app.confirm_discovery(*args, "Initial")
    f.app.confirm_discovery(*args, "Private correction", "Initial")
    view = read(f)
    (study,) = view["studies"]
    assert study["job"] == "scan" and study["goal"] == "quality"
    assert "inaccurate" in study["title"] and f"#{key}" in study["evidence"]
    assert "Private correction" not in str(view)
    assert view["audit"]["results"][0]["corroborated"]
    f.app.rate_execution(key, "met")
    assert not read(f)["studies"]
    assert judge(f)["remaining"] == 9


def test_operator_can_review_an_exception_and_turn_off_audits_in_manual_mode(workspace):
    import pytest

    from obo.desktop import Bridge

    from .test_configuration import configuration_page

    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    calibrate(f)
    key = scan(f)
    judge(f, "consequential", 1)
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, Bridge(f.app, None).invoke)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        click("Evolution")
        click("Review 1 audit exception")
        page.get_by_text("Consequential advice", exact=False).first.click()
        page.get_by_role("button", name="Open example 1").wait_for()
        page.get_by_label(f"Your rating for request #{key}").select_option("met")
        page.get_by_text("No audit exceptions awaiting review.", exact=True).wait_for()
        click("Audit settings")
        option = page.get_by_label("Audit a sample of live Discovery results")
        assert option.is_checked()
        option.uncheck()
        click("Save and index")
        page.get_by_text("Live audits are off.", exact=False).first.wait_for()
        # Self-Improvement keeps its own schedule. Scans stay manual.
        schedule = f.app.config["schedule"]
        assert not schedule["audit"] and schedule["mode"] == "manual"
        assert read(f)["audit"]["results"][0]["human"] == "met"
        browser.close()


def test_comparison_counts_audit_flags_without_crediting_goals(workspace):
    from .test_discovery_harness import proposal

    f = workspace
    f.app.adopt_harness(proposal(f.app, scan_batch=10)["adoption"])
    calibrate(f)
    scan(f)
    judge(f, "missed", 1)
    (check,) = read(f)["followups"]
    assert check["live"]["audit_flags"] == check["live"]["audited"] == 1
    assert check["live"]["unknown"] == 1 and not check["live"]["missed"]
    assert check["status"] == "Observing"


def test_sampling_is_per_operation_and_includes_empty_results(workspace):
    f = workspace
    app = f.app
    scan(f)
    calibrate(f)
    assert not read(f)["audit"]["pending"]  # No retroactive access.
    (card,) = app.discoveries()
    key = card["id"]
    refs = [item["correction"]["ref"] for item in app.discovery(key)["examples"]]
    app.sender = lambda *_: {"assessment": None, "citations": refs}
    app.analyse_discovery(app.preview_discovery(key, refs, True)["token"])
    app.sender = lambda *_: {"finding": None, "citations": refs}
    app.analyse_discovery(app.preview_discovery(key, refs)["token"])
    app.sender = lambda *_: {"reply": "Check the rule."}
    for n in range(7):
        app.send_discussion(app.discussion(key, refs)["token"], f"Question {n}")
    assert read(f)["audit"]["pending"] == 4
    for _ in range(4):
        assert not judge(f, "uncertain", 2)["paused"]
    assessment, diagnosis, first, sixth = f.calls[-4:]
    assert assessment["result"]["assessment"] is None
    assert diagnosis["result"]["finding"] is None
    assert first["input"]["question"] == "Question 0"
    assert sixth["input"]["question"] == "Question 5"
    view = read(f)
    assert all(r["review"] and r["ref"] == refs[1] for r in view["audit"]["results"])
    assert not view["studies"] and "Question 5" not in str(view)


def test_invalid_citation_pauses_scheduled_work_and_never_rates_the_request(workspace):
    f = workspace
    calibrate(f)
    scan(f)
    status = judge(f, "unsupported", 3)
    assert "Invalid audit result" in status["paused"]
    assert judge(f)["remaining"] == status["remaining"] == 9
    assert not read(f)["audit"]["results"]
    assert not f.app.overview()["executions"][0]["data"].get("verdict")


def test_restart_and_connection_changes_discard_samples_and_isolate_checks(workspace):
    from .test_automatic import restart

    f = workspace
    calibrate(f)
    scan(f)
    restart(f)
    assert judge(f)["remaining"] == 10
    assert read(f)["audit"]["checks"] == 5
    (card,) = f.app.discoveries()
    refs = [item["correction"]["ref"] for item in f.app.discovery(card["id"])["examples"]]
    f.app.sender = lambda *_: {"reply": "Sensitive reply"}
    f.app.send_discussion(f.app.discussion(card["id"], refs)["token"], "Private question")
    assert read(f)["audit"]["pending"] == 1
    f.app.configure({**CONNECTION, "model": "other"}, {"audit": True})
    panel = read(f)["audit"]
    assert not panel["pending"] and not panel["checks"]
    judge(f)
    assert "Private question" not in str(f.calls)
    f.app.delete("DELETE")
    f.app.configure(CONNECTION, {"audit": True})
    assert not read(f)["audit"]["checks"]


def test_recurring_issue_after_clear_audit_calls_for_human_review(workspace):
    from obo import outcomes
    from obo.app import now

    f = workspace
    calibrate(f)
    key = scan(f)
    judge(f)
    (card,) = f.app.discoveries()
    outcomes.action(f.app, now(), "recurred", card["id"])
    (row,) = read(f)["audit"]["results"]
    assert row["review"] and row["recurred"] == 1 and not row["corroborated"]
    f.app.rate_execution(key, "missed")
    assert not read(f)["audit"]["results"][0]["review"]


def test_automatic_scan_precedes_auditor_and_uses_the_same_cap(workspace):
    f = workspace
    f.app.configure(CONNECTION, {"mode": "automatic", "audit": True, "exchanges": 1, "daily": 1})
    f.app.sender = lambda *_: {"patterns": []}
    assert scheduled(f)["remaining"] == 0
    assert judge(f)["remaining"] == 0 and not f.calls
    panel = read(f)["audit"]
    assert panel["pending"] == 1 and not panel["checks"]


def test_planner_only_gets_aggregate_evidence_and_respects_paused_quality(workspace):
    from .test_evolution import save

    f = workspace
    calibrate(f)
    key = scan(f)
    judge(f, "unsupported", 2)
    f.app.rate_execution(key, "missed")
    f.app.configure(CONNECTION, {"audit": True, "experiments": "compare", "practice": False})
    policy = read(f)["mandate"]
    paused = save(f, policy, [dict(g, enabled=g["id"] != "quality") for g in policy["goals"]])
    assert not paused["studies"]
    assert judge(f)["remaining"] == 4

    def decline(_, body):
        f.calls.append(json.loads(body["messages"][1]["content"]))
        return {"field": None, "value": None, "hypothesis": "Insufficient evidence."}

    save(f, paused["mandate"], policy["goals"])
    f.app.sender = decline
    assert scheduled(f)["remaining"] == 3
    context = f.calls[-1]
    assert context["priority"] == "quality" and "unsupported" in context["objective"]
    assert "Install pytest." not in str(context) and "exchanges" not in context
    assert read(f)["studies"][0]["state"] == "declined"


def test_samples_expire_and_are_discarded_when_discussion_is_cleared(workspace, monkeypatch):
    from obo import live_audit

    f = workspace
    calibrate(f)
    scan(f)
    (card,) = f.app.discoveries()
    refs = [item["correction"]["ref"] for item in f.app.discovery(card["id"])["examples"]]
    f.app.sender = lambda *_: {"reply": "Private advice"}
    result = f.app.send_discussion(f.app.discussion(card["id"], refs)["token"], "Question")
    assert read(f)["audit"]["pending"] == 2
    f.app.clear_discussion(result["token"])
    assert read(f)["audit"]["pending"] == 1
    later = live_audit.time.monotonic() + 3601
    monkeypatch.setattr(live_audit.time, "monotonic", lambda: later)
    assert judge(f)["remaining"] == 10
    assert not read(f)["audit"]["pending"]

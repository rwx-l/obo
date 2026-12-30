from obo import discovery_harness as harness
from obo.common import MeteredReply

from .support import conversation
from .test_batches import adopted_batch, scheduled
from .test_evolution import read


def test_batch_followup_separates_throughput_from_quality_and_never_restores(workspace):
    f = workspace
    # The operator adopts the offered limit. Delegated adoption would save it the same way.
    adopted_batch(f, "compare")
    app = f.app
    app.sender = lambda *_: MeteredReply({"patterns": []}, 100, 20)
    conversation(f, "more", repeat=54)
    scheduled(f)

    view = read(f)
    (check,) = view["followups"]
    assert check["title"] == "Scan · Exchanges per scan 12 → 18"
    assert check["phase"] == "active" and check["status"] == "Observing"
    assert check["baseline"]["units"] > 0 and check["baseline"]["tokens"] is None
    assert check["live"]["requests"] == 3
    assert check["live"]["units"] == 54
    assert check["live"]["tokens"] == 360
    assert check["live"]["unknown"] == 3
    assert read(f)["history"] == view["history"]

    requests = [r["id"] for r in app.overview()["executions"] if r["units"] == 18]
    assert len(requests) == 3
    for key in requests:
        app.rate_execution(key, "met")
    assert read(f)["followups"][0]["status"] == "Fewer requests"
    app.rate_execution(requests[0], "missed")
    app.check_improvements(str(f.project), str(f.source))
    view = read(f)
    (check,) = view["followups"]
    assert check["status"] == "Review"
    assert check["live"]["missed"] == 1 and check["live"]["met"] == 2
    assert any(e["kind"] == "followup" and e["data"]["check"] == check for e in view["history"])
    # Follow-up only reports. The adopted limit stays until a study or the operator changes it.
    assert harness.effective(app.config)["scan_batch"] == 18
    assert "Install pytest." not in str(view)


def test_setting_followup_limits_evidence_to_the_adoption_and_affected_operation(workspace):
    from .support import CONNECTION, package_pattern
    from .test_discovery_harness import proposal

    f = workspace
    app = f.app
    app.sender = lambda _, data: package_pattern(data)
    refs = app.scan_batch()["refs"]
    app.analyse_scan(app.preview_scan(refs)["token"])
    key = app.discoveries()[0]["id"]

    def discuss():
        app.sender = lambda *_: MeteredReply({"reply": "OK"}, 75, 5)
        app.send_discussion(app.discussion(key, refs)["token"], "Private question")

    discuss()
    app.adopt_harness(proposal(app, discussion_turns=2)["adoption"])
    discuss()
    first = app.overview()["executions"][0]["id"]
    app.rate_execution(first, "missed")
    app.configure({**CONNECTION, "model": "different"})
    discuss()
    app.configure(CONNECTION)
    app.adopt_harness(proposal(app, discussion_turns=8)["adoption"])
    discuss()
    app.adopt_harness(proposal(app, discussion_turns=2)["adoption"])
    discuss()

    view = read(f)
    latest, middle, original = view["followups"]
    assert original["job"] == "discussion"
    assert original["baseline"]["requests"] == original["live"]["requests"] == 1
    assert original["live"]["missed"] == 1 and original["phase"] == "superseded"
    assert middle["live"]["requests"] == 1 and middle["live"]["tokens"] == 80
    assert latest["live"]["unknown"] == 1 and latest["live"]["missed"] == 0
    assert latest["phase"] == "active" and latest["status"] == "Observing"
    assert "Private question" not in str(view)
    assert "tracking" not in str(view["history"])
    app.delete("DELETE")
    assert not read(f)["followups"]


def test_later_corrections_and_recurring_fixes_flag_only_the_linked_request(workspace):
    from obo import outcomes
    from obo.app import now

    from .support import package_pattern
    from .test_discovery_harness import proposal

    f = workspace
    app = f.app
    app.adopt_harness(proposal(app, scan_batch=10, discussion_turns=2)["adoption"])
    app.sender = lambda _, data: package_pattern(data)
    app.analyse_scan(app.preview_scan(app.scan_batch()["refs"])["token"])
    (card,) = app.discoveries()
    args = card["id"], card["version"]
    app.confirm_discovery(*args, "Initial")
    app.confirm_discovery(*args, "Corrected", "Initial")
    app.resolve_discovery(*args, False)
    outcomes.action(app, now(), "recurred", card["id"])
    outcomes.action(app, now(), "recurred", "unrelated")
    view = read(f)
    scan, discussion = view["followups"]
    assert scan["live"]["corrections"] == 2
    assert scan["live"]["recurred"] == 1
    assert scan["status"] == "Review"
    assert scan["live"]["flagged"] == [app.overview()["executions"][0]["id"]]
    assert discussion["live"]["corrections"] == discussion["live"]["recurred"] == 0
    assert discussion["status"] == "Observing"
    assert "Corrected" not in str(view)
    assert app.scan_batch()["size"] == 10


def test_measured_cost_increase_surfaces_without_ratings_and_missing_usage_stays_unknown(workspace):
    from .support import package_pattern
    from .test_discovery_harness import proposal

    f = workspace
    app = f.app
    refs = app.scan_batch()["refs"]
    app.sender = lambda _, data: package_pattern(data)
    app.analyse_scan(app.preview_scan(refs)["token"])
    key = app.discoveries()[0]["id"]

    def sample(tokens):
        app.sender = lambda *_: MeteredReply({"reply": "OK"}, tokens, 10)
        for _ in range(3):
            app.send_discussion(app.discussion(key, refs)["token"], "Another question")

    sample(90)
    app.adopt_harness(proposal(app, discussion_turns=2)["adoption"])
    sample(190)
    check = read(f)["followups"][0]
    assert check["live"]["unknown"] == 3
    assert check["status"] == "Review" and "tokens" in check["action"]
    app.sender = lambda *_: {"reply": "OK"}
    app.send_discussion(app.discussion(key, refs)["token"], "Reply without usage")
    check = read(f)["followups"][0]
    assert check["live"]["tokens"] is None and check["status"] == "Observing"


def test_weekly_brief_opens_evidence_and_preserves_the_decision_in_history(workspace):
    import os

    import pytest

    from obo.desktop import Bridge

    from .test_configuration import configuration_page

    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    adopted_batch(f)
    conversation(f, "new", repeat=18)
    scheduled(f)
    key = f.app.overview()["executions"][0]["id"]
    f.app.rate_execution(key, "missed")
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, Bridge(f.app, None).invoke)
        page.get_by_role("button", name="Evolution", exact=True).click()
        page.get_by_role("button", name="Review live changes").click()
        page.get_by_role("heading", name="Live changes · 30 days").wait_for()
        page.get_by_text("Scan · Exchanges per scan 12 → 18", exact=True).click()
        page.get_by_text(
            "Check missed goals and failed requests in Evolution history.", exact=True
        ).wait_for()
        page.get_by_text(f"Recent flagged requests · #{key}", exact=True).wait_for()
        if (folder := os.getenv("OBO_TEST_CAPTURE")) is not None:
            page.screenshot(path=f"{folder}/live-change.png")
        table = page.get_by_role("table", name="Live comparison")
        pw.expect(table.get_by_role("row", name="Missed goals 0 1")).to_be_visible()
        page.set_viewport_size({"width": 800, "height": 740})
        assert page.locator("main.evolution").evaluate("el=>el.scrollWidth<=el.clientWidth")
        page.get_by_role("button", name="History", exact=True).click()
        page.get_by_label("Filter history").select_option("followup")
        page.locator("main.evolution summary").filter(has_text="Review").first.click()
        pw.expect(table).to_be_visible()
        browser.close()


def test_goal_rate_gain_needs_complete_ratings_and_survives_restart(workspace):
    from .support import package_pattern
    from .test_automatic import restart
    from .test_discovery_harness import proposal

    f = workspace
    app = f.app
    app.sender = lambda _, data: package_pattern(data)
    refs = app.scan_batch()["refs"]
    app.analyse_scan(app.preview_scan(refs)["token"])
    key = app.discoveries()[0]["id"]
    app.sender = lambda *_: {"reply": "OK"}

    def sample(ratings):
        ids = []
        for rating in ratings:
            app.send_discussion(app.discussion(key, refs)["token"], "Question")
            ids.append(app.overview()["executions"][0]["id"])
            app.rate_execution(ids[-1], rating)
        return ids

    before = sample(["met", "missed", "unknown"])
    app.adopt_harness(proposal(app, discussion_turns=2)["adoption"])
    after = sample(["met", "met", "met"])
    assert read(f)["followups"][0]["status"] == "Observing"
    app.rate_execution(before[-1], "met")
    assert read(f)["followups"][0]["status"] == "Higher goal rate"
    restart(f)
    f.app.refresh()
    assert read(f)["followups"][0]["status"] == "Higher goal rate"
    f.app.rate_execution(after[0], "unknown")
    assert read(f)["followups"][0]["status"] == "Observing"

import json
from datetime import datetime, timedelta

import pytest

from obo import guidance, outcomes, problem_review
from obo.app import now
from obo.common import MeteredReply, Problem
from obo.desktop import Bridge

from .support import CONNECTION, conversation
from .test_automatic import check, restart
from .test_configuration import configuration_page
from .test_evolution import read, save

REVIEW = {
    "problem": "The same finding keeps coming back.",
    "cause": "The proposed fix may be too broad.",
    "fix": "Try narrowing the step to this project.",
    "check": "Compare the next two cases with a different project as a control.",
}
GAP = {
    "problem": "There are no ratings for these empty scans.",
    "cause": None,
    "fix": None,
    "check": "Check for a reusable correction in each source exchange.",
}


def empty_scans(f, count=3):
    f.app.sender = lambda *_: {"patterns": []}
    for n in range(count):
        conversation(f, f"empty-{n}")
        f.app.refresh()
        f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])


def enable(f, reply):
    f.app.configure(CONNECTION, {"experiments": "compare", "daily": 3})

    def send(_, body):
        f.calls.append(json.loads(body["messages"][1]["content"]))
        return MeteredReply(reply, 100, 30)

    f.app.sender = send


def test_gap_is_a_question_and_only_aggregate_counts_leave_the_project(workspace):
    f = workspace
    f.app.configure(CONNECTION, {"experiments": "off"})
    empty_scans(f)
    (objective,) = read(f)["plan"]
    assert objective["key"] == "empty-scans" and "review_pending" not in objective
    assert not f.app.schedule_scope() and not f.calls
    enable(f, GAP)
    policy = read(f)["mandate"]
    save(f, policy, [dict(g, enabled=g["id"] != "quality") for g in policy["goals"]])
    assert check(f)["remaining"] == 3 and not f.calls
    save(f, read(f)["mandate"], policy["goals"])
    assert read(f)["plan"][0]["review_pending"] and not f.calls
    assert check(f)["remaining"] == 2
    assert f.calls == [
        {
            "priority": "quality",
            "observations": {
                "unrated_empty_scans": 3,
                "exchanges": 5,
                "current_config": True,
            },
        }
    ]
    restart(f)
    f.app.refresh()

    def synthetic(_, body):
        context = json.loads(body["messages"][1]["content"])
        assert "checksum policy" in context["exchanges"][0]["request"]
        assert "Install pytest." not in str(body)
        return {"patterns": []}

    f.app.sender = synthetic
    assert check(f)["remaining"] == 1
    view = read(f)
    assert view["plan"][0]["review"] == GAP
    assert not view["studies"] and not view["effort"]["quality"]["runs"]
    (event,) = [e for e in view["history"] if e["kind"] == "problem"]
    assert event["data"]["tokens"] == 130
    assert "Install pytest." not in str(event)
    f.app.rate_execution(objective["examples"][0], "met")
    assert not read(f)["plan"]
    assert check(f)["remaining"] == 0
    assert len(f.calls) == 1
    assert event in read(f)["history"]


def test_corrections_review_is_advisory_and_changed_evidence_has_a_cooldown(workspace, monkeypatch):
    from obo import app

    f = workspace
    for action in ("Edited step", "Reopened"):
        outcomes.action(f.app, now(), action, "Private finding")
    enable(f, REVIEW)
    original = dict(f.app.config)
    assert check(f)["remaining"] == 2
    assert f.calls == [
        {
            "priority": "effort",
            "observations": {
                "step_edits": 1,
                "reopenings": 1,
                "findings": 1,
            },
        }
    ]
    assert read(f)["plan"][0]["review"] == REVIEW
    assert original == f.app.config and not read(f)["adoptions"]["items"]
    outcomes.action(f.app, now(), "Edited step", "Another finding")
    assert check(f)["remaining"] == 2
    (item,) = read(f)["plan"]
    assert item["review_deferred"] and "review" not in item
    monkeypatch.setattr(app, "now", (datetime.fromisoformat(now()) + timedelta(days=8)).isoformat)
    assert check(f)["remaining"] == 2 and len(f.calls) == 2
    assert check(f)["remaining"] == 2
    assert read(f)["plan"][0]["review"] == REVIEW


def test_invalid_review_pauses_without_saving_or_deploying(workspace):
    f = workspace
    empty_scans(f)
    enable(f, {**REVIEW, "settings": {"scan_batch": 24}})
    assert "Invalid problem review" in check(f)["paused"]
    assert not any(e["kind"] == "problem" for e in read(f)["history"])
    assert check(f)["remaining"] == 2 and len(f.calls) == 1
    f.app.sender = lambda *_: GAP
    assert check(f, resume=True)["remaining"] == 1
    assert read(f)["plan"][0]["review"] == GAP


@pytest.mark.parametrize(
    "reply",
    [
        {},
        None,
        dict(REVIEW, problem=""),
        dict(REVIEW, check="x" * 401),
        dict(REVIEW, cause=None),
        dict(GAP, fix="Increase the limit."),
        dict(REVIEW, cause=3),
    ],
)
def test_problem_contract(reply):
    with pytest.raises(Problem, match="Invalid problem review"):
        problem_review.validate(reply)


def test_advice_in_direction_history_and_library(workspace):
    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    for action in ("Edited step", "Reopened"):
        outcomes.action(f.app, now(), action, "Private finding")
    enable(f, REVIEW)
    assert not check(f)["paused"]
    f.app.configure(CONNECTION)
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, Bridge(f.app, None).invoke)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        page.get_by_text("Model review · Unverified").wait_for()
        for value in REVIEW.values():
            page.get_by_text(value, exact=False).wait_for()
        click("Review requests")
        page.get_by_label("Filter history").select_option(label="Problem reviews")
        page.get_by_text("Reduce repeated manual corrections", exact=True).first.click()
        page.get_by_text(REVIEW["fix"], exact=False).wait_for()
        click("Settings")
        page.get_by_label("Discovery experiments").select_option("compare")
        page.get_by_text("Saving allows scheduled problem reviews", exact=False).wait_for()
        page.get_by_label("Discovery experiments").select_option("off")
        click("Agent files")
        click("Specs")
        page.get_by_text("Problem review format", exact=True).first.click()
        pw.expect(page.get_by_role("rowheader")).to_have_text(
            ["Problem", "Possible cause", "Suggested fix", "How to check"]
        )
        click("Source")
        page.get_by_text("A review describes one issue", exact=False).wait_for()
        assert problem_review.PROMPT.count(guidance.text("specs/problem-review.md")) == 1
        assert len(f.calls) == 1
        browser.close()


def test_empty_scan_review_links_to_source_and_retires_on_rating(workspace):
    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    empty_scans(f)
    enable(f, GAP)
    assert check(f)["remaining"] == 2
    key = read(f)["plan"][0]["examples"][0]
    f.app.configure(CONNECTION, {"experiments": "off"})
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, Bridge(f.app, None).invoke)
        page.get_by_text(GAP["check"], exact=False).wait_for()
        assert not page.get_by_text("Suggested fix", exact=False).count()
        page.get_by_role("button", name="Review requests", exact=True).click()
        page.locator("summary").filter(has_text=f"#{key} ·").first.click()
        page.get_by_text("Source exchanges", exact=True).first.click()
        page.get_by_role("button", name="E1", exact=True).first.wait_for()
        page.locator(f"#verdict{key}").select_option("met")
        page.get_by_role("button", name="Direction", exact=True).click()
        page.get_by_text("No active objectives", exact=False).wait_for()
        page.get_by_role("button", name="Docs", exact=True).click()
        topics = page.get_by_role("group", name="Manual topics")
        topics.get_by_role("button", name="Automation and experiments").click()
        page.get_by_role("button", name="problem reviews", exact=True).click()
        page.get_by_role("article", name="Current objectives").get_by_text(
            "three unrated scans", exact=False
        ).wait_for()
        assert len(f.calls) == 1
        browser.close()


def test_failed_requests_and_slow_scans_get_separate_reviews(workspace):
    f = workspace
    for n in range(10):
        with outcomes.execution(
            f.app.db,
            f.app.config,
            now(),
            "scan",
            f.app.preview_scan(f.app.scan_batch()["refs"])["data"],
            1,
        ) as record:
            record["verdict"] = "met"
        f.app.db.execute(
            "UPDATE discovery_executions SET seconds=? WHERE id=(SELECT max(id) FROM discovery_executions)",
            (1 if n < 5 else 3,),
        )
    f.app.sender = lambda *_: {"bad": True}
    for _ in range(2):
        with pytest.raises(Problem):
            f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    enable(f, GAP)
    assert check(f)["remaining"] == 2
    assert f.calls[0]["observations"]["failed_requests"] == 2
    assert check(f)["remaining"] == 1
    assert f.calls[1]["observations"]["recent_seconds_per_exchange"] == 3
    assert f.calls[1]["observations"]["earlier_seconds_per_exchange"] == 1
    assert "Install pytest." not in str(f.calls)
    assert check(f)["remaining"] == 1
    for n in range(5):
        with outcomes.execution(
            f.app.db,
            f.app.config,
            now(),
            "scan",
            f.app.preview_scan(f.app.scan_batch()["refs"])["data"],
            1,
        ) as record:
            record["verdict"] = "met"
        if n == 2:
            cases = {c["key"]: c["status"] for c in read(f)["investigations"]}
            assert cases == {"scan-failed requests": "Resolved", "latency": "Monitoring"}
    assert [c["status"] for c in read(f)["investigations"]] == ["Resolved", "Resolved"]

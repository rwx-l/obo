import os

import pytest

from obo.common import Problem
from obo.desktop import Bridge

from .support import CONNECTION
from .test_automatic import restart
from .test_batches import baseline
from .test_discovery_harness import proposal


def read(f):
    return f.app.evolution(str(f.project), str(f.source))


def local(f):
    # With experiments off, the local harness proposes settings instead of waiting for usage.
    f.app.configure(CONNECTION, {"experiments": "off"})


def save(f, mandate, goals):
    return f.app.save_mandate(str(f.project), str(f.source), mandate["revision"], goals)


def test_priorities_persist_and_reorder_live_work_without_granting_authority(workspace):
    f = workspace
    baseline(f)
    for row in f.app.overview()["executions"]:
        f.app.rate_execution(row["id"], "missed")
    view = read(f)
    assert [item["goal"] for item in view["plan"]] == ["quality", "cost"]
    original = view["mandate"]
    goals = original["goals"]
    revised = save(f, original, [goals[3], *goals[:3], goals[4]])
    assert revised["plan"][0]["goal"] == "cost"
    assert revised["mandate"]["revision"] != original["revision"]
    with pytest.raises(Problem, match="changed"):
        save(f, original, goals)
    restart(f)
    f.app.refresh()
    assert read(f)["mandate"] == revised["mandate"]
    assert not read(f)["adoptions"]["items"]


def test_periodic_checks_record_transitions_only_and_delete_clears_them(workspace):
    f = workspace
    local(f)
    f.app.adopt_harness(proposal(f.app, discussion_turns=0)["adoption"])

    def check():
        return f.app.check_improvements(str(f.project), str(f.source))

    check()
    first = read(f)
    assert read(f)["history"] == first["history"]
    assert first["plan"][0]["status"] == "Proposed"
    policy = first["mandate"]
    goals = [dict(g, enabled=g["id"] != "capability") for g in policy["goals"]]
    paused = save(f, policy, goals)
    assert not paused["plan"] and paused["suspended"][0]["key"] == "discussion_turns"
    assert check()["review"]["suggestions"]
    save(f, paused["mandate"], policy["goals"])
    f.app.adopt_harness(proposal(f.app, discussion_turns=2)["adoption"])
    check()
    view = read(f)
    assert not view["plan"]
    assert [e["title"] for e in reversed(view["history"]) if e["kind"] == "objective"] == [
        "Opened",
        "Suspended",
        "Resumed",
        "Retired",
    ]
    assert not f.calls
    f.app.delete("DELETE")
    assert read(f)["mandate"]["revision"] == 0
    assert not any(e["kind"] == "objective" for e in read(f)["history"])


def test_experiments_and_restores_survive_between_checks(workspace):
    from .test_batches import adopted_batch

    f = workspace
    adopted = adopted_batch(f)
    f.app.restore_adoption(str(f.project), str(f.source), adopted["id"])
    view = read(f)
    title = adopted["title"]
    assert [e["title"] for e in reversed(view["history"]) if e["kind"] == "rollout"] == [
        f"{title} · adopted",
        f"{title} · restored",
    ]
    assert view["effort"]["cost"]["requests"] == 13
    # The restored configuration matches the study again, but a study is adopted once.
    assert len(view["adoptions"]["items"]) == 1 and not view["adoptions"]["offers"]
    assert "Install pytest." not in str(view)


def test_local_assessment_flags_repeat_regressions_without_changing_scores(workspace):
    from .test_discovery_harness import synthetic

    f = workspace
    f.app.sender = synthetic
    for _ in range(2):
        plan = proposal(f.app, discussion_turns=0)
        assert f.app.compare_harness(plan["token"])["regressions"] == [["discussion", "memory"]]
    initial = read(f)
    assert initial["effort"]["capability"]["requests"] == plan["requests"] * 2
    assert any("Repeated" in note for note in initial["assessment"])
    assert initial["progress"][0]["attempts"] == 0
    assert len([e for e in read(f)["history"] if e["kind"] == "assessment"]) == 1
    assert "R17" not in str(initial)


def test_operator_can_review_and_redirect_work_offline(workspace):
    from .test_configuration import configuration_page

    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    f.app.configure({"model": "", "endpoint": "", "secret": ""})
    f.app.adopt_harness(proposal(f.app, discussion_turns=0)["adoption"])
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, Bridge(f.app, None).invoke)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        click("Evolution")
        page.get_by_text("0 of 2 earlier turns", exact=False).first.wait_for()
        click("Edit priorities")
        click("Move Expand agent capabilities up")
        click("Save priorities")
        page.get_by_text("Priorities saved.").wait_for()
        click("Close")
        assert read(f)["mandate"]["goals"][1]["id"] == "capability"
        click("History")
        page.get_by_text("Priorities revised", exact=True).wait_for()
        for tab in ("Progress", "Experiments", "Direction"):
            click(tab)
            if (folder := os.getenv("OBO_TEST_CAPTURE")) is not None:
                page.screenshot(path=f"{folder}/evolution-{tab}.png")
            for width in (800, 940, 1240):
                page.set_viewport_size({"width": width, "height": 740})
                for selector in ("nav", "main.evolution"):
                    assert page.locator(selector).evaluate("el=>el.scrollWidth<=el.clientWidth")
        click("Review proposed settings")
        assert page.get_by_label("Discussion turns kept").input_value() == "2"
        assert not f.calls
        browser.close()


def test_plan_orders_authorized_replays_without_skipping_independent_checks(workspace):
    from .test_automatic import check
    from .test_evaluation_watch import enable, panel

    f = workspace
    f.app.adopt_harness(proposal(f.app, discussion_turns=0)["adoption"])
    enable(f)
    policy = read(f)["mandate"]
    assert not f.calls
    check(f)
    assert panel(f)["discussion"]["done"] == 1
    save(f, policy, [dict(g, enabled=g["id"] != "capability") for g in policy["goals"]])
    for _ in range(16):
        check(f)
    assert all(row["result"] for row in panel(f).values())
    assert len(f.calls) == 17
    assert read(f)["effort"]["quality"]["requests"] == 17


def test_only_matching_candidate_updates_proposal_status_and_spending(workspace):
    from .test_discovery_harness import synthetic

    f = workspace
    local(f)
    f.app.sender = synthetic
    f.app.adopt_harness(proposal(f.app, discussion_turns=0)["adoption"])
    target = read(f)["plan"][0]
    f.app.compare_harness(proposal(f.app, scan_batch=10)["token"])
    assert read(f)["plan"][0]["status"] == "Proposed"
    proposed = proposal(f.app, discussion_turns=target["settings"]["discussion_turns"])
    result = f.app.compare_harness(proposed["token"])
    item = read(f)["plan"][0]
    assert item["status"] == "Evaluated"
    assert item["usage"]["requests"] == proposed["requests"]
    assert item["usage"]["tokens"] == sum(
        result[side]["inputs"] + result[side]["outputs"] for side in ("current", "proposed")
    )


def test_project_switch_rejects_stale_mandates_and_keeps_history_private(workspace):
    from .support import project

    f = workspace
    initial = read(f)["mandate"]
    goals = initial["goals"]
    for invalid in (goals[:-1], goals[:4] + goals[:1], [dict(g, enabled=False) for g in goals]):
        with pytest.raises(Problem, match="priorities"):
            save(f, initial, invalid)
    original = save(f, initial, goals[::-1])["mandate"]
    other = project(f, "other")
    with pytest.raises(Problem, match="Refresh"):
        save(f, original, goals)
    view = f.app.evolution(str(other), str(f.source))
    assert view["mandate"] == initial
    assert not any(e["kind"] == "mandate" for e in view["history"])
    f.app.delete("DELETE")
    f.app.switch(str(f.project))
    assert read(f)["mandate"] == original


def test_repeated_regressions_suspend_the_proposal_until_evidence_changes(workspace):
    import json

    from .test_discovery_harness import synthetic

    f = workspace
    local(f)
    f.app.adopt_harness(proposal(f.app, discussion_turns=0)["adoption"])

    def unreliable(settings, data):
        context = json.loads(data["messages"][1]["content"])
        if "exchanges" not in context and context.get("previous"):
            return {"reply": "KEEP"}
        return synthetic(settings, data)

    f.app.sender = unreliable
    for _ in range(2):
        plan = proposal(f.app, discussion_turns=2)
        result = f.app.compare_harness(plan["token"])
        assert result["regressions"]
    view = read(f)
    assert not view["plan"]
    assert view["suspended"][0]["usage"]["tokens"] is None
    f.app.sender = synthetic
    f.app.compare_harness(proposal(f.app, discussion_turns=2)["token"])
    assert read(f)["plan"][0]["status"] == "Evaluated"

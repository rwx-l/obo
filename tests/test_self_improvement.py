import json

import pytest

from obo import discovery_harness as harness
from obo.common import Problem

from .support import CONNECTION, conversation
from .test_automatic import check, restart
from .test_discovery_harness import proposal, synthetic
from .test_evolution import read, save
from .test_pilot import baseline


def test_local_search_is_automatic_durable_and_never_edits_discovery(workspace):
    f = workspace
    f.app.configure({"model": "", "endpoint": "", "secret": ""})
    f.app.adopt_harness(proposal(f.app, discussion_turns=0, previous_pattern_limit=1)["adoption"])
    f.app.check_improvements(str(f.project), str(f.source))
    view = read(f)
    first, second = view["studies"]
    assert first["job"] == "discussion"
    assert first["probe"] == {
        "field": "discussion_turns",
        "before": 0,
        "after": 2,
        "candidates": [[0, 0], [1, 1], [2, 2]],
        "unit": "earlier turns",
    }
    assert second["probe"]["field"] == "previous_pattern_limit"
    assert second["probe"]["after"] == 5
    assert read(f)["studies"] == view["studies"]
    assert not f.calls and harness.effective(f.app.config)["discussion_turns"] == 0
    policy = view["mandate"]
    paused = save(f, policy, [dict(g, enabled=g["id"] != "capability") for g in policy["goals"]])
    assert not paused["studies"]
    f.app.delete("DELETE")
    assert not f.app.db.execute("SELECT * FROM improvement_studies").fetchall()


def planner(settings, data):
    if "Self-Improvement" in data["messages"][0]["content"]:
        return {
            "field": "discussion_turns",
            "value": 2,
            "hypothesis": "Earlier evidence improves recall.",
        }
    return synthetic(settings, data)


def test_automatic_comparison_resumes_and_records_only_validated_outcomes(workspace):
    f = workspace
    f.app.adopt_harness(proposal(f.app, discussion_turns=0)["adoption"])
    f.app.configure(CONNECTION, {"experiments": "compare", "daily": 9})

    def send(settings, data):
        f.calls.append(data)
        return planner(settings, data)

    f.app.sender = send
    for n in range(9):
        assert check(f)["remaining"] == 8 - n
        assert len(f.calls) == n + 1
        if n == 3:
            restart(f)
            f.app.refresh()
            assert read(f)["studies"][0]["state"] == "testing"
    view = read(f)
    item = view["studies"][0]
    assert item["state"] == "supported"
    assert item["before"]["memory"] == 0 and item["after"]["memory"] == 1
    assert item["before"]["tokens"] == item["after"]["tokens"] == 60
    assert item["before"]["requests"] == item["after"]["requests"] == 4
    assert view["effort"]["capability"]["tokens"] is None  # planner supplied no usage
    assert item["done"] == item["total"] == 9
    assert view["effort"]["capability"]["requests"] == 9
    assert harness.effective(f.app.config)["discussion_turns"] == 0
    assert not f.app.overview()["executions"]
    assert "R17" not in json.dumps(view)
    assert "Install pytest." not in json.dumps(f.calls)
    assert str(f.project) not in json.dumps(f.calls)
    assert not check(f)["remaining"] and len(f.calls) == 9


def batch_sender(settings, data):
    from .test_pilot import labelled

    if "Self-Improvement" in data["messages"][0]["content"]:
        return {"field": "scan_batch", "value": 18, "hypothesis": "Group 18 exchanges in one call."}
    return labelled(settings, data)


def test_authorized_batch_trial_uses_exact_winner_then_rolls_back(workspace):
    f = workspace
    baseline(f)
    app = f.app
    app.configure(
        CONNECTION, {"mode": "automatic", "exchanges": 1, "daily": 30, "experiments": "trial"}
    )
    app.sender = batch_sender
    for n in range(13):
        status = check(f)
        assert not status["paused"]
        assert status["remaining"] == 29 - n
        if n < 12:
            assert not app.overview()["pilot"]["history"]
    view = app.overview()
    pilot = view["pilot"]["history"][0]
    assert pilot["state"] == "trial" and pilot["data"]["size"] == 18
    assert read(f)["effort"]["cost"]["requests"] == 13
    assert app.scan_batch()["size"] == 12
    app.sender = lambda *_: {"patterns": []}
    conversation(f, "new", repeat=19)
    assert check(f)["pending"] == 1
    row = app.overview()["executions"][0]
    assert row["units"] == 18 and row["release"] == pilot["id"]
    restored = app.rate_execution(row["id"], "missed")
    assert restored["pilot"]["history"][0]["state"] == "reverted"
    assert check(f)["pending"] == 0
    assert check(f)["remaining"] == 15


def test_experiment_window(workspace):
    from obo.desktop import Bridge

    from .test_configuration import configuration_page

    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    f.app.adopt_harness(proposal(f.app, discussion_turns=0)["adoption"])

    def send(settings, data):
        f.calls.append(data)
        return planner(settings, data)

    f.app.sender = send
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, Bridge(f.app, None).invoke)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        click("Evolution")
        click("Experiments")
        page.get_by_text("2 earlier turns", exact=False).first.wait_for(timeout=3000)
        click("Experiment settings")
        policy = page.get_by_label("Discovery experiments")
        assert policy.input_value() == "off" and not f.calls
        policy.select_option("compare")
        page.get_by_label("Automatic requests per day").fill("1")
        click("Save and index")
        page.get_by_text("Earlier evidence improves recall.", exact=True).first.wait_for()
        assert len(f.calls) == 1 and f.app.config["schedule"]["mode"] == "manual"
        click("Experiment settings")
        policy.select_option("off")
        click("Save and index")
        page.get_by_text("Local checks only", exact=True).first.wait_for()
        assert not f.app.schedule_scope()
        browser.close()


def test_planner_cannot_change_authority_and_declines_are_terminal(workspace):
    f = workspace
    f.app.adopt_harness(proposal(f.app, discussion_turns=0)["adoption"])
    with pytest.raises(Problem, match="automatic discovery"):
        f.app.configure(CONNECTION, {"experiments": "trial"})
    f.app.configure(CONNECTION, {"experiments": "compare", "daily": 2})
    f.app.sender = lambda *_: {"field": "daily", "value": 100, "hypothesis": "More requests."}
    assert "Invalid experiment proposal" in check(f)["paused"]
    assert check(f)["remaining"] == 1
    f.app.sender = lambda *_: {"field": None, "value": None, "hypothesis": "No testable benefit."}
    assert check(f, True)["remaining"] == 0
    assert read(f)["studies"][0]["state"] == "declined"
    assert read(f)["effort"]["capability"]["requests"] == 1
    assert not f.app.overview()["pilot"]["history"]


def test_stale_batch_experiment_cannot_start_a_trial(workspace):
    f = workspace
    baseline(f)
    cfg = {"experiments": "trial", "mode": "automatic", "daily": 20}
    f.app.configure(CONNECTION, cfg)
    f.app.sender = batch_sender
    assert check(f)["remaining"] == 19
    f.app.configure(CONNECTION, {**cfg, "daily": 21})
    assert check(f)["remaining"] == 20
    assert read(f)["studies"][0]["state"] == "expired"
    assert not f.app.overview()["pilot"]["history"]


def test_comparison_mode_requires_explicit_delegation(workspace):
    f = workspace
    baseline(f)
    f.app.configure(CONNECTION, {"experiments": "compare", "mode": "automatic", "daily": 15})
    f.app.sender = batch_sender
    for _ in range(13):
        assert not check(f)["paused"]
    item = f.app.overview()["pilot"]["history"][0]
    assert item["state"] == "passed" and item["data"]["size"] == 18
    assert check(f)["remaining"] == 2
    f.app.delegate_pilot(item["id"], True)
    assert f.app.overview()["pilot"]["history"][0]["state"] == "trial"


def test_no_credit_for_identical_inputs_or_regressions():
    from obo import assurance

    a = {"scores": {"memory": 0, "precision": 1}, "false_positives": 0}
    b = {"scores": {"memory": 1, "precision": 1}, "false_positives": 0}
    assert assurance.verdict(a, b, distinct=False)[0] == "inconclusive"
    assert assurance.verdict(a, a)[0] == "inconclusive"
    assert assurance.verdict(a, b, target="precision")[0] == "inconclusive"
    assert assurance.verdict(a, {**b, "false_positives": 1})[0] == "rejected"
    assert (
        assurance.verdict(a, {"scores": {"memory": 1, "precision": None}, "false_positives": 0})[0]
        == "rejected"
    )


def test_prior_measurements_prevent_repeat_and_exclude_free_text(workspace):
    from obo import outcomes
    from obo.app import now

    f = workspace
    app = f.app
    app.adopt_harness(proposal(app, discussion_turns=0)["adoption"])
    app.configure(CONNECTION, {"experiments": "compare", "daily": 15})

    def send(settings, data):
        f.calls.append(data)
        return planner(settings, data)

    app.sender = send
    for _ in range(9):
        check(f)
    for _ in range(2):
        with outcomes.execution(app.db, app.config, now(), "discussion", f.calls[1], 1) as record:
            record["verdict"] = "missed"
    assert check(f)["remaining"] == 5
    context = json.loads(f.calls[-1]["messages"][1]["content"])
    assert context["prior_results"][0]["after"]["memory"] == 1
    assert "Earlier evidence" not in str(context)
    assert "Latest examples" not in str(context)
    assert read(f)["studies"][0]["state"] == "skipped"
    assert check(f)["remaining"] == 5


def test_failed_held_out_trial_is_retained_without_deployment(workspace):
    f = workspace
    baseline(f)
    f.app.configure(CONNECTION, {"experiments": "trial", "mode": "automatic", "daily": 20})

    def send(settings, data):
        f.calls.append(data)
        if len(f.calls) == 10:  # held-out candidate, after the two reference replays
            return {"patterns": []}
        return batch_sender(settings, data)

    f.app.sender = send
    for _ in range(13):
        assert not check(f)["paused"]
    trial = f.app.overview()["pilot"]["history"][0]
    assert trial["state"] == "blocked"
    assert "Held out" in trial["data"]["failures"][0]
    assert check(f)["remaining"] == 7
    event = next(e for e in read(f)["history"] if e["kind"] == "experiment")
    assert event["data"]["failed"] and event["data"]["after"]["matched"] == 15
    assert event["data"]["before"]["requests"] == 8
    assert event["data"]["after"]["requests"] == 4


def test_paused_priority_suspends_pending_requests_and_resumes_checkpoint(workspace):
    f = workspace
    f.app.adopt_harness(proposal(f.app, discussion_turns=0)["adoption"])
    f.app.configure(CONNECTION, {"experiments": "compare", "daily": 2})
    f.app.sender = planner
    assert check(f)["remaining"] == 1
    original = read(f)["mandate"]
    paused = save(
        f, original, [dict(g, enabled=g["id"] != "capability") for g in original["goals"]]
    )
    assert check(f)["remaining"] == 1
    save(f, paused["mandate"], original["goals"])
    assert check(f)["remaining"] == 0
    assert check(f)["remaining"] == 0
    assert read(f)["studies"][0]["done"] == 2

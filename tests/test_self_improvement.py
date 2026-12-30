import json

import pytest

from obo import discovery_harness as harness
from obo import problem_review
from obo.common import MeteredReply, Problem

from .support import CONNECTION, conversation, seed_long_discussion
from .test_automatic import check, restart
from .test_discovery_harness import proposal, synthetic
from .test_evolution import read, save
from .test_pilot import baseline
from .test_problem_review import REVIEW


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
    ctx = json.loads(data["messages"][1]["content"])
    if "Which format" in ctx.get("question", ""):
        history = str(ctx["previous"])
        if "Willow" in ctx["question"] or "Linden" not in history:
            answer = "ASK"
        elif (
            "payroll" in ctx["question"]
            and "except for payroll" in history
            and "changed." not in history
        ):
            answer = "CSV"
        else:
            answer = "JSON"
        return MeteredReply({"reply": answer}, 100 + len(ctx["previous"]), 5)
    if data["messages"][0]["content"] == problem_review.PROMPT:
        return REVIEW
    if "Self-Improvement" in data["messages"][0]["content"]:
        reply = {
            "field": "discussion_turns",
            "value": 12 if ctx["current"]["discussion_turns"] >= 2 else 2,
            "hypothesis": "Earlier evidence improves recall.",
        }
        if "editable_guidance" in ctx:
            reply["guidance"] = None
        return reply
    return synthetic(settings, data)


def test_automatic_comparison_resumes_and_records_only_validated_outcomes(workspace):
    f = workspace
    f.app.adopt_harness(proposal(f.app, discussion_turns=0)["adoption"])
    seed_long_discussion(f.app)
    original = f.app.overview()["executions"]
    f.app.configure(CONNECTION, {"experiments": "compare", "daily": 29})

    def send(settings, data):
        f.calls.append(data)
        return planner(settings, data)

    f.app.sender = send
    for n in range(29):
        assert check(f)["remaining"] == 28 - n
        assert len(f.calls) == n + 1
        if n in (3, 16):
            restart(f)
            f.app.refresh()
            assert read(f)["studies"][0]["state"] == "testing"
    view = read(f)
    item = view["studies"][0]
    assert item["state"] == "supported"
    assert item["before"]["memory"] == 0 and item["after"]["memory"] == 0.5
    assert item["before"]["tokens"] == item["after"]["tokens"] == 60
    assert item["before"]["requests"] == item["after"]["requests"] == 4
    assert view["effort"]["capability"]["tokens"] is None  # planner supplied no usage
    assert item["done"] == item["total"] == 29
    assert view["effort"]["capability"]["requests"] == 29
    assert item["validation"]["after"]["correct"] == 10
    assert item["validation"]["after"]["tokens"] == 1070
    assert "Linden" not in json.dumps(view)
    assert harness.effective(f.app.config)["discussion_turns"] == 0
    assert f.app.overview()["executions"] == original
    assert "R17" not in json.dumps(view)
    assert "Install pytest." not in json.dumps(f.calls)
    assert str(f.project) not in json.dumps(f.calls)
    assert not check(f)["remaining"] and len(f.calls) == 29


def batch_sender(settings, data):
    from .test_pilot import labelled

    if "Self-Improvement" in data["messages"][0]["content"]:
        return {"field": "scan_batch", "value": 18, "hypothesis": "Group 18 exchanges in one call."}
    return labelled(settings, data)


def pause_capability(f):
    # Isolate scan spending even when the batch objective retires.
    policy = read(f)["mandate"]
    save(f, policy, [dict(g, enabled=g["id"] != "capability") for g in policy["goals"]])


def test_authorized_batch_trial_uses_exact_winner_then_rolls_back(workspace):
    f = workspace
    pause_capability(f)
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
    seed_long_discussion(f.app)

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
        page.get_by_text("9 of 10 requests", exact=False).wait_for()
        page.get_by_text("0 met · 0 missed · 9 unrated", exact=False).wait_for()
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
    seed_long_discussion(f.app)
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
    seed_long_discussion(f.app)
    app.configure(CONNECTION, {"experiments": "compare", "daily": 35})

    def send(settings, data):
        f.calls.append(data)
        return planner(settings, data)

    app.sender = send
    for _ in range(29):
        check(f)
    for _ in range(2):
        with outcomes.execution(app.db, app.config, now(), "discussion", f.calls[1], 1) as record:
            record["verdict"] = "missed"
    # The objective's advisory review comes first, then the baseline the planner reads.
    assert check(f)["remaining"] == 5
    assert f.calls[-1]["messages"][0]["content"] == problem_review.PROMPT
    for n in range(4):
        assert check(f)["remaining"] == 4 - n
        assert read(f)["studies"][0]["state"] == "ready"
    assert check(f)["remaining"] == 0
    context = json.loads(f.calls[-1]["messages"][1]["content"])
    assert context["prior_results"][0]["after"]["memory"] == 0.5
    assert context["advisory_review"] == {k: REVIEW[k] for k in ("cause", "fix", "check")}
    assert {c["case"] for c in context["reference_results"]["cases"]} == {
        "Citation rule",
        "One-off requests",
    }
    assert list(context["editable_guidance"]) == ["system-prompts/discovery-discussion.md"]
    assert "Earlier evidence" not in str(context)
    assert "Latest examples" not in str(context)
    assert "Linden" not in str(context) and "make check" not in str(context)
    study = read(f)["studies"][0]
    assert study["key"] == "discussion-missed goals" and study["review"] == REVIEW
    assert study["state"] == "skipped" and study["done"] == study["total"] == 5
    assert check(f)["remaining"] == 0 and len(f.calls) == 35


def test_failed_held_out_trial_is_retained_without_deployment(workspace):
    f = workspace
    pause_capability(f)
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
    seed_long_discussion(f.app)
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


def test_default_can_plan_a_longer_discussion_without_suggesting_adoption(workspace):
    f = workspace
    assert not read(f)["studies"]
    seed_long_discussion(f.app)
    f.app.configure(CONNECTION, {"experiments": "compare", "daily": 1})

    def send(settings, data):
        ctx = json.loads(data["messages"][1]["content"])
        assert ctx["current"] == {"discussion_turns": 8}
        assert ctx["measurements"]["candidates"] == [[n, n] for n in range(8, 13)]
        assert "R42" not in str(ctx)
        return {"field": "discussion_turns", "value": 12, "hypothesis": "Recall earlier rules."}

    f.app.sender = send
    assert check(f)["remaining"] == 0
    view = read(f)
    (study,) = view["studies"]
    assert study["state"] == "testing" and study["value"] == 12
    assert "settings" not in view["plan"][0]
    assert harness.effective(f.app.config) == harness.DEFAULTS


def test_reference_win_alone_cannot_support_a_default_change(workspace):
    f = workspace
    seed_long_discussion(f.app)
    f.app.configure(CONNECTION, {"experiments": "compare", "daily": 29})

    def send(settings, data):
        f.calls.append(data)
        if len(f.calls) == 1:
            return {"field": "discussion_turns", "value": 12, "hypothesis": "Restore recall."}
        if len(f.calls) <= 9:
            return synthetic(settings, data)
        return {"reply": "CSV"}

    f.app.sender = send
    for n in range(29):
        assert check(f)["remaining"] == 28 - n
        if n == 8:
            (study,) = read(f)["studies"]
            assert study["state"] == "testing"
            assert study["before"]["memory"] == 0.5 and study["after"]["memory"] == 1
            assert study["total"] == 29
    view = read(f)
    (study,) = view["studies"]
    assert study["state"] == "inconclusive"
    assert study["validation"]["after"]["accuracy"] < 1
    assert study["done"] == view["effort"]["capability"]["requests"] == 29
    assert harness.effective(f.app.config) == harness.DEFAULTS


@pytest.mark.parametrize(
    ("failure", "outcome"),
    [
        ("unmetered", "inconclusive"),
        ("expensive", "rejected"),
        ("inconsistent", "rejected"),
        ("slow", "rejected"),
    ],
)
def test_held_out_safeguards_block_recommendation(workspace, failure, outcome, monkeypatch):
    from types import SimpleNamespace

    from obo import evaluation_watch

    elapsed = 0
    monkeypatch.setattr(evaluation_watch, "time", SimpleNamespace(monotonic=lambda: elapsed))
    f = workspace
    seed_long_discussion(f.app)
    f.app.configure(CONNECTION, {"experiments": "compare", "daily": 29})

    def send(settings, data):
        nonlocal elapsed
        elapsed += 1
        f.calls.append(data)
        result = planner(settings, data)
        if len(f.calls) == 11:
            if failure == "slow":
                elapsed += 6
                return result
            if failure == "unmetered":
                return dict(result)
            if failure == "expensive":
                return MeteredReply(result, 5000, 5)
            return MeteredReply({"reply": "JSON"}, 112, 5)
        return result

    f.app.sender = send
    for _ in range(29):
        assert not check(f)["paused"]
    view = read(f)
    (study,) = view["studies"]
    assert study["state"] == outcome
    assert study["validation"]["before"]["correct"] == 4
    if failure == "slow":
        assert study["validation"]["before"]["seconds"] == 10
        assert study["validation"]["after"]["seconds"] == 16
    if failure == "inconsistent":
        assert study["validation"]["after"]["repeatability"] == 0.8
    event = next(e["data"] for e in view["history"] if e["kind"] == "experiment")
    assert event["validation"] == study["validation"]
    assert event["requests"] == 29
    assert harness.effective(f.app.config) == harness.DEFAULTS


def test_experiments_display_the_independent_check_before_review(workspace):
    from obo.desktop import Bridge

    from .test_configuration import configuration_page

    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    seed_long_discussion(f.app)
    f.app.configure(CONNECTION, {"experiments": "compare", "daily": 29})
    f.app.sender = planner
    for _ in range(29):
        assert not check(f)["paused"]
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, Bridge(f.app, None).invoke)
        page.get_by_role("button", name="Evolution", exact=True).click()
        page.get_by_role("button", name="Experiments", exact=True).click()
        header = page.get_by_role("columnheader", name="Held-out discussions").first
        header.wait_for()
        table = header.locator("xpath=ancestor::table")
        assert table.get_by_role("row", name="Accuracy 0.4 1").count() == 1
        page.get_by_role("button", name="Review proposed settings").first.click()
        assert page.get_by_label("Discussion turns kept").input_value() == "12"
        browser.close()


def test_confirmation_respects_budget_and_retries_only_the_failed_request(workspace):
    f = workspace
    seed_long_discussion(f.app)
    f.app.configure(CONNECTION, {"experiments": "compare", "daily": 10})

    def send(settings, data):
        f.calls.append(data)
        if len(f.calls) == 11:
            return {"invalid": True}
        return planner(settings, data)

    f.app.sender = send
    for _ in range(10):
        assert not check(f)["paused"]
    assert check(f)["remaining"] == 0 and len(f.calls) == 10
    f.app.configure(CONNECTION, {"experiments": "compare", "daily": 30})
    assert "Invalid discussion reply" in check(f)["paused"]
    study = read(f)["studies"][0]
    assert study["done"] == 10 and study["state"] == "testing"
    assert "after" not in study["validation"]
    assert not check(f, resume=True)["paused"]
    assert f.calls[10] == f.calls[11]
    for _ in range(18):
        assert not check(f)["paused"]
    assert len(f.calls) == 30
    assert read(f)["studies"][0]["state"] == "supported"

import json

import pytest

from obo import discovery_harness as harness
from obo.common import MeteredReply, Problem

from .support import CONNECTION, conversation, discussion_thread
from .test_automatic import check
from .test_evolution import read
from .test_self_improvement import planner


def prepare(f):
    app = f.app
    key, refs = discussion_thread(app)
    app.sender = lambda *_: MeteredReply({"reply": "Private reply"}, 100, 10)
    chat = app.discussion(key, refs)
    for n in range(12):
        chat = app.send_discussion(chat["token"], f"Private question {n}")
    app.configure(CONNECTION, {"experiments": "compare", "daily": 29})
    app.sender = planner
    for _ in range(29):
        check(f)
    (study,) = read(f)["studies"]
    assert study["state"] == "supported"
    return key, refs


def decide(f, key, enable=True):
    return f.app.discussion_trial(str(f.project), str(f.source), key, enable)


def test_trial_requires_opt_in_and_matches_the_preview_without_editing_settings(workspace):
    f = workspace
    app = f.app
    key, refs = prepare(f)
    study = read(f)["discussion_offer"]
    chat = app.discussion(key, refs)
    assert len(chat["context"]["previous"]) == 8
    assert not read(f)["followups"]
    view = decide(f, study)
    assert view["discussion_offer"] is None
    assert view["followups"][0]["baseline"]["requests"] == 3
    with pytest.raises(Problem, match="changed"):
        app.send_discussion(chat["token"], "Stale")
    chat = app.discussion(key, refs)
    preview = app.preview_discussion(chat["token"], "Try")
    assert len(preview["previous"]) == 12
    assert chat["trial"] == study
    sent = []

    def send(_, data):
        sent.append(json.loads(data["messages"][1]["content"]))
        return MeteredReply({"reply": "Private answer"}, 120, 10)

    app.sender = send
    chat = app.send_discussion(chat["token"], "Try")
    assert sent == [preview]
    latest = app.overview()["executions"][0]
    assert latest["release"] == study
    assert latest["data"]["settings"]["discussion_turns"] == 12
    assert harness.effective(app.config) == harness.DEFAULTS
    assert "Private" not in json.dumps(read(f))
    assert read(f)["discussion_usage"]["affected"] == 3
    view = decide(f, study, False)
    assert view["followups"][0]["phase"] == "reverted"
    with pytest.raises(Problem, match="changed"):
        app.send_discussion(chat["token"], "Stopped")
    assert len(app.discussion(key, refs)["context"]["previous"]) == 8
    assert sent == [preview]


@pytest.mark.parametrize("event", ["missed", "failed", "expiry", "settings", "correction"])
def test_trial_restores_eight_and_cannot_reactivate(workspace, event, monkeypatch):
    from datetime import datetime, timedelta

    from obo import app as application
    from obo import outcomes

    from .test_automatic import restart

    f = workspace
    key, refs = prepare(f)
    study = read(f)["discussion_offer"]
    view = decide(f, study)
    restart(f)
    app = f.app
    app.refresh()
    chat = app.discussion(key, refs)
    assert chat["trial"] == study
    if event == "expiry":
        later = datetime.fromisoformat(view["checked"]) + timedelta(days=30)
        monkeypatch.setattr(application, "now", lambda: later.isoformat())
        with pytest.raises(Problem, match="changed"):
            app.send_discussion(chat["token"], "Too late")
    elif event == "settings":
        app.configure(CONNECTION)
        app.configure(CONNECTION, {"experiments": "compare", "daily": 29})
    elif event == "failed":
        app.sender = lambda *_: {}
        with pytest.raises(Problem, match="Invalid discussion reply"):
            app.send_discussion(chat["token"], "Try")
    else:
        app.sender = lambda *_: {"reply": "OK"}
        app.send_discussion(chat["token"], "Try")
        if event == "missed":
            app.rate_execution(app.overview()["executions"][0]["id"], "missed")
        else:
            outcomes.action(app, application.now(), "Reopened", key)
    assert len(app.discussion(key, refs)["context"]["previous"]) == 8
    report = read(f)
    assert report["discussion_offer"] is None
    assert report["followups"][0]["phase"] == (
        "expired" if event in ("expiry", "settings") else "reverted"
    )
    with pytest.raises(Problem, match="changed"):
        decide(f, study)


@pytest.mark.parametrize("tokens", [110, None, 200])
def test_only_affected_requests_count_and_adoption_needs_a_measured_gain(workspace, tokens):
    f = workspace
    app = f.app
    key, refs = prepare(f)
    study = read(f)["discussion_offer"]
    for i, row in enumerate(app.overview()["executions"][:3]):
        app.rate_execution(row["id"], "missed" if i == 0 else "met")
    decide(f, study)
    app.sender = lambda *_: MeteredReply({"reply": "OK"}, tokens, 10) if tokens else {"reply": "OK"}
    short = app.discussion(key, refs[:1])
    app.send_discussion(short["token"], "Different evidence")
    assert app.overview()["executions"][0]["release"] is None
    chat = app.discussion(key, refs)
    for _ in range(9):
        chat = app.send_discussion(chat["token"], "Build new history")
    assert len(chat["context"]["previous"]) == 9
    assert read(f)["followups"][0]["live"]["requests"] == 0
    limit = 3 if tokens == 200 else 10
    for _ in range(limit):
        chat = app.send_discussion(chat["token"], "Test")
        latest = app.overview()["executions"][0]
        assert latest["release"] == study
        app.rate_execution(latest["id"], "met")
    assert len(chat["context"]["previous"]) == 8
    result = read(f)["followups"][0]
    assert result["baseline"]["requests"] == 3
    assert result["live"]["requests"] == result["live"]["met"] == limit
    if tokens == 200:
        assert result["phase"] == "reverted" and "tokens" in result["action"]
    else:
        assert result["phase"] == "complete"
        assert result["status"] == ("Consider adoption" if tokens else "Inconclusive")
        app.rate_execution(app.overview()["executions"][0]["id"], "missed")
        assert read(f)["followups"][0]["status"] == "Keep eight turns"
    assert harness.effective(app.config) == harness.DEFAULTS
    app.delete("DELETE")
    assert not read(f)["followups"]


def test_evolution_can_start_rate_and_stop_a_trial(workspace):
    from obo.desktop import Bridge

    from .test_configuration import configuration_page

    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    prepare(f)
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, Bridge(f.app, None).invoke)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        click("Evolution")
        click("Experiments")
        click("Start 12-turn trial")
        page.get_by_text("0 of 10 longer requests", exact=False).wait_for()
        page.get_by_text("Rate affected requests", exact=False).click()
        page.get_by_role("combobox", name="8 turns", exact=False).first.select_option("met")
        page.get_by_text("1 met", exact=False).first.wait_for()
        click("Stop trial")
        page.get_by_text("You stopped the trial.", exact=False).first.wait_for()
        assert not page.get_by_role("button", name="Start 12-turn trial").count()
        browser.close()


def test_latency_stops_a_trial_without_disturbing_a_scan_with_the_same_id(workspace, monkeypatch):
    from types import SimpleNamespace

    from obo import outcomes

    from .test_pilot import labelled

    f = workspace
    app = f.app
    key, refs = prepare(f)
    study = read(f)["discussion_offer"]
    decide(f, study)
    elapsed = 0
    monkeypatch.setattr(outcomes, "time", SimpleNamespace(monotonic=lambda: elapsed))

    def slow(_, data):
        nonlocal elapsed
        elapsed += 2
        return MeteredReply({"reply": "Slow"}, 100, 10)

    app.sender = slow
    chat = app.discussion(key, refs)
    for _ in range(3):
        chat = app.send_discussion(chat["token"], "Slow question")
    assert len(chat["context"]["previous"]) == 8
    result = read(f)["followups"][0]
    assert result["phase"] == "reverted" and "time per request" in result["action"]
    assert result["live"]["seconds"] == 6

    conversation(f, "more", repeat=24)
    app.refresh()
    app.sender = lambda *_: {"patterns": []}
    app.analyse_scan(app.preview_scan(app.scan_batch()["refs"])["token"])
    app.sender = labelled
    plan = app.overview()["pilot"]["proposal"]
    batch = app.evaluate_pilot(plan["signature"])["pilot"]["history"][0]
    assert batch["id"] == study
    assert batch["live"]["requests"] == 0


def test_delegated_batch_permission_cannot_start_a_discussion_trial(workspace, monkeypatch):
    from datetime import datetime, timedelta

    from obo import app as application

    f = workspace
    app = f.app
    key, refs = prepare(f)
    app.configure(CONNECTION, {"mode": "automatic", "experiments": "trial", "daily": 29})
    view = read(f)
    study = view["discussion_offer"]
    assert study
    assert len(app.discussion(key, refs)["context"]["previous"]) == 8
    with pytest.raises(Problem, match="changed"):
        decide(f, study + 1)
    with pytest.raises(Problem, match="changed"):
        decide(f, study, "yes")
    with pytest.raises(Problem, match="Refresh"):
        app.discussion_trial(str(f.project), "another folder", study, True)
    future = datetime.fromisoformat(view["checked"]) + timedelta(days=31)
    monkeypatch.setattr(application, "now", future.isoformat)
    with pytest.raises(Problem, match="changed"):
        decide(f, study)
    assert not read(f)["followups"]
    assert len(app.discussion(key, refs)["context"]["previous"]) == 8

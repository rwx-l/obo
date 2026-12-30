import json

from .support import CONNECTION, discussion_thread
from .test_evolution import read


def test_counts_extra_turns_without_sending_them_or_recording_content(workspace):
    f = workspace
    app = f.app
    app.configure(CONNECTION, {"experiments": "off"})
    key, refs = discussion_thread(app)
    chat = app.discussion(key, refs)
    sent = []

    def respond(_, data):
        sent.append(json.loads(data["messages"][1]["content"]))
        return {"reply": "Private reply"}

    app.sender = respond
    for i in range(13):
        chat = app.send_discussion(chat["token"], f"Private question {i}")
    assert len(sent) == 13
    assert sent[-1]["previous"] == [
        {"question": f"Private question {i}", "reply": "Private reply"} for i in range(4, 12)
    ]
    view = read(f)
    assert view["discussion_usage"] == {
        "current": 8,
        "candidate": 12,
        "measured": 13,
        "affected": 4,
        "extra_turns": 10,
        "met": 0,
        "missed": 0,
        "unknown": 0,
    }
    assert "Private" not in str(view) and "Private" not in str(app.overview()["executions"])
    assert not view["studies"] and len(sent) == 13


def test_exploration_waits_for_a_real_opportunity_and_reuses_the_study(workspace):
    from .test_automatic import check
    from .test_self_improvement import planner

    f = workspace
    app = f.app
    key, refs = discussion_thread(app)
    app.configure(CONNECTION, {"experiments": "compare", "daily": 3})
    assert not read(f)["studies"]
    assert check(f)["remaining"] == 3 and not f.calls
    app.sender = lambda *_: {"reply": "Private reply"}
    chat = app.discussion(key, refs)
    for i in range(9):
        chat = app.send_discussion(chat["token"], f"Private question {i}")
    assert read(f)["discussion_usage"]["affected"] == 0
    assert check(f)["remaining"] == 3 and not read(f)["studies"]
    chat = app.send_discussion(chat["token"], "Another private question")
    (study,) = read(f)["studies"]
    assert study["state"] == "ready" and study["key"] == "discussion_turns"

    def send(settings, data):
        f.calls.append(data)
        return planner(settings, data)

    app.sender = send
    assert check(f)["remaining"] == 2
    assert len(f.calls) == 1 and "Private" not in str(f.calls)
    app.sender = lambda *_: {"reply": "OK"}
    app.send_discussion(chat["token"], "Again")
    view = read(f)
    assert view["discussion_usage"]["affected"] == 2
    (resumed,) = view["studies"]
    assert resumed["id"] == study["id"] and resumed["done"] == 1


def test_ratings_only_describe_requests_that_could_gain_context(workspace):
    from .support import seed_long_discussion

    f = workspace
    app = f.app
    seed_long_discussion(app)
    latest, earlier = app.overview()["executions"][:2]
    app.rate_execution(earlier["id"], "missed")
    usage = read(f)["discussion_usage"]
    assert usage["affected"] == 1
    assert usage["met"] == usage["missed"] == 0
    app.rate_execution(latest["id"], "missed")
    assert read(f)["discussion_usage"]["missed"] == 1
    app.rate_execution(latest["id"], "met")
    assert read(f)["discussion_usage"] == {**usage, "met": 1}


def test_long_threads_do_not_count_when_evidence_changes_or_history_cannot_fit(workspace):
    f = workspace
    app = f.app
    key, refs = discussion_thread(app)
    app.sender = lambda *_: {"reply": "OK"}
    chat = app.discussion(key, refs)
    for _ in range(9):
        chat = app.send_discussion(chat["token"], "Old selection")
    chat = app.discussion(key, refs[:1])
    assert not chat["context"]["previous"]
    for _ in range(11):
        chat = app.send_discussion(chat["token"], "x" * 8000)
    assert 0 < len(chat["context"]["previous"]) < 8
    usage = read(f)["discussion_usage"]
    assert usage["measured"] == 20 and usage["affected"] == usage["extra_turns"] == 0


def test_only_recent_comparable_measurements_can_trigger_new_work(workspace, monkeypatch):
    from datetime import datetime, timedelta

    from obo import app as application

    from .support import CONNECTION, seed_long_discussion
    from .test_discovery_harness import proposal

    f = workspace
    app = f.app
    seed_long_discussion(app)
    app.configure(CONNECTION, {"experiments": "compare"})
    view = read(f)
    assert view["studies"] and view["discussion_usage"]["affected"] == 1
    app.configure({**CONNECTION, "model": "other"}, {"experiments": "compare"})
    assert not read(f)["studies"] and read(f)["discussion_usage"]["measured"] == 0
    app.configure(CONNECTION, {"experiments": "compare"})
    assert read(f)["studies"][0]["id"] == view["studies"][0]["id"]
    future = datetime.fromisoformat(view["checked"]) + timedelta(days=31)
    with monkeypatch.context() as clock:
        clock.setattr(application, "now", future.isoformat)
        assert not read(f)["studies"] and read(f)["discussion_usage"]["measured"] == 0
    app.adopt_harness(proposal(app, discussion_turns=12)["adoption"])
    assert read(f)["discussion_usage"] is None and not read(f)["studies"]


def test_recent_window_keeps_unmeasured_requests_separate(workspace):
    from obo import outcomes
    from obo.app import now

    from .support import seed_long_discussion

    f = workspace
    app = f.app
    seed_long_discussion(app)
    key = app.discoveries()[0]["id"]
    refs = [e["correction"]["ref"] for e in app.discovery(key)["examples"]]
    app.sender = lambda *_: {"reply": "OK"}
    # Twenty later requests displace the single opportunity. The final record
    # simulates an older client that did not record any history measurements.
    for i in range(19):
        chat = app.discussion(key, refs if i % 2 else refs[:1])
        app.send_discussion(chat["token"], "Different evidence")
    payload = {"messages": [{"content": ""}, {"content": "{}"}]}
    with outcomes.execution(app.db, app.config, now(), "discussion", payload, 1):
        pass
    usage = read(f)["discussion_usage"]
    assert usage["measured"] == 19 and usage["unknown"] == 1 and usage["affected"] == 0
    app.delete("DELETE")
    assert read(f)["discussion_usage"]["measured"] == read(f)["discussion_usage"]["unknown"] == 0

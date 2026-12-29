import json
from itertools import count
from types import SimpleNamespace

import pytest

from obo import outcomes
from obo.common import MeteredReply

from .discovery_trial import run
from .support import CONNECTION
from .test_self_improvement import planner


@pytest.fixture(autouse=True)
def measured_clock(monkeypatch):
    # Machine load must not turn a scripted quality gain into a latency warning.
    monkeypatch.setattr(outcomes, "time", SimpleNamespace(monotonic=count().__next__))


def test_supported_study_must_also_transfer_to_fresh_discussions(tmp_path):
    requests = []

    def respond(settings, body):
        ctx = json.loads(body["messages"][1]["content"])
        requests.append(ctx)
        if len(requests) <= 29:
            return planner(settings, body)
        # A model that passes the existing study but ignores every project exception.
        return {"reply": "UV"}

    report = run(tmp_path, CONNECTION, respond)
    assert report["study"]["state"] == "supported"
    assert report["followup"] == "Review"
    assert report["decision"] == "retain baseline"
    assert report["candidate"]["correct"] == report["baseline"]["correct"]
    assert report["candidate"]["correct"] < report["candidate"]["requests"]
    assert report["candidate"]["tokens"] is None
    assert "Linden" not in str(requests[:9])
    assert requests[9:19] == requests[19:29][::-1]
    for before, after in zip(requests[9:19:2], requests[10:19:2], strict=True):
        assert len(after["previous"]) == 12
        assert before == {**after, "previous": after["previous"][-8:]}
    assert "Orchid" not in str(requests[:29])
    assert "Orchid" in str(requests[29:])
    assert "expected" not in str(requests)
    for before, after in zip(requests[29:39], requests[39:], strict=True):
        assert (len(before["previous"]), len(after["previous"])) in ((8, 12), (6, 6))
        assert before == {**after, "previous": after["previous"][-8:]}


def policy_reader(settings, body):
    ctx = json.loads(body["messages"][1]["content"])
    if "Orchid" not in str(ctx) and "Cedar" not in str(ctx):
        return planner(settings, body)
    policy = " ".join(row["question"] for row in ctx["previous"])
    if "Cedar" in ctx["question"] or "Orchid" not in policy:
        choice = "ASK"
    elif (
        "compatibility" in ctx["question"] and "requires pip" in policy and "removed" not in policy
    ):
        choice = "PIP"
    else:
        choice = "UV"
    return MeteredReply({"reply": choice}, 100 + 10 * len(ctx["previous"]), 5)


def test_repeatable_gain_preserves_exceptions_and_respects_a_reversal(tmp_path):
    report = run(tmp_path, CONNECTION, policy_reader)
    assert report["baseline"]["correct"] == 6
    assert report["baseline"]["tokens"] == 1810
    assert report["candidate"]["tokens"] == 2130
    assert report["candidate"]["correct"] == report["candidate"]["requests"] == 10
    for metric in ("accuracy", "precision", "recall", "repeatability"):
        assert report["candidate"][metric] == 1
    assert report["followup"] == "Higher goal rate"
    assert report["decision"] == "consider a limited trial"
    assert report["settings"] == {"baseline": 8, "candidate": 12}


def test_decline_stays_a_decline_even_if_fixed_comparison_would_win(tmp_path):
    def respond(settings, body):
        ctx = json.loads(body["messages"][1]["content"])
        if "objective" in ctx:
            return {"field": None, "value": None, "hypothesis": "No evidence of benefit."}
        return policy_reader(settings, body)

    report = run(tmp_path, CONNECTION, respond)
    assert report["study"]["state"] == "declined"
    assert report["study"]["done"] == 1
    assert report["study"]["hypothesis"] == "No evidence of benefit."
    assert report["comparison"] == "fixed"
    assert report["followup"] == "Higher goal rate"
    assert report["candidate"]["requests"] == report["baseline"]["requests"] == 10
    assert report["decision"] == "retain baseline"


def test_fixed_comparison_uses_no_planning_or_benchmark_requests(tmp_path):
    def respond(settings, body):
        ctx = json.loads(body["messages"][1]["content"])
        assert "Which installer" in ctx["question"]
        return policy_reader(settings, body)

    report = run(tmp_path, CONNECTION, respond, fixed=True)
    assert report["study"] is None
    assert report["comparison"] == "fixed"
    assert report["followup"] == "Higher goal rate"
    assert report["decision"] == "retain baseline"


def test_quality_gain_with_excessive_token_use_needs_review(tmp_path):
    def respond(settings, body):
        result = policy_reader(settings, body)
        ctx = json.loads(body["messages"][1]["content"])
        if "Which installer" in ctx.get("question", "") and len(ctx["previous"]) == 12:
            return MeteredReply(result, 400, 5)
        return result

    report = run(tmp_path, CONNECTION, respond)
    assert report["candidate"]["accuracy"] == 1
    assert report["candidate"]["tokens"] == 3570
    assert report["followup"] == "Review"
    assert report["decision"] == "retain baseline"


def test_smaller_window_loses_the_six_turn_policy(tmp_path):
    report = run(tmp_path, CONNECTION, policy_reader, fixed=True, turns=4)
    assert report["settings"] == {"baseline": 8, "candidate": 4}
    assert report["baseline"]["answers"]["scope"] == ["UV", "UV"]
    assert report["candidate"]["answers"]["scope"] == ["ASK", "ASK"]
    assert report["candidate"]["correct"] == 4
    assert report["decision"] == "retain baseline"

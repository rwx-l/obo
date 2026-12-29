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
        if len(requests) <= 9:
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
    assert "Orchid" not in str(requests[:9])
    assert "Orchid" in str(requests[9:])
    assert "expected" not in str(requests)
    for before, after in zip(requests[9:19], requests[19:], strict=True):
        assert len(before["previous"]) == 1 and len(after["previous"]) == 2
        assert before == {**after, "previous": after["previous"][1:]}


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
    assert report["baseline"]["correct"] == 4
    assert report["baseline"]["tokens"] == 1150
    assert report["candidate"]["tokens"] == 1250
    assert report["candidate"]["correct"] == report["candidate"]["requests"] == 10
    for metric in ("accuracy", "precision", "recall", "repeatability"):
        assert report["candidate"][metric] == 1
    assert report["followup"] == "Higher goal rate"
    assert report["decision"] == "consider a limited trial"
    assert report["settings"] == {"baseline": 1, "candidate": 2}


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
        if "Which installer" in ctx.get("question", "") and len(ctx["previous"]) == 2:
            return MeteredReply(result, 200, 5)
        return result

    report = run(tmp_path, CONNECTION, respond)
    assert report["candidate"]["accuracy"] == 1
    assert report["candidate"]["tokens"] == 2050
    assert report["followup"] == "Review"
    assert report["decision"] == "retain baseline"

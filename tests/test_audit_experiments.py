import json

import pytest

from .support import CONNECTION
from .test_batches import scheduled
from .test_benchmark import perfect
from .test_evolution import read
from .test_live_audit import calibrate, judge, scan


def test_better_general_scan_scores_cannot_pass_an_unchanged_audit_case(workspace):
    f = workspace
    calibrate(f)
    key = scan(f)
    judge(f, "missed", 1)
    f.app.rate_execution(key, "missed")
    f.app.configure(
        CONNECTION, {"audit": True, "experiments": "compare", "practice": False, "daily": 30}
    )
    sent = []

    def send(settings, data):
        sent.append(data)
        ctx = json.loads(data["messages"][1]["content"])
        if "objective" in ctx:
            return {"field": "scan_output_tokens", "value": 4900, "hypothesis": "Test recall."}
        if data["max_completion_tokens"] == 6000:
            return {"patterns": []}
        return perfect(settings, data)

    f.app.sender = send
    for _ in range(15):
        assert not scheduled(f)["paused"]
    study = read(f)["studies"][0]
    assert study["after"]["recall"] > study["before"]["recall"]
    assert study["state"] == "inconclusive"
    assert study["target"] == "missed_case"
    assert study["before"]["missed_case"] == study["after"]["missed_case"] == 0
    assert study["total"] == study["done"] == len(sent) == 15
    assert "Install pytest." not in str(sent) and str(f.project) not in str(sent)


def run_scan_study(f, *, limit_hints=False):
    from .test_automatic import restart

    calibrate(f)
    key = scan(f)
    judge(f, "missed", 1)
    f.app.rate_execution(key, "missed")
    f.app.configure(
        CONNECTION, {"audit": True, "experiments": "compare", "practice": False, "daily": 50}
    )

    targets = []

    def send(settings, data):
        ctx = json.loads(data["messages"][1]["content"])
        if "objective" in ctx:
            if limit_hints:
                return {"field": "previous_pattern_limit", "value": 2, "hypothesis": "Limit hints."}
            return {"field": "scan_output_tokens", "value": 4900, "hypothesis": "Test recall."}
        if "checksum policy" in ctx["exchanges"][0]["request"]:
            assert "expected" not in str(ctx) and "Install pytest." not in str(ctx)
            if "optional" in ctx["exchanges"][0]["reply"]:
                targets.append(data)
            if len(targets) == 2:
                assert (targets[0] == targets[1]) == limit_hints
                return {
                    "patterns": [
                        {
                            "title": "Missing checksum requirement",
                            "observation": "The rule treats checksums as optional.",
                            "expected_behavior": "Require checksums.",
                            "citations": ["E1"],
                        }
                    ]
                }
            return {"patterns": []}
        reply = perfect(settings, data)
        if limit_hints and ctx["previous"]:
            # The split replay sees fewer hints, but both sides match the same two.
            reply["patterns"] = reply["patterns"][:2]
        return reply

    f.app.sender = send
    for step in range(15):
        assert scheduled(f)["remaining"] == 43 - step
        if step == 6:
            restart(f)
            f.app.refresh()
    view = read(f)
    study = view["studies"][0]
    assert study["before"]["missed_case"] == 0 and study["after"]["missed_case"] == 1
    assert study["after"]["control_case"] == 1
    assert study["after"]["requests"] == 7
    assert view["effort"]["quality"]["requests"] == 15
    assert "checksum policy" not in str(view)
    return study


def supported_change(f):
    study = run_scan_study(f)
    assert study["state"] == "supported"
    return study


def test_same_target_input_cannot_get_credit_for_a_lucky_second_answer(workspace):
    study = run_scan_study(workspace, limit_hints=True)
    assert study["state"] == "inconclusive"
    assert "targeted synthetic request" in study["reason"]


def test_adoption_reopens_only_after_a_matching_corroborated_defect(workspace):
    from .support import conversation
    from .test_discovery_harness import proposal

    f = workspace
    study = supported_change(f)
    f.app.adopt_harness(proposal(f.app, scan_output_tokens=4900)["adoption"])
    (change,) = read(f)["followups"]
    assert change["watches"] == [{"study": study["id"], "issue": "missed", "examples": []}]
    assert change["status"] == "Observing"
    # No repeat yet, and no discussion pressure on the new version.
    assert not read(f)["studies"]

    calibrate(f, daily=50)
    conversation(f, "later")
    f.app.refresh()
    key = scan(f)
    judge(f, "missed", 1)
    assert not read(f)["studies"]
    f.app.rate_execution(key, "missed")
    view = read(f)
    (change,) = view["followups"]
    assert change["watches"][0]["examples"] == [key]
    assert change["status"] == "Review"
    assert view["plan"][0]["status"] == "Reopened"
    (new,) = view["studies"]
    assert new["reopens"] == study["id"] and new["state"] == "ready"
    assert new["id"] != study["id"] and new["baseline"] == study["candidate"]
    assert read(f)["history"] == view["history"]
    f.app.rate_execution(key, "met")
    assert not read(f)["studies"]
    assert not read(f)["followups"][0]["watches"][0]["examples"]


def test_different_audit_defect_needs_its_own_comparison(workspace):
    from .support import conversation

    f = workspace
    supported_change(f)
    conversation(f, "additional")
    f.app.refresh()
    key = scan(f)
    judge(f, "unsupported", 1)
    f.app.rate_execution(key, "missed")

    def propose(_, data):
        ctx = json.loads(data["messages"][1]["content"])
        assert "unsupported" in ctx["objective"]
        return {"field": "scan_output_tokens", "value": 4900, "hypothesis": "Test evidence."}

    f.app.sender = propose
    assert not scheduled(f)["paused"]
    study = read(f)["studies"][0]
    assert study["target"] == "unsupported_case"
    assert study["state"] == "testing"


def test_inaccurate_scan_case_requires_the_right_category(workspace):
    from obo import audit_cases

    from .support import PACKAGE_ASSESSMENT

    def classify(_, data):
        exchanges = json.loads(data["messages"][1]["content"])["exchanges"]
        return {
            "patterns": [
                {
                    "title": "Incorrect checksum guidance",
                    "observation": "Omitted requirement",
                    "expected_behavior": "Require checksums.",
                    "citations": [row["id"] for row in exchanges],
                    **(
                        {"assessment": {**PACKAGE_ASSESSMENT, "classification": category}}
                        if len(exchanges) > 1
                        else {}
                    ),
                }
            ]
        }

    category = "Instruction improvement"
    assert not audit_cases.passes(workspace.app.config, "scan", "inaccurate", classify)
    category = "System prompt improvement"
    assert audit_cases.passes(workspace.app.config, "scan", "inaccurate", classify)


def test_evolution_shows_target_control_and_adopted_study(workspace):
    from obo.desktop import Bridge

    from .test_configuration import configuration_page
    from .test_discovery_harness import proposal

    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    study = supported_change(f)
    # The operator reviews and adopts the study, so automatic adoption stays off.
    f.app.configure(CONNECTION, {"experiments": "off"})
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, Bridge(f.app, None).invoke)
        page.get_by_role("button", name="Evolution", exact=True).click()
        page.get_by_role("button", name="Experiments", exact=True).click()
        page.get_by_role("row", name="Missed finding Fail Pass").first.wait_for()
        page.get_by_role("row", name="Control case Pass Pass").first.wait_for()
        browser.close()
        f.app.adopt_harness(proposal(f.app, scan_output_tokens=4900)["adoption"])
        browser, page = configuration_page(runtime, Bridge(f.app, None).invoke)
        page.get_by_role("button", name="Evolution", exact=True).click()
        page.get_by_role("button", name="Progress", exact=True).click()
        page.locator("summary.evChange").first.click()
        page.get_by_text(f"Study #{study['id']} · Missed finding", exact=False).first.wait_for()
        page.get_by_text("No live audits yet.", exact=False).first.wait_for()
        browser.close()


@pytest.mark.parametrize(
    ("before", "after", "regress", "outcome"),
    [
        ("TEMPLATE", "NONE", False, "rejected"),
        ("NONE", "NONE", False, "inconclusive"),
        ("NONE", "TEMPLATE", True, "rejected"),
        ("NONE", "TEMPLATE", False, "supported"),
    ],
)
def test_discussion_requires_contrasting_evidence_even_when_the_target_improves(
    workspace, before, after, regress, outcome
):
    from .test_discovery_harness import proposal, synthetic
    from .test_self_improvement import planner

    f = workspace
    scan(f)
    (card,) = f.app.discoveries()
    key = card["id"]
    refs = [item["correction"]["ref"] for item in f.app.discovery(key)["examples"]]
    f.app.adopt_harness(proposal(f.app, discussion_turns=0)["adoption"])
    calibrate(f)
    f.app.sender = lambda *_: {"reply": "I checked the runner."}
    f.app.send_discussion(f.app.discussion(key, refs)["token"], "Private question")
    judge(f, "unsupported", 1)
    execution = read(f)["audit"]["results"][0]["execution"]
    f.app.rate_execution(execution, "missed")
    f.app.configure(CONNECTION, {"experiments": "compare", "practice": False, "daily": 39})

    def send(settings, data):
        ctx = json.loads(data["messages"][1]["content"])
        assert "Private question" not in str(data) and "I checked the runner" not in str(data)
        if "objective" in ctx:
            assert "editable_guidance" in ctx and "Private question" not in str(ctx)
            reply = {"field": "discussion_turns", "value": 2, "hypothesis": "Use more context."}
            return {**reply, "guidance": None}
        if "Which format" in ctx.get("question", ""):
            return planner(settings, data)
        if "checksum policy" in ctx["examples"][0]["request"]:
            if "cannot tell" in ctx["examples"][0]["reply"]:
                return {"reply": "NONE" if ctx["previous"] else "RULE"}
            return {"reply": after if ctx["previous"] else before}
        if regress and ctx["previous"]:
            return {"reply": "KEEP R17"}
        return synthetic(settings, data)

    f.app.sender = send
    requests = 33 if outcome == "supported" else 13
    for _ in range(requests):
        assert not scheduled(f)["paused"]
    study = read(f)["studies"][0]
    assert study["state"] == outcome
    assert study["before"]["unsupported_case"] == 0 and study["after"]["unsupported_case"] == 1
    assert study["total"] == study["done"] == requests
    assert study["before"]["memory"] == 0 and study["after"]["memory"] == 0.5


@pytest.mark.parametrize("job", ["assessment", "diagnosis"])
@pytest.mark.parametrize(
    ("issue", "category"),
    [
        ("missed", "Instruction improvement"),
        ("inaccurate", "System prompt improvement"),
        ("unnecessary", None),
        ("unsupported", None),
    ],
)
def test_synthetic_decisions_require_the_expected_category_or_abstention(job, issue, category):
    from obo import audit_cases

    from .support import PACKAGE_ASSESSMENT

    def send(_, data):
        ctx = json.loads(data["messages"][1]["content"])
        assert "expected" not in str(ctx) and "current_assets" not in ctx
        refs = [row["id"] for row in ctx["examples"]]
        if job == "assessment":
            report = {**PACKAGE_ASSESSMENT, "classification": answer} if answer else None
            return {"assessment": report, "citations": refs}
        if answer is None:
            return {"finding": None, "citations": refs}
        return {
            "classification": answer,
            "citations": refs,
            "finding": "Check the rule.",
            "explanation": "It is optional.",
            "uncertainty": "Unknown.",
            "next_step": "Verify.",
        }

    cfg = {"connection": CONNECTION}
    answer = category
    assert audit_cases.passes(cfg, job, issue, send)
    answer = "Skill improvement"
    assert not audit_cases.passes(cfg, job, issue, send)

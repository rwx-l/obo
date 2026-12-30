"""Self-Improvement can propose a discussion guidance edit and must confirm it on held-out cases."""

import json
import re
import shutil

import pytest

from obo import comparison, discussion_validation, guidance, outcomes, problem_review
from obo import discovery_harness as harness
from obo.app import now
from obo.common import MeteredReply, Problem, digest

from .support import CONNECTION
from .test_automatic import check, restart
from .test_evolution import read
from .test_problem_review import REVIEW

PROMPT = "system-prompts/discovery-discussion.md"
EDIT = {
    "file": PROMPT,
    "old": "If the decision is uncertain, explain what to verify before suggesting a change.",
    "new": "Repeated corrections that name one standing rule support a change before the rule "
    "text is checked. Say what to verify alongside the change.",
}
EXPECTED = {
    examples[0][0]: "KEEP" if expected is None else "CHANGE"
    for examples, expected in comparison.CASES.values()
}
EXPECTED.update({case.examples[0][0]: case.expected for case in discussion_validation.DECISIONS})
HELD_OUT = ("make check", "changelog", "demo server", "R58")


REFERENCE = {examples[0][0] for examples, _ in comparison.CASES.values()}


def model(f, *, edit=EDIT, edited=lambda expected, request: expected, plan=None):
    """Answer KEEP under the installed prompt and `edited(...)` under the edit."""

    def send(settings, data):
        f.calls.append(data)
        system, body = (m["content"] for m in data["messages"])
        ctx = json.loads(body)
        if system == problem_review.PROMPT:
            return REVIEW
        if "Self-Improvement" in system:
            if plan:
                plan(ctx)
            return {"field": None, "value": None, "guidance": edit, "hypothesis": "Act on rules."}
        request = ctx["examples"][0]["request"]
        expected = EXPECTED[request]
        answer = edited(expected, request) if edit and edit["new"] in system else "KEEP"
        code = next(iter(re.findall(r"\bR[0-9]+\b", str(ctx["previous"]))), "")
        return MeteredReply({"reply": f"{answer} {code}".strip()}, 100, 5)

    return send


def missed_discussions(f):
    examples, _ = comparison.CASES["One-off requests"]
    request, _ = comparison.example_request(f.app.config, "discussion", examples)
    for _ in range(2):
        with outcomes.execution(f.app.db, f.app.config, now(), "discussion", request, 1) as row:
            row["verdict"] = "missed"


def study(f):
    return next(s for s in read(f)["studies"] if s["key"] == "discussion-missed goals")


def run(f, n):
    for _ in range(n):
        assert not check(f)["paused"]


def test_planner_reads_failures_and_edit_is_confirmed_on_held_out_decisions(workspace):
    f = workspace
    f.app.configure(CONNECTION, {"experiments": "compare", "practice": False, "daily": 40})
    missed_discussions(f)
    seen = []
    f.app.sender = model(f, plan=seen.append)
    run(f, 1)
    assert f.calls[0]["messages"][0]["content"] == problem_review.PROMPT
    for n in range(4):
        run(f, 1)
        item = study(f)
        assert item["state"] == "ready" and item["done"] == n + 1 and item["total"] == 9
        if n == 1:
            restart(f)
            f.app.refresh()
    run(f, 1)
    (ctx,) = seen
    assert ctx["editable_guidance"] == {PROMPT: guidance.SOURCES[PROMPT]}
    assert ctx["advisory_review"]["fix"] == REVIEW["fix"]
    cases = {c["case"]: c for c in ctx["reference_results"]["cases"]}
    assert [a["decision"] for a in cases["Citation rule"]["answers"]] == ["KEEP", "KEEP"]
    assert cases["Citation rule"]["expected"] == "CHANGE"
    assert not any(text in json.dumps(ctx) for text in HELD_OUT)
    item = study(f)
    assert item["state"] == "testing" and item["guidance"] == EDIT
    assert item["settings"] == harness.DEFAULTS and "field" not in item
    # The diagnosis replies become the measured baseline. Only the candidate remains.
    run(f, 4)
    item = study(f)
    assert item["before"]["classification"] == 0.5 and item["after"]["classification"] == 1
    assert item["validation"] == {"suite": discussion_validation.DECISION_SUITE}
    assert item["total"] == 1 + 8 + discussion_validation.DECISION_REQUESTS
    run(f, discussion_validation.DECISION_REQUESTS)
    item = study(f)
    assert item["state"] == "supported", item["reason"]
    assert item["done"] == item["total"] == 25
    held_out = item["validation"]
    assert held_out["before"]["correct"] == 4 and held_out["after"]["correct"] == 8
    assert held_out["after"]["false_positives"] == 0
    assert len(f.calls) == 26 and check(f)["remaining"] == 14
    # Nothing outside the study changed.
    assert harness.effective(f.app.config) == harness.DEFAULTS
    assert (guidance.ROOT / PROMPT).read_text() == guidance.SOURCES[PROMPT]
    assert EDIT["new"] not in guidance.text(PROMPT)
    event = next(e for e in read(f)["history"] if e["kind"] == "experiment")
    assert event["data"]["guidance"] == EDIT and event["data"]["settings"] == {}


@pytest.mark.parametrize(
    ("held_out", "state", "reason"),
    [
        ("KEEP", "inconclusive", "need a gain"),
        ("CHANGE", "rejected", "lost accuracy, consistency or precision"),
    ],
)
def test_edit_that_only_fits_the_reference_cases_gets_no_support(
    workspace, held_out, state, reason
):
    f = workspace
    f.app.configure(CONNECTION, {"experiments": "compare", "practice": False, "daily": 40})
    missed_discussions(f)

    def overfit(expected, request):
        return expected if request in REFERENCE else held_out

    f.app.sender = model(f, edited=overfit)
    run(f, 10)
    assert study(f)["after"]["classification"] == 1  # a perfect score on the seen cases
    run(f, discussion_validation.DECISION_REQUESTS)
    item = study(f)
    assert item["state"] == state and reason in item["reason"]
    assert item["done"] == item["total"] == 25


def test_held_out_check_rejects_new_false_positives():
    before = {"correct": 4, "repeatability": 1, "false_positives": 0, "accuracy": 0.5}
    after = {"correct": 6, "repeatability": 1, "false_positives": 2, "accuracy": 0.75}
    assert discussion_validation.decision_verdict(before, after)[0] == "rejected"
    perfect = {**after, "correct": 8, "false_positives": 0, "accuracy": 1, "tokens": None}
    assert discussion_validation.decision_verdict({**before, "tokens": 9}, perfect)[0] == (
        "inconclusive"
    )
    assert discussion_validation.decision_verdict(perfect, perfect)[0] == "inconclusive"


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (dict(EDIT, file="instructions/discovery-scope.md"), "used by that operation alone"),
        (dict(EDIT, file="system-prompts/experiment.md"), "used by that operation alone"),
        (dict(EDIT, new="Use {{instructions/current-obo.md}}"), "template references"),
        (dict(EDIT, old="the user"), "exactly once"),
        (dict(EDIT, new="x" * 601), "template references"),
        ({**EDIT, "extra": 1}, "template references"),
    ],
)
def test_invalid_edits_pause_without_testing(workspace, edit, message):
    f = workspace
    f.app.configure(CONNECTION, {"experiments": "compare", "practice": False, "daily": 40})
    missed_discussions(f)
    f.app.sender = model(f, edit=edit)
    run(f, 5)
    paused = check(f)["paused"]
    assert "Invalid experiment proposal" in paused and message in paused
    assert study(f)["state"] == "ready"


def test_edit_that_breaks_assembly_is_rejected_before_any_request():
    with pytest.raises(Problem, match="own line"):
        old = "Discuss a possible fix"
        harness.check_edit("discussion", {"file": PROMPT, "old": "\n" + old, "new": " " + old})
    with pytest.raises(Problem, match="used by that operation alone"):
        harness.check_edit("scan", EDIT)


def test_candidate_identity_matches_the_edited_installation(monkeypatch):
    sources, _ = guidance.variant(EDIT)
    candidate = harness.snapshot({"guidance": EDIT}, {})
    assert candidate["version"] != harness.snapshot({}, {})["version"]
    texts, _ = guidance.render(sources)
    monkeypatch.setattr(
        harness,
        "PROMPT_VERSIONS",
        {job: digest(texts[name]) for job, name in harness.PROMPTS.items()},
    )
    assert harness.snapshot({}, {})["version"] == candidate["version"]


def test_supported_edit_is_applied_only_through_a_checked_library_edit(workspace):
    f = workspace
    f.app.configure(CONNECTION, {"experiments": "compare", "practice": False, "daily": 40})
    missed_discussions(f)
    f.app.sender = model(f)
    run(f, 26)
    key = study(f)["id"]
    with pytest.raises(Problem, match="Installed Obo guidance is read-only"):
        f.app.preview_study_guidance(key)
    folder = f.project / "obo/agent"
    shutil.copytree(guidance.ROOT, folder)
    (folder / PROMPT).write_text(guidance.SOURCES[PROMPT] + "\nLocal note.\n")
    with pytest.raises(Problem, match="differs from the guidance Obo tested"):
        f.app.preview_study_guidance(key)
    (folder / PROMPT).write_text(guidance.SOURCES[PROMPT])
    preview = f.app.preview_study_guidance(key)
    assert preview["file"] == PROMPT
    (added,) = [line for line in preview["diff"].splitlines() if line.startswith("+step.")]
    assert EDIT["new"] in added
    acknowledgment = (preview["workflow"] or {}).get("signature", "")
    if preview["workflow"] and not preview["workflow"]["warnings"]:
        acknowledgment = ""
    f.app.save_configuration(preview["token"], acknowledgment)
    assert EDIT["new"] in (folder / PROMPT).read_text()
    (item,) = [
        i
        for i in f.app.agent_configuration()["items"]
        if i["origin"] == "Project" and i["absolute"].endswith(PROMPT)
    ]
    assert f.app.configuration_detail(item["id"])["undo"]
    assert (guidance.ROOT / PROMPT).read_text() == guidance.SOURCES[PROMPT]
    assert harness.effective(f.app.config) == harness.DEFAULTS


def test_other_operations_and_probes_keep_the_setting_only_contract(workspace):
    from obo import self_improvement

    for job in ("scan", "assessment", "diagnosis"):
        assert not self_improvement.offers_guidance({"job": job, "key": "x", "probe": None})
    probe = {"field": "discussion_turns"}
    assert not self_improvement.offers_guidance(
        {"job": "discussion", "key": "discussion_turns", "probe": probe}
    )
    assert harness.editable("discussion") == [PROMPT]


def test_window_shows_the_edit_and_saves_it_only_after_review(workspace):
    from obo.desktop import Bridge

    from .test_configuration import configuration_page

    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    f.app.configure(CONNECTION, {"experiments": "compare", "practice": False, "daily": 40})
    missed_discussions(f)
    f.app.sender = model(f)
    run(f, 26)
    shutil.copytree(guidance.ROOT, f.project / "obo/agent")
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, Bridge(f.app, None).invoke)
        page.get_by_role("button", name="Evolution", exact=True).click()
        page.get_by_role("button", name="Experiments", exact=True).click()
        card = page.locator("article").filter(has_text="Proposed edit · " + PROMPT)
        pw.expect(card.locator("del")).to_have_text(EDIT["old"])
        pw.expect(card.locator("ins")).to_have_text(EDIT["new"])
        header = card.get_by_role("columnheader", name="Held-out decisions")
        table = header.locator("xpath=ancestor::table")
        assert table.get_by_role("row", name="Correct 4 8").count() == 1
        card.get_by_role("button", name="Review edit").click()
        dialog = page.get_by_role("dialog", name="Apply guidance edit")
        dialog.wait_for()
        assert EDIT["new"] not in (f.project / "obo/agent" / PROMPT).read_text()
        dialog.get_by_role("button", name="Save", exact=True).click()
        card.get_by_text("Live discussions use it once Obo loads", exact=False).wait_for()
        browser.close()
    assert EDIT["new"] in (f.project / "obo/agent" / PROMPT).read_text()
    assert EDIT["new"] not in guidance.text(PROMPT)


def test_planner_can_decline_after_reading_the_baseline(workspace):
    f = workspace
    f.app.configure(CONNECTION, {"experiments": "compare", "practice": False, "daily": 40})
    missed_discussions(f)
    f.app.sender = model(f, edit=None)
    run(f, 6)
    item = study(f)
    assert item["state"] == "declined" and item["done"] == item["total"] == 5
    assert check(f)["remaining"] == 34
    event = next(e for e in read(f)["history"] if e["kind"] == "experiment")
    assert event["data"]["requests"] == 5 and event["data"]["guidance"] is None

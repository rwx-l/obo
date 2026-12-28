import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from obo import discovery, drafts
from obo.app import App
from obo.common import Problem
from obo.desktop import Bridge

from .support import (
    CONNECTION,
    PACKAGE_ASSESSMENT,
    SKILL_ASSESSMENT,
    Fixture,
    conversation,
    diagnosis,
    git,
    package_pattern,
)


@pytest.fixture
def local(tmp_path):
    f = Fixture(tmp_path)
    f.file.unlink()
    try:
        yield f
    finally:
        f.app.close()


def scan(f, report=PACKAGE_ASSESSMENT):
    batch = f.app.scan_batch()
    preview = f.app.preview_scan([e["ref"] for e in batch["items"]])
    original = f.app.sender
    try:
        f.app.sender = lambda _, data: package_pattern(data, report)
        f.app.analyse_scan(preview["token"])
    finally:
        f.app.sender = original


@pytest.mark.parametrize("target", ["Spec", "Instruction", "Skill", "Harness", "System prompt"])
def test_only_improvement_targets_survive_a_mixed_scan(local, target):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    classification = target + " improvement"
    preview = f.app.preview_scan(f.app.scan_batch()["refs"])
    assert classification in preview["data"]["messages"][0]["content"]

    def send(_, data):
        (pattern,) = package_pattern(data)["patterns"]
        return {
            "patterns": [
                {
                    **pattern,
                    "title": label,
                    "assessment": {**PACKAGE_ASSESSMENT, "classification": label},
                }
                for label in [*discovery.LEGACY_CLASSES, classification]
            ]
        }

    f.app.sender = send
    f.app.analyse_scan(preview["token"])
    (card,) = f.app.discoveries()
    assert card["classification"] == classification
    batch = f.app.scan_batch()
    assert batch["pending"] == 0 and batch["runs"][0]["patterns"] == 1
    for assess in (True, False):
        refs = f.app.discovery(card["id"])["assessment"]["citations"]
        preview = f.app.preview_discovery(card["id"], refs, assess)
        assert classification in preview["data"]["messages"][0]["content"]


@pytest.mark.parametrize("assess", [True, False])
def test_no_improvement_requires_all_citations_and_preserves_saved_results(local, assess):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    key = card["id"]
    refs = f.app.discovery(key)["assessment"]["citations"]
    f.app.sender = diagnosis
    f.app.analyse_discovery(f.app.preview_discovery(key, refs)["token"])
    original = f.app.discovery(key)
    field = "assessment" if assess else "finding"
    f.app.sender = lambda *_: {field: None, "citations": refs[:1]}
    with pytest.raises(Problem, match="citations"):
        f.app.analyse_discovery(f.app.preview_discovery(key, refs, assess)["token"])
    f.app.sender = lambda *_: {field: None, "citations": refs[::-1]}
    assert f.app.analyse_discovery(f.app.preview_discovery(key, refs, assess)["token"]) is None
    assert f.app.discovery(key) == original


@pytest.mark.parametrize(
    ("field", "value"), [("classification", "User preference"), ("rating", "Unsupported")]
)
def test_broad_or_rejected_saved_feedback_is_archived_until_reassessed(local, field, value):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    key = card["id"]
    with f.app.db:
        f.app.db.execute(
            "UPDATE discovery_assessments SET data=json_set(data,?,?)", ("$." + field, value)
        )
    assert f.app.discoveries()[0]["bucket"] == "earlier"
    old = f.app.discovery(key)["assessment"]
    assert old[field] == value
    conversation(f, "three")
    f.app.refresh()
    preview = f.app.preview_scan(f.app.scan_batch()["refs"])
    assert not json.loads(preview["data"]["messages"][1]["content"])["previous"]
    refs = old["citations"]
    f.app.sender = lambda *_: {"assessment": PACKAGE_ASSESSMENT, "citations": refs}
    f.app.analyse_discovery(f.app.preview_discovery(key, refs, True)["token"])
    assert f.app.discoveries() == [card]


def test_scan_includes_paraphrases_without_cues_and_only_groups_model_citations(local):
    f = local
    conversation(f, "one", "This repo manages packages with uv.\nCan you redo that?")
    other = conversation(f, "two", "The team moved away from pip ages ago.")
    conversation(f, "question", "What does that mean?")
    conversation(f, "reverse", "Use pip instead of uv.")
    f.setup()
    assert f.app.discoveries() == []
    batch = f.app.scan_batch()
    assert batch["pending"] == 4
    preview = f.app.preview_scan([e["ref"] for e in batch["items"]])
    exchanges = json.loads(preview["data"]["messages"][1]["content"])["exchanges"]
    assert {e["follow_up"] for e in exchanges} == {
        "This repo manages packages with uv.\nCan you redo that?",
        "The team moved away from pip ages ago.",
        "What does that mean?",
        "Use pip instead of uv.",
    }
    assert not f.calls
    ids = [e["id"] for e in exchanges if e["follow_up"].startswith(("This", "The team"))]
    f.app.sender = lambda *_: {
        "patterns": [
            {
                "title": "Install packages with uv",
                "citations": ids,
                "assessment": PACKAGE_ASSESSMENT,
            }
        ]
    }
    f.app.analyse_scan(preview["token"])
    (card,) = f.app.discoveries()
    assert card["count"] == 2 and card["status"] == "new"
    assert card["title"] == "Install packages with uv"
    assert f.app.scan_batch()["pending"] == 0
    assert b"The team moved away" not in (f.home / "private.sqlite").read_bytes()
    other.unlink()
    f.app.refresh()
    assert f.app.discoveries() == []


def test_examples_pair_requests_and_replies_with_task_local_skill_evidence(local):
    f = local
    conversation(f, "first", skill=f.path)
    conversation(f, "second", skill=f.path, repeat=2)
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    detail = f.app.discovery(card["id"])
    by_session = {e["correction"]["session"]: e for e in detail["examples"]}
    assert by_session["first"]["request"]["text"] == "Install pytest."
    assert by_session["first"]["reply"]["text"] == "pip install pytest"
    assert by_session["first"]["skills"] == [
        {"name": "release", "id": f.key, "event": "File read", "line": 3, "registered": True}
    ]
    assert by_session["second"]["skills"] == []
    assert not f.calls


def test_dismiss_and_restore_are_local_survive_rebuild_and_clear_with_project_data(local):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    f.app.dismiss_discovery(card["id"], True)
    f.app.refresh(True)
    assert f.app.discoveries()[0]["status"] == "dismissed"
    f.app.dismiss_discovery(card["id"], False)
    assert f.app.discoveries() == [card]
    f.app.dismiss_discovery(card["id"], True)
    f.app.delete("DELETE")
    assert f.app.discoveries() == []
    assert f.app.scan_batch()["pending"] == 2
    assert not f.calls


def test_investigation_is_opt_in_scoped_and_single_use_without_a_skill(local):
    f = local
    conversation(f, "one")
    private = conversation(f, "two")
    private.write_text(private.read_text().replace("Install pytest.", "Sensitive example."))
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    key = card["id"]
    refs = [
        e["correction"]["ref"]
        for e in f.app.discovery(key)["examples"]
        if e["correction"]["session"] == "one"
    ]

    def send(settings, data):
        f.calls.append(data)
        return diagnosis(settings, data)

    f.app.sender = send
    preview = f.app.preview_discovery(key, refs)
    assert "Sensitive example" not in json.dumps(preview)
    assert str(f.project) not in json.dumps(preview)
    assert not f.calls
    f.app.discard()
    with pytest.raises(Problem):
        f.app.analyse_discovery(preview["token"])
    assert not f.calls
    preview = f.app.preview_discovery(key, refs)
    f.app.analyse_discovery(preview["token"])
    assert f.app.discovery(key)["diagnosis"]["citations"] == refs
    assert f.app.discoveries()[0]["status"] == "analysed"
    with pytest.raises(Problem):
        f.app.analyse_discovery(preview["token"])
    assert f.calls == [preview["data"]]
    assert not f.app.reviews()
    conversation(f, "three")
    f.app.refresh()
    assert f.app.discoveries()[0]["status"] == "analysed"
    scan(f)
    assert f.app.discoveries()[0]["status"] == "changed"


def test_stale_discovery_cannot_be_sent_and_invalid_citations_are_rejected(local):
    f = local
    conversation(f, "one")
    other = conversation(f, "two")
    f.setup()
    scan(f)
    key = f.app.discoveries()[0]["id"]
    refs = [e["correction"]["ref"] for e in f.app.discovery(key)["examples"]]
    preview = f.app.preview_discovery(key, refs)
    other.unlink()
    with pytest.raises(Problem):
        f.app.analyse_discovery(preview["token"])
    assert not f.calls
    conversation(f, "two")
    f.app.sender = lambda settings, data: {**diagnosis(settings, data), "citations": ["wrong"]}
    preview = f.app.preview_discovery(key, refs)
    with pytest.raises(Problem, match="citations"):
        f.app.analyse_discovery(preview["token"])
    assert f.app.discovery(key)["diagnosis"] is None


METRICS_DRAFT = (
    Path(__file__).parents[1] / "obo/agent/skills/evaluate-discovery/SKILL.md"
).read_text()
METRICS_ASSESSMENT = {
    "classification": "Skill improvement",
    "target": None,
    "status": "Unclear",
    "observation": "The user requested decision thresholds, accuracy and repeatability.",
    "recommendation": "Draft a discovery evaluation skill.",
    "reasoning": "The same measures can guide future model comparisons.",
    "exceptions": "A dashboard alone does not establish a reusable workflow.",
    "next_step": "Check whether an existing skill covers model evaluation.",
    "new_asset": True,
}


def metrics_conversation(f):
    turns = [
        ("user_message", "Evaluate discovery performance."),
        ("agent_message", "I measured latency and cost."),
        ("user_message", "Which thresholds justify a model change?"),
        ("agent_message", "I added performance thresholds."),
        ("user_message", "What about accuracy and repeatability?"),
    ]
    records = [
        ("session_meta", {"id": "metrics", "cwd": str(f.project)}),
        *(("event_msg", {"type": role, "message": text}) for role, text in turns),
    ]
    (f.source / "metrics.jsonl").write_text(
        "".join(
            json.dumps(
                {"type": kind, "payload": payload, "timestamp": f"2026-12-02T00:00:{i:02d}Z"}
            )
            + "\n"
            for i, (kind, payload) in enumerate(records)
        )
    )


def metrics_pattern(_, data):
    context = json.loads(data["messages"][1]["content"])
    return {
        "patterns": [
            {
                "title": "Draft a skill to evaluate discovery models",
                "citations": [e["id"] for e in context["exchanges"]],
                "assessment": METRICS_ASSESSMENT.copy(),
            }
        ]
    }


def draft_reply(_, data):
    context = json.loads(data["messages"][1]["content"])
    return {
        "skill_draft": METRICS_DRAFT,
        "skill_destination": "project",
        "destination_reason": "The workflow uses project tools.",
        "citations": [e["id"] for e in context["examples"]],
    }


def generate(f, destination="project", reason="The workflow uses project tools."):
    (card,) = f.app.discoveries()
    refs = f.app.discovery(card["id"])["assessment"]["citations"]
    preview = f.app.preview_skill_draft(card["id"], refs)
    previous = f.app.sender
    f.app.sender = lambda *args: {
        **draft_reply(*args),
        "skill_destination": destination,
        "destination_reason": reason,
    }
    try:
        f.app.generate_skill_draft(preview["token"])
    finally:
        f.app.sender = previous


def test_multiple_requests_in_one_conversation_can_propose_a_new_skill_without_drafting(local):
    f = local
    metrics_conversation(f)
    f.setup()
    refs = f.app.scan_batch()["refs"]
    f.app.sender = metrics_pattern
    f.app.analyse_scan(f.app.preview_scan(refs)["token"])
    (card,) = f.app.discoveries()
    assert card["count"] == 1 and card["bucket"] == "verify"
    assert card["classification"] == "Skill improvement"
    assert f.app.metrics()["candidates"] == 0
    f.app.refresh(True)
    detail = f.app.discovery(card["id"])
    assert detail["assessment"]["new_asset"] is True
    assert "skill_draft" not in detail["assessment"]
    assert detail["draft"] is None and detail["can_draft"]
    f.app.sender = lambda *_: pytest.fail("Preview sent a model request")
    preview = f.app.preview_skill_draft(card["id"], refs)
    assert preview["data"]["messages"][0]["content"] == drafts.PROMPT
    f.app.sender = draft_reply
    f.app.generate_skill_draft(preview["token"])
    updated = f.app.discovery(card["id"])
    assert updated["assessment"] == detail["assessment"]
    assert updated["draft"]["skill_draft"] == METRICS_DRAFT
    assert not updated["can_draft"]
    with pytest.raises(Problem, match="expired"):
        f.app.generate_skill_draft(preview["token"])
    assert detail["assessment"]["citations"] == refs
    assert [e["correction"]["ref"] for e in detail["examples"]] == refs
    assert not f.app.reviews() and not (f.skills / "evaluate-discovery").exists()


@pytest.mark.parametrize("kind", ["Instruction", "Spec", "Harness", "System prompt"])
def test_new_non_skill_assets_have_no_target_or_skill_draft(local, kind):
    f = local
    metrics_conversation(f)
    f.setup()
    proposal = {**PACKAGE_ASSESSMENT, "new_asset": True, "classification": kind + " improvement"}
    with pytest.raises(Problem, match="Invalid discovery assessment"):
        discovery.check_assessment({**proposal, "target": "existing.md"})
    scan(f, proposal)
    assert not f.app.discoveries()
    conversation(f, "another")
    f.app.refresh()
    scan(f, proposal)
    (card,) = f.app.discoveries()
    assert card["target"] is None and card["count"] == 2
    assert "existing " + kind.lower() in card["reason"]
    detail = f.app.discovery(card["id"])
    assert detail["assessment"]["new_asset"] is True
    assert not detail["can_draft"] and detail["draft"] is None
    refs = [e["correction"]["ref"] for e in detail["examples"]]
    assert len(refs) == 2
    with pytest.raises(Problem, match="new skill proposal"):
        f.app.preview_skill_draft(card["id"], refs)
    preview = f.app.preview_discovery(card["id"], refs, True)
    assert "new_skill" not in json.dumps(preview)
    assert json.loads(preview["data"]["messages"][1]["content"])["new_asset"] is True
    f.app.sender = lambda *_: {"assessment": proposal, "citations": refs}
    assert f.app.analyse_discovery(preview["token"])["new_asset"] is True


def test_old_new_skill_flag_preserves_proposal_and_draft_eligibility(local):
    f = local
    metrics_conversation(f)
    f.setup()
    scan(f, METRICS_ASSESSMENT)
    (card,) = f.app.discoveries()
    key = card["id"]
    original = f.app.discovery(key)["assessment"]
    legacy = original.copy()
    legacy["new_skill"] = legacy.pop("new_asset")
    with f.app.db:
        f.app.db.execute("UPDATE discovery_assessments SET data=?", (json.dumps(legacy),))
    f.app.refresh()
    assert f.app.discoveries() == [card]
    detail = f.app.discovery(key)
    assert detail["assessment"] == original and detail["can_draft"]
    generate(f)
    assert f.app.discovery(key)["draft"]["skill_draft"] == METRICS_DRAFT


def test_repeated_identical_follow_ups_do_not_establish_a_skill_workflow(local):
    f = local
    conversation(f, "metrics", "Show the metrics tab.", repeat=2)
    f.setup()
    f.app.sender = metrics_pattern
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    assert not f.app.discoveries()
    assert f.app.scan_batch()["candidates"] == 1


def test_editing_an_existing_skill_still_needs_two_conversations(local):
    f = local
    metrics_conversation(f)
    f.setup()
    scan(f, SKILL_ASSESSMENT)
    assert not f.app.discoveries()
    assert f.app.scan_batch()["candidates"] == 1


@pytest.mark.parametrize(
    "change",
    [
        {"skill_draft": METRICS_DRAFT},
        {"new_skill": True},
        {"new_asset": "true"},
        {"new_asset": "false"},
        {"new_asset": None},
        {"new_asset": 0},
        {"new_asset": 1},
        {"navigation_check": "both"},
        {"target": "evaluate-discovery"},
    ],
)
def test_invalid_proposal_leaves_the_batch_pending(local, change):
    f = local
    metrics_conversation(f)
    f.setup()
    refs = f.app.scan_batch()["refs"]
    f.app.sender = lambda _, data: package_pattern(data, {**METRICS_ASSESSMENT, **change})
    with pytest.raises(Problem, match="Invalid discovery assessment"):
        f.app.analyse_scan(f.app.preview_scan(refs)["token"])
    assert not f.app.discoveries() and f.app.scan_batch()["refs"] == refs


def test_full_assessments_require_a_boolean_but_older_records_still_open(local):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    refs = f.app.scan_batch()["refs"]
    old = PACKAGE_ASSESSMENT.copy()
    old.pop("new_asset")
    with pytest.raises(Problem, match="Invalid discovery assessment"):
        scan(f, old)
    assert not f.app.discoveries()
    scan(f)
    (card,) = f.app.discoveries()
    key = card["id"]
    original = f.app.discovery(key)["assessment"]
    assert original["new_asset"] is False
    with f.app.db:
        f.app.db.execute("UPDATE discovery_assessments SET data=json_remove(data,'$.new_asset')")
    assert f.app.discovery(key)["assessment"] == original
    preview = f.app.preview_discovery(key, refs, True)
    assert "navigation_check" not in json.dumps(preview)
    f.app.sender = lambda *_: {"assessment": old, "citations": refs}
    with pytest.raises(Problem, match="Invalid discovery assessment"):
        f.app.analyse_discovery(preview["token"])
    assert f.app.discovery(key)["assessment"] == original


def test_target_is_required_and_only_kept_with_cited_evidence(local):
    f = local
    conversation(f, "one", "Clarify AGENTS.md.")
    conversation(f, "two", "Fix AGENTS.md.")
    conversation(f, "third", "Change PRIVATE_PROMPT.")
    f.setup()
    previous = PACKAGE_ASSESSMENT.copy()
    previous.pop("target")
    with pytest.raises(Problem, match="Invalid discovery assessment"):
        discovery.check_assessment(previous)
    for invalid in ("", " ", "/tmp/name", "../name", "name\nname", False, [], 123):
        with pytest.raises(Problem, match="Invalid discovery assessment"):
            discovery.check_assessment({**previous, "target": invalid})

    def send(_, data):
        context = json.loads(data["messages"][1]["content"])
        response = package_pattern(data, {**previous, "target": "PRIVATE_PROMPT"})
        response["patterns"][0]["citations"] = [
            e["id"] for e in context["exchanges"] if "AGENTS.md" in e["follow_up"]
        ]
        return response

    f.app.sender = send
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    (card,) = f.app.discoveries()
    assert card["target"] is None
    key = card["id"]
    refs = f.app.discovery(key)["assessment"]["citations"]
    f.app.sender = lambda *_: {"assessment": {**previous, "target": "AGENTS.md"}, "citations": refs}
    result = f.app.analyse_discovery(f.app.preview_discovery(key, refs, True)["token"])
    assert result["target"] == f.app.discoveries()[0]["target"] == "AGENTS.md"
    with f.app.db:
        f.app.db.execute("UPDATE discovery_assessments SET data=json_remove(data,'$.target')")
    assert f.app.discovery(key)["assessment"]["target"] is None
    assert not discovery.cited_target("release", [{"request": "use pre-release"}])
    assert (
        discovery.cited_target("release", [{"observed_skills": [{"name": "release"}]}]) == "release"
    )


def test_draft_request_only_sends_selected_evidence_and_requires_confirmation(local):
    f = local
    metrics_conversation(f)
    conversation(f, "private", "Private unrelated request.")
    f.setup()
    refs = [e["ref"] for e in f.app.scan_batch()["items"] if e["session"] == "metrics"]
    scan(f, METRICS_ASSESSMENT)
    (card,) = f.app.discoveries()
    key = card["id"]
    before = f.app.discovery(key)
    f.app.sender = lambda *_: pytest.fail("Unconfirmed draft request")
    with pytest.raises(Problem):
        f.app.preview_skill_draft(key, refs[:1])
    preview = f.app.preview_skill_draft(key, refs)
    context = json.loads(preview["data"]["messages"][1]["content"])
    assert set(context) == {"examples"}
    assert "Private unrelated request" not in json.dumps(preview)
    f.app.discard()
    with pytest.raises(Problem, match="expired"):
        f.app.generate_skill_draft(preview["token"])
    preview = f.app.preview_skill_draft(key, refs)
    f.app.config["connection"]["model"] += "-changed"
    with pytest.raises(Problem, match="changed"):
        f.app.generate_skill_draft(preview["token"])
    f.app.sender = lambda *_: {"skill_draft": None, "citations": refs}
    with pytest.raises(Problem, match="No draft was saved"):
        f.app.generate_skill_draft(f.app.preview_skill_draft(key, refs)["token"])
    detail = f.app.discovery(key)
    assert detail["assessment"] == before["assessment"] and detail["draft"] is None


def test_legacy_skill_draft_moves_out_of_assessment_once(local):
    f = local
    metrics_conversation(f)
    f.setup()
    scan(f, METRICS_ASSESSMENT)
    (card,) = f.app.discoveries()
    key = card["id"]
    original = f.app.discovery(key)["assessment"]
    legacy = {**original, "skill_draft": METRICS_DRAFT}
    legacy.pop("new_asset")
    with f.app.db:
        f.app.db.execute("UPDATE discovery_assessments SET data=?", (json.dumps(legacy),))
    f.app.refresh()
    f.app.refresh()
    detail = f.app.discovery(key)
    assert detail["assessment"] == original and not detail["can_draft"]
    assert detail["draft"]["skill_draft"] == METRICS_DRAFT
    assert detail["draft"]["citations"] == original["citations"]
    assert f.app.preview_skill_install(key, card["version"], METRICS_DRAFT)["token"]


def test_reassessment_cannot_silently_remove_a_draft(local):
    f = local
    metrics_conversation(f)
    f.setup()
    refs = f.app.scan_batch()["refs"]
    f.app.sender = metrics_pattern
    f.app.analyse_scan(f.app.preview_scan(refs)["token"])
    (card,) = f.app.discoveries()
    generate(f)
    preview = f.app.preview_discovery(card["id"], refs, True)
    assert "skill_draft" not in json.dumps(preview)
    f.app.sender = lambda *_: {"assessment": SKILL_ASSESSMENT, "citations": refs}
    with pytest.raises(Problem, match="creation proposal"):
        f.app.analyse_discovery(preview["token"])
    assert f.app.discovery(card["id"])["draft"]["skill_draft"] == METRICS_DRAFT


def test_recheck_only_selected_unmatched_exchanges_without_resetting_history(local):
    f = local
    conversation(f, "existing")
    f.setup()
    scan(f)
    metrics_conversation(f)
    conversation(f, "unrelated", "Private unrelated request.")
    f.app.refresh()
    f.app.sender = lambda *_: {"patterns": []}
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    conversation(f, "pending")
    f.app.refresh()
    pending = f.app.scan_batch()
    missed = f.app.scan_batch(recheck=True)
    assert missed["pending"] == 3 and pending["pending"] == 1
    refs = [e["ref"] for e in missed["items"] if e["session"] == "metrics"]
    assert len(refs) == 2
    with pytest.raises(Problem, match="Evidence changed"):
        f.app.preview_scan(refs)
    with pytest.raises(Problem, match="Evidence changed"):
        f.app.preview_scan(pending["refs"], recheck=True)
    preview = f.app.preview_scan(refs, False, recheck=True)
    assert "Private unrelated request" not in json.dumps(preview)
    assert f.app.scan_batch() == pending
    f.app.sender = metrics_pattern
    f.app.analyse_scan(preview["token"])
    (card,) = f.app.discoveries()
    assert f.app.discovery(card["id"])["assessment"]["new_asset"]
    assert f.app.scan_batch(recheck=True)["pending"] == 1
    batch = f.app.scan_batch()
    assert batch["refs"] == pending["refs"] and batch["scanned"] == 4
    assert batch["candidates"] == 1 and batch["runs"][0]["completed"] == 2


def test_recheck_and_review_skill_draft_in_window(local, tmp_path, monkeypatch):
    import os

    from obo.desktop import document

    pw = pytest.importorskip("playwright.sync_api")
    f = local
    home = tmp_path / "personal"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    metrics_conversation(f)
    f.setup()
    f.app.sender = lambda *_: {"patterns": []}
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    f.app.sender = metrics_pattern
    bridge = Bridge(f.app, lambda: None)
    with pw.sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = browser.new_page(viewport={"width": 940, "height": 660})
        page.set_default_timeout(3500)
        page.expose_function("invoke", bridge.invoke)
        page.set_content(document())
        page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                        dispatchEvent(new Event("pywebviewready"))}""")

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        click("Discovery options")
        click("Recheck unmatched exchanges")
        assert page.get_by_role("button", name="Preview discovery").is_disabled()
        click("Select all")
        click("Preview discovery")
        preview = page.get_by_role("dialog", name="Review model request")
        pw.expect(preview).to_contain_text("new_asset")
        pw.expect(preview).not_to_contain_text("skill_draft")
        click("Analyse")
        page.get_by_text("1 conversation", exact=True).first.wait_for()
        draft = page.get_by_role("textbox", name="Draft SKILL.md")
        assert not draft.count()
        click("Draft skill…")
        pw.expect(preview).to_contain_text("skill_draft")
        click("Back")
        assert not draft.count()
        f.app.sender = draft_reply
        click("Draft skill…")
        click("Generate draft")
        assert draft.input_value() == METRICS_DRAFT and not draft.is_editable()
        assert not page.get_by_label("Include example").count()
        assert page.locator(".inboxEvidence .example").count() == 2
        # The first follow-up also starts the next exchange. Excluding it
        # would leave no complete examples for the diagnosis.
        click("More actions")
        click("Diagnose separately…")
        page.get_by_text("Privacy exclusions", exact=True).click()
        page.get_by_role("button", name="Analyse").wait_for()
        assert page.get_by_role("checkbox", name="Exclude example 1").is_disabled()
        assert page.get_by_role("checkbox", name="Exclude example 2").is_disabled()
        click("Back")
        assert page.get_by_role("main").evaluate("el => el.scrollWidth <= el.clientWidth")
        assert not page.get_by_role("button", name="Choose skill").count()
        page.evaluate("""Object.defineProperty(navigator, 'clipboard', {
          configurable: true, value: {writeText: async text => {window.copied = text}}
        })""")
        click("Copy draft")
        page.get_by_text("Copied", exact=True).wait_for()
        assert page.evaluate("window.copied") == METRICS_DRAFT
        path = f.project / ".agents/skills/evaluate-discovery/SKILL.md"
        click("Review and install")
        dialog = page.get_by_role("dialog", name="Review draft")
        dialog.get_by_text(str(path), exact=True).wait_for()
        assert dialog.get_by_role("radio", name="Project").is_checked()
        card = dialog.locator("label.chosen")
        card.get_by_text("Recommended", exact=True).wait_for()
        assert card.get_by_role("radio", name="Project").is_checked()
        dialog.get_by_role("radio", name="Shared library").check()
        dialog.get_by_text(str(f.skills / "evaluate-discovery/SKILL.md"), exact=True).wait_for()
        dialog.get_by_role("radio", name="Personal").check()
        dialog.get_by_text(
            str(home / ".agents/skills/evaluate-discovery/SKILL.md"), exact=True
        ).wait_for()
        dialog.get_by_role("button", name="Cancel").click()
        assert not (home / ".agents").exists() and not (f.skills / "evaluate-discovery").exists()
        assert not path.parent.exists()
        click("Plan this skill")
        click("Move to Suggested Improvements")
        step = page.get_by_role("region", name="Confirmed improvement")
        step.get_by_role("heading", name="Recommended change").wait_for()
        assert not draft.is_visible()
        assert not page.get_by_text("Related skills", exact=True).count()
        assert not page.get_by_role("button", name="Review skill").count()
        click("Review and install")
        assert draft.input_value() == METRICS_DRAFT and not draft.is_editable()
        dialog.get_by_text(str(path), exact=True).wait_for()
        if directory := os.getenv("OBO_TEST_CAPTURE", ""):
            page.screenshot(path=Path(directory) / "install-draft.png")
        click("Install skill")
        dialog.get_by_text("Installed in this project", exact=True).wait_for()
        click("Review Git changes")
        dialog.get_by_text("Commit one new file").wait_for()
        assert not dialog.get_by_role("button", name="Commit and push").count()
        click("Back")
        assert path.read_bytes() == METRICS_DRAFT.encode() and not f.calls
        click("Close for now")
        page.locator(".publishNext").get_by_role("button", name="Review Git changes").click()
        dialog.get_by_text("Commit one new file").wait_for()
        dialog.get_by_role("button", name="Close", exact=True).click()
        click("View installed skill")
        assert not dialog.get_by_role("button", name="Install skill").count()
        click("Share in Git library")
        assert (
            dialog.locator("label.chosen").get_by_role("radio", name="Shared library").is_checked()
        )
        dialog.locator("label", has_text="Project").get_by_text("Recommended").wait_for()
        dialog.get_by_role("button", name="Review Git changes").click()
        dialog.get_by_text("Commit one new file").wait_for()
        assert not (f.skills / "evaluate-discovery").exists()
        click("Back")
        dialog.get_by_role("radio", name="Project").check()
        assert not dialog.get_by_role("button", name="Mark resolved").count()
        click("Close for now")
        page.get_by_text("Record a local test", exact=True).click()
        page.get_by_text("Follow-up · untested").wait_for()
        assert f.app.discoveries()[0]["bucket"] == "followup"
        page.get_by_label("Outcome").select_option("worked")
        assert page.get_by_role("button", name="Save outcome").is_disabled()
        page.get_by_placeholder("Observation").fill(
            "New session evaluated a model using the rubric."
        )
        if directory := os.getenv("OBO_TEST_CAPTURE", ""):
            page.screenshot(path=Path(directory) / "verify-install.png")
        click("Save outcome")
        page.get_by_text("Verification queue clear").wait_for()
        click("Discovery options")
        click("Archived discoveries")
        page.get_by_text("Verified against the current fix.", exact=False).wait_for()
        click("Reopen")
        page.get_by_text("Follow-up · untested").wait_for()
        assert path.read_bytes() == METRICS_DRAFT.encode()
        browser.close()


def test_matching_singletons_over_separate_scans_requires_distinct_sessions(local):
    f = local
    conversation(f, "one", repeat=2)
    f.setup()
    scan(f)
    assert not f.app.discoveries()
    assert f.app.scan_batch()["candidates"] == 1
    assert not f.calls
    conversation(f, "two", "Our tooling is built around uv.")
    f.app.refresh(True)
    (item,) = f.app.scan_batch()["items"]
    private = f.app.preview_scan([item["ref"]], False)
    assert "Prefer uv" not in json.dumps(private)
    preview = f.app.preview_scan([item["ref"]])
    context = json.loads(preview["data"]["messages"][1]["content"])
    assert context["previous"] == {"P1": "Prefer uv for packages"}
    assert len(context["exchanges"]) == 1
    f.app.sender = lambda _, data: package_pattern(data)
    f.app.analyse_scan(preview["token"])
    (card,) = f.app.discoveries()
    assert card["count"] == 2
    assert card["title"] == "Prefer uv for packages"
    assert f.app.scan_batch()["candidates"] == 0
    assessment = f.app.discovery(card["id"])["assessment"]
    assert assessment["matched"] and assessment["citations"] == [item["ref"]]


def test_nested_skill_is_scoped_to_its_task_despite_duplicate_name(local):
    f = local
    nested = f.project / "service"
    path = nested / ".agents/skills/release/SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_text(f.path.read_text())
    conversation(f, "nested", skill=path, cwd=nested)
    conversation(f, "root", skill=path)
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    detail = f.app.discovery(card["id"])
    by_session = {e["correction"]["session"]: e["skills"] for e in detail["examples"]}
    (recorded,) = by_session["root"]
    assert recorded["absolute"] == str(path) and not recorded["registered"]
    (source,) = by_session["nested"]
    assert source["name"] == "release" and source["id"] != f.key and not source["registered"]


def test_discovery_decisions_and_previews_stay_with_the_history_folder(local, tmp_path):
    f = local
    conversation(f, "first")
    conversation(f, "second")
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    key = card["id"]
    f.app.dismiss_discovery(key, True)
    original = f.source
    f.source = tmp_path / "separate-history"
    f.source.mkdir()
    conversation(f, "first")
    conversation(f, "second")
    f.app.choose("source", f.source)
    f.app.configure(CONNECTION)
    assert f.app.discoveries() == []
    scan(f)
    assert f.app.discoveries() == [card]
    refs = [e["correction"]["ref"] for e in f.app.discovery(key)["examples"]]
    preview = f.app.preview_discovery(key, refs)
    f.app.choose("source", original)
    f.app.configure(CONNECTION)
    assert f.app.discoveries()[0]["status"] == "dismissed"
    with pytest.raises(Problem, match="expired"):
        f.app.analyse_discovery(preview["token"])
    assert not f.calls


def test_unregistered_skill_suggestions_stay_local_until_registration(local, tmp_path):
    f = local
    path = tmp_path / "private-source/SKILL.md"
    path.parent.mkdir()
    path.write_text(f.path.read_text())
    conversation(f, "first", skill=path)
    conversation(f, "second", skill=path)
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    examples = f.app.discovery(card["id"])["examples"]
    (skill,) = examples[0]["skills"]
    assert skill["name"] == "private-source" and not skill["registered"]
    refs = [e["correction"]["ref"] for e in examples]
    preview = f.app.preview_discovery(card["id"], refs)
    assert "private-source" not in json.dumps(preview)
    key = f.app.register_observed(
        skill["id"], examples[0]["reply"]["ref"], False, lambda: path.parent
    )
    assert f.app.discovery(card["id"])["examples"][0]["skills"][0]["id"] == key
    with pytest.raises(Problem, match="Evidence changed"):
        f.app.analyse_discovery(preview["token"])
    assert not f.calls


def test_scan_is_single_use_and_bound_to_the_previewed_exchange(local):
    f = local
    changed = conversation(f, "changed")
    conversation(f, "private", "Do not include this example.")
    f.setup()
    item = next(e for e in f.app.scan_batch()["items"] if e["session"] == "changed")
    preview = f.app.preview_scan([item["ref"]])
    assert "Do not include" not in json.dumps(preview)
    assert str(f.project) not in json.dumps(preview)
    f.app.discard()
    with pytest.raises(Problem, match="expired"):
        f.app.analyse_scan(preview["token"])
    preview = f.app.preview_scan([item["ref"]])
    # Change only the request, leaving the selected follow-up at the same offset.
    changed.write_text(changed.read_text().replace("Install pytest.", "Install pandas."))
    with pytest.raises(Problem, match="Evidence changed"):
        f.app.analyse_scan(preview["token"])
    with pytest.raises(Problem, match="expired"):
        f.app.analyse_scan(preview["token"])
    assert not f.calls
    assert f.app.scan_batch()["pending"] == 2


@pytest.mark.parametrize(
    "invalid",
    [
        {"title": "Unknown exchange", "citations": ["E9"]},
        {"match": "P1", "citations": ["E1"]},
        {"title": "Duplicate", "citations": ["E1", "E1"]},
        {"title": "Missing", "citations": []},
        {"title": "Blank\nline", "citations": ["E1"]},
    ],
)
def test_invalid_pattern_leaves_whole_batch_pending(local, invalid):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    refs = [item["ref"] for item in f.app.scan_batch()["items"]]
    preview = f.app.preview_scan(refs)
    f.app.sender = lambda _, data: {"patterns": [*package_pattern(data)["patterns"], invalid]}
    with pytest.raises(Problem, match="Invalid discovery"):
        f.app.analyse_scan(preview["token"])
    assert f.app.discoveries() == []
    assert f.app.scan_batch()["pending"] == 2


def test_offline_index_allows_paging_then_only_approved_exchanges_are_checkpointed(local):
    f = local
    for n in range(14):
        conversation(f, str(n), f"An ordinary follow-up {n}.")
    f.setup()
    f.app.configure({"endpoint": "", "model": "", "secret": ""})
    first = f.app.scan_batch()
    assert first["pending"] == 14 and first["scanned"] == 0
    assert len(first["items"]) == first["size"] == 12
    older = f.app.scan_batch(first["size"])
    refs = [item["ref"] for item in older["items"]]
    assert len(refs) == 2 and not set(refs).intersection(i["ref"] for i in first["items"])
    with pytest.raises(Problem, match="Configure a model"):
        f.app.preview_scan(refs)
    assert f.app.discoveries() == []
    assert not f.calls
    f.app.configure({"provider": "codex"})
    preview = f.app.preview_scan(refs)
    assert preview["endpoint"] == "codex exec"
    assert "max_completion_tokens" not in preview["data"]

    def empty(settings, data):
        f.calls.append(data)
        return {"patterns": []}

    f.app.sender = empty
    f.app.analyse_scan(preview["token"])
    with pytest.raises(Problem, match="expired"):
        f.app.analyse_scan(preview["token"])
    assert f.calls == [preview["data"]]
    f.app.refresh(True)
    assert f.app.discoveries() == []
    batch = f.app.scan_batch()
    assert batch["items"] == first["items"]
    assert batch["pending"] == 12 and batch["scanned"] == 2
    assert batch["runs"][0]["patterns"] == 0


def test_scan_progress_and_run_history_distinguish_failure_from_no_repeats(local):
    f = local
    conversation(f, "one", "private follow-up")
    conversation(f, "two", "unrelated")
    f.setup()
    bridge = Bridge(f.app, lambda: None)
    ref = f.app.scan_batch()["items"][0]["ref"]
    token = f.app.preview_scan([ref])["token"]

    def limited(_, data):
        assert bridge.invoke("scan_progress", [token])["value"] == {
            "phase": "waiting",
            "completed": 0,
        }
        raise Problem("Codex reported a subscription usage limit.")

    f.app.sender = limited
    with pytest.raises(Problem, match="usage limit"):
        f.app.analyse_scan(token)
    assert bridge.invoke("scan_progress", [token])["value"] is None
    batch = f.app.scan_batch()
    assert batch["pending"] == 2
    (failed,) = batch["runs"]
    assert failed["state"] == "failed" and "usage limit" in failed["error"]
    assert failed["patterns"] is None
    f.app.sender = lambda _, data: package_pattern(data)
    f.app.analyse_scan(f.app.preview_scan([ref])["token"])
    f.app.refresh(True)
    batch = f.app.scan_batch()
    assert batch["candidates"] == 1 and not f.app.discoveries()
    completed, earlier = batch["runs"]
    assert completed["state"] == "complete" and completed["patterns"] == 1
    assert completed["size"] == 1 and completed["duration"] >= 0 and completed["started"]
    assert earlier == failed
    assert "private follow-up" not in json.dumps(batch["runs"])
    assert "Prefer uv" not in json.dumps(batch["runs"])
    f.app.delete("DELETE")
    assert not f.app.scan_batch()["runs"]


def test_reopening_after_interruption_preserves_pending_batch_and_limits_history(local):
    f = local
    conversation(f, "one")
    f.setup()
    ref = f.app.scan_batch()["items"][0]["ref"]

    def stop(*args):
        raise SystemExit()

    f.app.sender = stop
    with pytest.raises(SystemExit):
        f.app.analyse_scan(f.app.preview_scan([ref])["token"])
    f.app.close()
    f.app = App(f.home, f.fake)
    f.app.refresh()
    batch = f.app.scan_batch()
    assert batch["runs"][0]["state"] == "interrupted"
    assert batch["pending"] == 1 and batch["scanned"] == 0

    def failed(*args):
        raise OSError("private provider details")

    f.app.sender = failed
    for _ in range(20):
        with pytest.raises(Problem, match="Scan failed"):
            f.app.analyse_scan(f.app.preview_scan([ref])["token"])
    runs = f.app.scan_batch()["runs"]
    assert len(runs) == 20 and all(r["state"] == "failed" for r in runs)
    assert "private provider details" not in json.dumps(runs)


def test_one_approval_processes_all_selected_pages_and_matches_across_requests(local):
    f = local
    for n in range(27):
        conversation(f, str(n), f"Use uv for package {n}.")
    f.setup()
    batch = f.app.scan_batch()
    refs = batch["refs"]
    assert len(refs) == batch["pending"] == 27
    selected = [ref for i, ref in enumerate(refs) if i not in (0, 13)]
    preview = f.app.preview_scan(selected)
    assert len(preview["additional"]) == 2 and not f.calls

    def send(_, data):
        context = json.loads(data["messages"][1]["content"])
        f.calls.append(context)
        if len(f.calls) == 1:
            conversation(f, "late", "New exchange outside the selection.")
        return package_pattern(data)

    f.app.sender = send
    f.app.analyse_scan(preview["token"])
    assert [len(c["exchanges"]) for c in f.calls] == [12, 12, 1]
    assert f.calls[1]["previous"] == {"P1": "Prefer uv for packages"}
    assert [c["exchanges"] for c in f.calls] == [
        json.loads(content)["exchanges"]
        for content in [preview["data"]["messages"][1]["content"], *preview["additional"]]
    ]
    after = f.app.scan_batch()
    assert after["pending"] == 3 and after["scanned"] == 25
    assert set(after["refs"]).intersection(refs) == {refs[0], refs[13]}
    assert f.app.discoveries()[0]["count"] == 25
    (run,) = after["runs"]
    assert run["state"] == "complete" and run["completed"] == run["size"] == 25
    assert run["patterns"] == 1


@pytest.mark.parametrize("reason", ["quota", "stop", "changed"])
def test_queue_checkpoints_completed_exchanges_and_stops_before_more_spending(local, reason):
    f = local
    for n in range(26):
        conversation(f, str(n))
    f.setup()
    refs = f.app.scan_batch()["refs"]
    later = f.app.scan_batch(12)["items"][0]["session"]
    token = f.app.preview_scan(refs)["token"]
    bridge = Bridge(f.app, lambda: None)

    def send(_, data):
        progress = bridge.invoke("scan_progress", [token])["value"]
        assert progress["completed"] == len(f.calls) * 12
        f.calls.append(data)
        if reason == "stop":
            bridge.invoke("stop_scan", [token])
        if reason == "changed":
            conversation(f, later, "Unapproved replacement.")
        if reason == "quota" and len(f.calls) == 2:
            raise Problem("Subscription usage limit reached.")
        return package_pattern(data)

    f.app.sender = send
    if reason == "stop":
        f.app.analyse_scan(token)
    else:
        with pytest.raises(Problem, match="usage limit|Evidence changed"):
            f.app.analyse_scan(token)
    assert len(f.calls) == (2 if reason == "quota" else 1)
    batch = f.app.scan_batch()
    assert batch["scanned"] == 12 and batch["pending"] == 14
    assert not set(refs[:12]).intersection(batch["refs"])
    (run,) = batch["runs"]
    assert run["state"] == ("stopped" if reason == "stop" else "failed")
    assert run["completed"] == 12 and run["size"] == 26
    with pytest.raises(Problem, match="expired"):
        f.app.analyse_scan(token)
    f.app.sender = lambda _, data: package_pattern(data)
    f.app.analyse_scan(f.app.preview_scan(batch["refs"])["token"])
    assert f.app.scan_batch()["pending"] == 0
    assert f.app.discoveries()[0]["count"] == 26


def test_large_exchanges_are_split_automatically_within_the_request_limit(local):
    f = local
    for n in range(12):
        path = conversation(f, str(n), "長" * 1500)
        path.write_text(path.read_text().replace("Install pytest.", "請" * 1200))
    f.setup()
    preview = f.app.preview_scan(f.app.scan_batch()["refs"])
    assert preview["additional"]

    def send(_, data):
        assert len(json.dumps(data, ensure_ascii=False).encode()) <= 65536
        f.calls.append(data)
        return package_pattern(data)

    f.app.sender = send
    f.app.analyse_scan(preview["token"])
    assert len(f.calls) == len(preview["additional"]) + 1
    assert f.app.scan_batch()["pending"] == 0
    assert f.app.discoveries()[0]["count"] == 12


def test_upgrade_preserves_previous_completed_run_counts(local):
    f = local
    conversation(f, "one")
    f.setup()
    scan(f)
    with f.app.db:
        f.app.db.execute("ALTER TABLE discovery_runs DROP COLUMN completed")
    f.app.close()
    f.app = App(f.home, f.fake)
    f.app.refresh()
    batch = f.app.scan_batch()
    assert batch["pending"] == 0
    assert batch["runs"][0]["completed"] == batch["runs"][0]["size"] == 1


def test_all_pending_refreshes_before_preview_and_stops_at_approved_selection(local):
    f = local
    for n in range(13):
        conversation(f, str(n))
    f.setup()
    stale = f.app.scan_batch()["refs"]
    conversation(f, "before-preview", "Include this newly indexed exchange.")
    preview = f.app.preview_scan(stale, True, True)
    assert preview["selection"]["pending"] == 14
    assert not f.calls
    conversation(f, "after-preview", "Outside the approved selection.")

    def send(_, data):
        f.calls.append(data)
        return package_pattern(data)

    f.app.sender = send
    f.app.analyse_scan(preview["token"])
    assert len(f.calls) == 2
    assert "Include this newly indexed exchange." in json.dumps(f.calls)
    assert "Outside the approved selection." not in json.dumps(f.calls)
    after = f.app.scan_batch()
    assert after["scanned"] == after["runs"][0]["size"] == 14
    assert after["items"][0]["session"] == "after-preview"
    assert after["pending"] == 1


def test_scan_saves_a_full_assessment_with_citations_in_the_same_request(local):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    preview = f.app.preview_scan(f.app.scan_batch()["refs"])
    long_rule = (
        "Use the project's selected package manager. " * 15
        + "\n\nKeep pip for the compatibility job."
    )
    fields = {
        "classification": "Instruction improvement",
        "target": None,
        "status": "Needs review",
        "new_asset": False,
        "observation": "The user asked for uv twice.",
        "recommendation": long_rule,
        "reasoning": "Both examples concern the same project.",
        "exceptions": "The compatibility job has different constraints.",
        "next_step": "Check the project's installation guide.",
    }

    def send(_, data):
        f.calls.append(data)
        return {
            "patterns": [
                {"title": "Package installation", "citations": ["E1", "E2"], "assessment": fields}
            ]
        }

    f.app.sender = send
    f.app.analyse_scan(preview["token"])
    assert f.calls == [preview["data"]]
    assert "recommendation" in f.calls[0]["messages"][0]["content"]
    (card,) = f.app.discoveries()
    assert card["title"] == "Package installation"
    detail = f.app.discovery(card["id"])
    assessment = detail["assessment"]
    assert {k: assessment[k] for k in fields} == fields
    assert assessment["version"] == detail["version"]
    assert assessment["citations"] == [e["correction"]["ref"] for e in detail["examples"]]
    assert not assessment["matched"] and detail["diagnosis"] is None
    f.app.refresh(True)
    assert f.app.discovery(card["id"])["assessment"] == assessment
    assert len(f.calls) == 1


def test_older_discovery_gets_a_previewed_assessment_without_losing_diagnosis(local):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    key = card["id"]
    refs = [e["correction"]["ref"] for e in f.app.discovery(key)["examples"]]
    f.app.sender = diagnosis
    previous = f.app.analyse_discovery(f.app.preview_discovery(key, refs)["token"])
    with f.app.db:
        f.app.db.execute("DELETE FROM discovery_assessments")
    assert f.app.discovery(key)["assessment"] is None
    preview = f.app.preview_discovery(key, refs, True)
    assert "recommendation" in preview["data"]["messages"][0]["content"]
    assert not f.calls
    f.app.sender = lambda *_: {"assessment": PACKAGE_ASSESSMENT, "citations": refs[:1]}
    with pytest.raises(Problem, match="citations"):
        f.app.analyse_discovery(preview["token"])
    assert f.app.discovery(key)["assessment"] is None
    preview = f.app.preview_discovery(key, refs, True)
    assert '"rating"' not in preview["data"]["messages"][0]["content"]
    f.app.sender = lambda *_: {"assessment": PACKAGE_ASSESSMENT, "citations": refs}
    result = f.app.analyse_discovery(preview["token"])
    detail = f.app.discovery(key)
    assert result == detail["assessment"]
    assert "rating" not in result and not f.app.metrics()["quality"]["ratings"]
    assert result["recommendation"] == PACKAGE_ASSESSMENT["recommendation"]
    assert detail["diagnosis"] == previous
    assert f.app.scan_batch()["pending"] == 0


@pytest.mark.parametrize(
    "bad",
    [
        None,
        {},
        {"recommendation": " "},
        {"status": "Verified"},
        {"rating": "Unsupported"},
        {"rating": "Valid"},
    ],
)
def test_bad_automatic_assessment_cannot_replace_previous_results(local, bad):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    scan(f)
    key = f.app.discoveries()[0]["id"]
    original = f.app.discovery(key)["assessment"]
    conversation(f, "three")
    f.app.refresh()
    preview = f.app.preview_scan(f.app.scan_batch()["refs"])

    def malformed(_, data):
        response = package_pattern(data)
        pattern = response["patterns"][0]
        if bad is None:
            del pattern["assessment"]
        else:
            pattern["assessment"] = {**PACKAGE_ASSESSMENT, **bad} if bad else {}
        return response

    f.app.sender = malformed
    with pytest.raises(Problem, match="Invalid discovery assessment"):
        f.app.analyse_scan(preview["token"])
    assert f.app.scan_batch()["pending"] == 1
    assert f.app.discovery(key)["assessment"] == original


def test_current_navigation_is_previewed_and_rechecked_before_sending(local, monkeypatch):
    f = local
    conversation(f, "one", "Open Discoveries first.")
    conversation(f, "two", "Keep Skills under More.")
    f.setup()
    navigation = {"home": "Discoveries", "more": ["Skills"]}
    monkeypatch.setattr(discovery, "NAVIGATION", navigation)
    preview = f.app.preview_scan(f.app.scan_batch()["refs"])
    facts = json.loads(preview["data"]["messages"][1]["content"])["current_obo"]
    assert facts["navigation"] == navigation
    monkeypatch.setattr(discovery, "NAVIGATION", None)
    with pytest.raises(Problem, match="Evidence changed"):
        f.app.analyse_scan(preview["token"])
    assert not f.calls
    scan(f)
    key = f.app.discoveries()[0]["id"]
    refs = [e["correction"]["ref"] for e in f.app.discovery(key)["examples"]]
    monkeypatch.setattr(discovery, "NAVIGATION", navigation)
    assessment = f.app.preview_discovery(key, refs, True)
    facts = json.loads(assessment["data"]["messages"][1]["content"])["current_obo"]
    assert facts["navigation"] == navigation
    monkeypatch.setattr(discovery, "NAVIGATION", None)
    with pytest.raises(Problem, match="Evidence changed"):
        f.app.analyse_discovery(assessment["token"])
    assert not f.calls


def test_discovery_checks_registration_without_sharing_unrelated_sources(local, tmp_path):
    f = local
    conversation(f, "named", "Register agent-kit.")
    conversation(f, "other", "Registration first.")
    f.setup()
    kit = tmp_path / "agent-kit"
    private = tmp_path / "private-library"
    for directory in (kit, private):
        directory.mkdir()
        (directory / "SKILL.md").write_bytes(f.path.read_bytes())
    f.app.register_directories([kit, private])
    selection = f.app.scan_batch()["refs"]
    preview = f.app.preview_scan(selection)
    assert not f.calls
    assert "private-library" not in json.dumps(preview)
    assert str(tmp_path) not in json.dumps(preview)
    data = preview["data"]
    facts = json.loads(data["messages"][1]["content"])["current_obo"]
    assert facts["registered_count"] == 3 and facts["unavailable_count"] == 0
    assert facts["mentioned_registered_sources"] == [{"name": "agent-kit", "available": True}]
    assert "already requires registration" in facts["registration"]
    assert "satisfied requirements" in data["messages"][0]["content"]
    kit.rename(tmp_path / "moved")
    with pytest.raises(Problem, match="Evidence changed"):
        f.app.analyse_scan(preview["token"])
    assert not f.calls
    scan(f)
    (card,) = f.app.discoveries()
    key = card["id"]
    detail = f.app.discovery(key)
    refs = {e["correction"]["session"]: e["correction"]["ref"] for e in detail["examples"]}
    preview = f.app.preview_discovery(key, [refs["other"]])
    assert "agent-kit" not in json.dumps(preview)
    preview = f.app.preview_discovery(key, list(refs.values()), True)
    facts = json.loads(preview["data"]["messages"][1]["content"])["current_obo"]
    assert facts["unavailable_count"] == 1
    assert facts["mentioned_registered_sources"] == [{"name": "agent-kit", "available": False}]
    (tmp_path / "moved").rename(kit)
    with pytest.raises(Problem, match="Evidence changed"):
        f.app.analyse_discovery(preview["token"])
    assert not f.calls
    assert f.app.discoveries()[0]["status"] == "changed"
    updated = f.app.discovery(key)
    assert updated["assessment"]["version"] != updated["version"]
    assert updated["assessment"] == detail["assessment"]


def scan_requirement(f, status, check=None):
    def send(_, data):
        result = package_pattern(data)
        fields = {**PACKAGE_ASSESSMENT, "status": status}
        if check:
            fields["registration_check"] = check
        result["patterns"][0]["assessment"] = fields
        return result

    f.app.sender = send
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    return f.app.discoveries()[0]


@pytest.mark.parametrize(
    ("status", "check", "bucket"),
    [
        ("Needs review", None, "verify"),
        ("Needs review", "source:uncited", "verify"),
        ("Unclear", None, "verify"),
        ("Potentially resolved", None, "verify"),
        ("Potentially resolved", "policy", "resolved"),
        ("Potentially resolved", "source:project", "verify"),
        ("Potentially resolved", "source:missing", "verify"),
    ],
)
def test_placement_needs_local_confirmation_for_automatic_archive(local, status, check, bucket):
    f = local
    conversation(f, "one", "Obo must require registration before review.")
    conversation(f, "two", "Require registration in Obo before managing skills.")
    f.setup()
    card = scan_requirement(f, status, check)
    assert card["bucket"] == bucket
    assert f.app.scan_batch()["pending"] == 0
    f.app.refresh(True)
    assert f.app.discoveries() == [card]


def test_live_registration_resolves_then_reopens_when_evidence_changes(local, tmp_path):
    f = local
    conversation(f, "one", "Register agent-kit with Obo.")
    conversation(f, "two", "Obo should have agent-kit registered.")
    f.setup()
    first = scan_requirement(f, "Needs review", "source:agent-kit")
    assert first["bucket"] == "inbox"
    assert "no registered source named agent-kit" in first["reason"]
    assert "Settings" in first["action"] and "agent-kit" in first["action"]
    kit = tmp_path / "agent-kit"
    kit.mkdir()
    (kit / "SKILL.md").write_bytes(f.path.read_bytes())
    f.app.register_directories([kit])
    (verified,) = f.app.discoveries()
    assert verified["bucket"] == "resolved" and "agent-kit" in verified["reason"]
    with pytest.raises(Problem, match="Evidence changed"):
        f.app.resolve_discovery(first["id"], first["version"], True)
    kit.rename(tmp_path / "moved")
    assert f.app.discoveries()[0]["bucket"] == "verify"
    (tmp_path / "moved").rename(kit)
    assert f.app.discoveries() == [verified]
    second = tmp_path / "nested/agent-kit"
    second.mkdir(parents=True)
    (second / "SKILL.md").write_bytes(f.path.read_bytes())
    (duplicate,) = f.app.register_directories([second])
    assert f.app.discoveries()[0]["bucket"] == "verify"
    f.app.unregister_library(duplicate)
    assert f.app.discoveries() == [verified]
    assert not f.calls
    later_follow_up(f, "discussion", "Can you review this discovery?")
    assert match_with_proof(f) == verified
    later_follow_up(f, "recurrence", "Obo registered the wrong checkout of agent-kit.")
    next_card = match_with_proof(f)
    assert next_card["id"] == first["id"] and next_card["bucket"] == "verify"


def later_follow_up(f, name, text):
    log = conversation(f, name, text)
    lines = log.read_text().splitlines()
    last = json.loads(lines[-1])
    last["timestamp"] = datetime.now(UTC).isoformat()
    log.write_text("\n".join([*lines[:-1], json.dumps(last)]) + "\n")


def match_with_proof(f, *, quote=None):
    def send(_, data):
        result = package_pattern(data)
        result["patterns"][0]["recurrence"] = {
            e["id"]: e["follow_up"] if quote is None else quote
            for e in json.loads(data["messages"][1]["content"])["exchanges"]
        }
        return result

    f.app.refresh()
    f.app.sender = send
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    return f.app.discoveries()[0]


def legacy_resolution(f, key, version):
    # Seed an existing manual decision from before verified fixes were required.
    f.app._save_decision(key, version, True, None, None)


@pytest.mark.parametrize("resolved", [True, False])
def test_discussion_old_feedback_and_reassessment_keep_user_decisions(local, resolved):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    key = card["id"]
    if resolved:
        legacy_resolution(f, key, card["version"])
    else:
        f.app.confirm_discovery(key, card["version"], "Replace the pip command.")
    (before,) = f.app.discoveries()
    original = f.app.discovery(key)["assessment"]
    later_follow_up(f, "copied", card["title"])
    later_follow_up(f, "question", f"Help me with “{card['title']}”")
    conversation(f, "old", "You used pip again.")
    assert match_with_proof(f) == before
    later_follow_up(f, "unsupported", "Can you review this finding?")
    assert match_with_proof(f, quote="You used pip again.") == before
    later_follow_up(f, "ambiguous", "Tell me more about the example.")
    f.app.refresh()
    scan(f)
    assert f.app.scan_batch()["pending"] == 0
    assert f.app.discovery(key)["assessment"] == original
    refs = original["citations"]
    f.app.sender = lambda *_: {
        "assessment": {**PACKAGE_ASSESSMENT, "status": "Unclear"},
        "citations": refs,
    }
    f.app.analyse_discovery(f.app.preview_discovery(key, refs, True)["token"])
    assert f.app.discovery(key)["assessment"]["status"] == "Unclear"
    assert f.app.discoveries() == [before]


def test_mixed_scan_keeps_only_the_new_failure(local):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    legacy_resolution(f, card["id"], card["version"])
    later_follow_up(f, "copied", "Explain this discovery: " + card["title"])
    later_follow_up(f, "problem", "The new build still runs pip instead of uv.")
    changed = match_with_proof(f)
    assert changed["bucket"] == "verify"
    detail = f.app.discovery(card["id"])
    assert {e["correction"]["session"] for e in detail["examples"]} == {"one", "two", "problem"}
    assert detail["version"] != detail["assessment"]["version"]
    assert f.app.scan_batch()["pending"] == 0


@pytest.mark.parametrize(
    ("text", "scope"),
    [
        ("Check Obo’s main tabs.", "home"),
        ("Open Metrics.", "home"),
        ("Check the More menu.", "more"),
        ("Find it in More.", "more"),
        ("Choose Agent Configuration.", "more"),
        ("Move it from the main tabs to the More menu.", "both"),
        ("Confirm the navigation still matches.", "both"),
        ("Summarise metrics in more detail.", None),
        ("Open more files and open Git config.", None),
        ("Review the Git diff in Codex.", None),
    ],
)
def test_navigation_scope_uses_local_evidence(text, scope, monkeypatch):
    monkeypatch.setattr(
        discovery,
        "NAVIGATION",
        {
            "home": "Discoveries",
            "terminal": "Codex",
            "metrics": "Metrics",
            "more": ["Agent Configuration", "Git"],
        },
    )
    for key in ("feedback", "follow_up"):
        facts = discovery.dependencies("Guidance", PACKAGE_ASSESSMENT, [], [{key: text}])
        assert facts["navigation"] == scope


def test_legacy_navigation_hint_survives_upgrade(local):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    old = f.app.discovery(card["id"])["assessment"]
    old.pop("dependencies")
    old.pop("new_asset")
    old["navigation_check"] = "more"
    with f.app.db:
        f.app.db.execute("UPDATE discovery_assessments SET data=?", (json.dumps(old),))
    f.app.refresh()
    report = f.app.discovery(card["id"])["assessment"]
    assert report["dependencies"]["navigation"] == "more"
    assert "navigation_check" not in report and report["new_asset"] is False


def test_only_related_environment_changes_require_another_check(local, tmp_path, monkeypatch):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    monkeypatch.setattr(discovery, "NAVIGATION", {"home": "Discoveries", "more": ["Skills"]})
    scan(f)
    (card,) = f.app.discoveries()
    key = card["id"]
    refs = f.app.discovery(key)["assessment"]["citations"]
    f.app.sender = lambda *_: {
        "assessment": {**PACKAGE_ASSESSMENT, "next_step": "Check Obo's main tabs."},
        "citations": refs,
    }
    f.app.analyse_discovery(f.app.preview_discovery(key, refs, True)["token"])
    legacy_resolution(f, key, f.app.discoveries()[0]["version"])
    (before,) = f.app.discoveries()
    extra = tmp_path / "unrelated"
    extra.mkdir()
    (extra / "SKILL.md").write_bytes(f.path.read_bytes())
    f.app.register_directories([extra])
    monkeypatch.setattr(discovery, "NAVIGATION", {"home": "Discoveries", "more": []})
    assert f.app.discoveries() == [before]
    monkeypatch.setattr(
        discovery, "NAVIGATION", {"home": "Discoveries", "more": [], "metrics": "Metrics"}
    )
    (changed,) = f.app.discoveries()
    assert changed["bucket"] == "verify" and "navigation changed" in changed["reason"]
    monkeypatch.setattr(discovery, "NAVIGATION", {"home": "Skills", "more": []})
    (changed,) = f.app.discoveries()
    assert changed["bucket"] == "verify" and "navigation changed" in changed["reason"]
    assert not f.calls


def test_confirmed_next_step_is_local_and_rechecked_on_a_real_recurrence(local):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    key = card["id"]
    version = card["version"]
    assert card["bucket"] == "verify" and not card["action"]
    for invalid in (" ", "x" * 2001, None):
        with pytest.raises(Problem, match="next step"):
            f.app.confirm_discovery(key, version, invalid)
    step = "Update the installation section of CONTRIBUTING.md."
    f.app.confirm_discovery(key, version, step)
    f.app.close()
    f.app = App(f.home, f.fake)
    f.app.refresh(True)
    (confirmed,) = f.app.discoveries()
    assert confirmed["bucket"] == "inbox" and confirmed["action"] == step
    assert "You confirmed" in confirmed["reason"]
    refs = [e["correction"]["ref"] for e in f.app.discovery(key)["examples"]]
    assert step not in json.dumps(f.app.discussion(key, refs)["context"])
    assert not f.calls
    f.app.resolve_discovery(key, version, False)
    assert f.app.discoveries()[0]["bucket"] == "verify"
    f.app.confirm_discovery(key, version, step)
    later_follow_up(f, "three", "The new CI job uses pip again, please use uv.")
    changed = match_with_proof(f, quote="uses pip again")
    assert changed["bucket"] == "verify" and not changed["action"]
    assert changed["previous_action"] == step
    assert "again" in changed["reason"]
    with pytest.raises(Problem, match="Evidence changed"):
        f.app.confirm_discovery(key, version, step)


def test_older_decisions_survive_next_step_upgrade(local):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    legacy_resolution(f, card["id"], card["version"])
    with f.app.db:
        for column in ("action", "decided", "basis", "recurrence", "previous_action"):
            f.app.db.execute(f"ALTER TABLE discovery_decisions DROP COLUMN {column}")
    f.app.close()
    f.app = App(f.home, f.fake)
    (saved,) = f.app.discoveries()
    assert saved["bucket"] == "resolved" and saved["action"] is None
    f.app.resolve_discovery(saved["id"], saved["version"], False)
    assert f.app.discoveries()[0]["bucket"] == "verify"


def test_legacy_resolution_is_local_reversible_and_scoped_to_current_evidence(local, tmp_path):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    scan(f)
    with f.app.db:
        f.app.db.execute("DELETE FROM discovery_assessments")
    (old,) = f.app.discoveries()
    assert old["bucket"] == "earlier"
    args = (old["id"], old["version"])
    with pytest.raises(Problem, match="available registered source"):
        f.app.resolve_discovery(*args, True, "missing")
    f.app.resolve_discovery(*args, True, "project")
    f.app.close()
    f.app = App(f.home, f.fake)
    f.app.refresh(True)
    assert f.app.discoveries()[0]["bucket"] == "resolved"
    extra = tmp_path / "extra"
    extra.mkdir()
    (extra / "SKILL.md").write_bytes(f.path.read_bytes())
    (added,) = f.app.register_directories([extra])
    assert f.app.discoveries()[0]["bucket"] == "resolved"
    f.app.unregister_library(added)
    f.app.unregister_library(f.app.library_sources()[0]["id"])
    assert f.app.discoveries()[0]["bucket"] == "earlier"
    f.app.register_library(f.skills)
    f.app.resolve_discovery(*args, False)
    assert f.app.discoveries()[0]["bucket"] == "earlier"
    legacy_resolution(f, *args)
    f.app.dismiss_discovery(old["id"], True)
    assert f.app.discoveries()[0]["bucket"] == "dismissed"
    f.app.dismiss_discovery(old["id"], False)
    assert f.app.discoveries()[0]["bucket"] == "resolved"
    assert not f.calls
    later_follow_up(f, "new", "You used pip again. Switch back to uv.")
    assert match_with_proof(f)["bucket"] == "verify"
    legacy_resolution(f, old["id"], f.app.discoveries()[0]["version"])
    f.app.delete("DELETE")
    assert not f.app.db.execute("SELECT * FROM discovery_decisions").fetchall()


def test_source_check_needs_a_cited_user_mention_and_live_registration(local, tmp_path):
    f = local
    conversation(f, "one", "Register agent-kit.")
    conversation(f, "two", "Use Obo to register agent-kit.")
    f.setup()
    kit = tmp_path / "agent-kit"
    kit.mkdir()
    (kit / "SKILL.md").write_bytes(f.path.read_bytes())
    f.app.register_directories([kit])
    card = scan_requirement(f, "Potentially resolved", "source:agent-kit")
    assert card["bucket"] == "resolved"
    f.app.resolve_discovery(card["id"], card["version"], False)
    assert f.app.discoveries()[0]["bucket"] == "verify"
    key = card["id"]
    refs = [e["correction"]["ref"] for e in f.app.discovery(key)["examples"]]
    f.app.sender = lambda *_: {
        "assessment": {
            **PACKAGE_ASSESSMENT,
            "status": "Potentially resolved",
            "registration_check": "source:agent-kit",
        },
        "citations": refs,
    }
    f.app.analyse_discovery(f.app.preview_discovery(key, refs, True)["token"])
    assert f.app.discoveries()[0]["bucket"] == "resolved"
    kit.rename(tmp_path / "missing")
    assert f.app.discoveries()[0]["bucket"] == "verify"


def test_discovery_highlights_matching_commands_and_current_registered_rules_locally(local):
    f = local
    f.path.write_text(
        f.path.read_text() + "\n" + "Unrelated.\n" * 100 + "Run pip install pytest only in CI.\n"
    )
    log = conversation(f, "first", skill=f.path)
    log.write_text(
        log.read_text().replace(
            "pip install pytest", "Background. " * 100 + "pip install pytest" + " More." * 200
        )
    )
    conversation(f, "second")
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    detail = f.app.discovery(card["id"])
    example = next(e for e in detail["examples"] if e["reply"]["session"] == "first")
    excerpt = example["reply"]["excerpt"]
    assert "pip install pytest" in excerpt and len(excerpt) < 500
    rule = detail["instructions"][f.key]
    assert "Run pip install pytest only in CI." in rule["passage"]
    assert "trivy" not in rule["passage"]
    assert "Unrelated." in rule["context"] and "trivy" not in rule["context"]
    assert (
        rule["line"]
        == f.path.read_text().splitlines().index("Run pip install pytest only in CI.") + 1
    )
    preview = f.app.preview_discovery(card["id"], [example["correction"]["ref"]])
    assert "only in CI" not in json.dumps(preview)
    assert not f.calls


def test_review_stays_with_discovery_and_rejects_unrelated_or_stale_evidence(local):
    f = local
    conversation(f, "one", skill=f.path)
    conversation(f, "two", skill=f.path)
    f.setup()
    scan(f, SKILL_ASSESSMENT)
    (card,) = f.app.discoveries()
    key = card["id"]
    detail = f.app.discovery(key)
    refs = [e["correction"]["ref"] for e in detail["examples"]]
    origin = {"id": key, "version": detail["version"], "sha256": f.app.skill(f.key)["sha256"]}
    rid = f.app.preview(refs, [], f.key, "exception", origin)["saved"]
    f.app.preview(refs, [], f.key, "exception")
    f.app.refresh(True)
    (review,) = f.app.reviews(key)
    assert review["id"] == rid and review["status"] == "exception"
    assert len(f.app.reviews()) == 2
    conversation(f, "three")
    f.app.refresh()
    other = next(t for t in f.app.search({})["items"] if t["session"] == "three")
    with pytest.raises(Problem, match="current discovery"):
        f.app.preview([other["ref"]], [], f.key, "exception", origin)
    f.path.write_text(f.path.read_text() + "\nChanged rule.")
    with pytest.raises(Problem, match="skill changed"):
        f.app.preview(refs, [], f.key, "exception", origin)
    scan(f, SKILL_ASSESSMENT)
    with pytest.raises(Problem, match="Evidence changed"):
        f.app.preview(refs, [], f.key, "exception", origin)
    assert not f.calls


def test_edit_and_reopen_keep_custom_step_outside_active_queue(local):
    f = local
    conversation(f, "first")
    conversation(f, "second")
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    args = card["id"], card["version"]
    f.app.confirm_discovery(*args, "Initial")
    f.app.confirm_discovery(*args, "Edited", "Initial")
    with pytest.raises(Problem, match="Evidence changed"):
        f.app.confirm_discovery(*args, "Stale", "Initial")
    assert f.app.discoveries()[0]["action"] == "Edited"
    for resolved in (False, True):
        if resolved:
            legacy_resolution(f, *args)
        f.app.resolve_discovery(*args, False)
        (moved,) = f.app.discoveries()
        assert moved["bucket"] == "verify" and not moved["action"]
        assert moved["previous_action"] == "Edited"
        f.app.confirm_discovery(*args, moved["previous_action"])
    assert not f.calls


def test_editing_live_registration_preserves_automatic_check(local, tmp_path):
    f = local
    conversation(f, "first", "Register agent-kit in Obo.")
    conversation(f, "second", "Register agent-kit in Obo.")
    f.setup()
    card = scan_requirement(f, "Needs review", "source:agent-kit")
    assert card["registration_source"] == "agent-kit"
    f.app.confirm_discovery(card["id"], card["version"], "Add local folder.", card["action"])
    (edited,) = f.app.discoveries()
    assert edited["action"] == "Add local folder." and edited["registration_source"] == "agent-kit"
    folder = tmp_path / "agent-kit"
    folder.mkdir()
    (folder / "SKILL.md").write_bytes(f.path.read_bytes())
    f.app.register_directories([folder])
    assert f.app.discoveries()[0]["bucket"] == "resolved"


def test_inbox_register_source_opens_registration_for_the_missing_folder(local, tmp_path):
    import os

    from obo.desktop import document

    pw = pytest.importorskip("playwright.sync_api")
    f = local
    conversation(f, "one", "Register agent-kit in Obo.")
    conversation(f, "two", "Register agent-kit in Obo.")
    f.setup()
    scan_requirement(f, "Needs review", "source:agent-kit")
    folder = tmp_path / "agent-kit"
    folder.mkdir()
    (folder / "SKILL.md").write_bytes(f.path.read_bytes())
    bridge = Bridge(f.app, lambda *, multiple: [str(folder)] if multiple else None)
    with pw.sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = browser.new_page(viewport={"width": 940, "height": 660})
        page.set_default_timeout(3500)
        page.expose_function("invoke", bridge.invoke)
        page.set_content(document())
        page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                        dispatchEvent(new Event("pywebviewready"))}""")
        page.get_by_role("button", name="Register source", exact=True).click()
        dialog = page.get_by_role("dialog", name="Project settings")
        pw.expect(dialog.get_by_text("agent-kit", exact=True)).to_be_in_viewport()
        dialog.get_by_role("button", name="Add local folder").click()
        dialog.get_by_text("agent-kit is registered.", exact=True).wait_for()
        dialog.locator("summary").filter(has_text="agent-kit").click()
        dialog.get_by_text(str(folder), exact=True).first.wait_for()
        dialog.get_by_role("button", name="Close").click()
        page.get_by_text("Nothing needs your attention").wait_for()
        assert f.app.discoveries()[0]["bucket"] == "resolved" and not f.calls
        browser.close()


@pytest.fixture
def new_skill(local):
    f = local
    metrics_conversation(f)
    f.setup()
    scan(f, METRICS_ASSESSMENT)
    generate(f)
    (card,) = f.app.discoveries()
    return (
        f,
        (card["id"], card["version"], METRICS_DRAFT),
        f.project / ".agents/skills/evaluate-discovery",
    )


def test_install_draft_requires_preview_and_only_creates_the_project_skill(new_skill):
    f, args, folder = new_skill
    before = f.app.library_sources()
    index = f.git("ls-files", "--stage")
    bridge = Bridge(f.app, lambda: None)
    assert "error" in bridge.invoke("install_skill_draft", ["forged"])
    assert "error" in bridge.invoke("preview_skill_install", [*args[:2], METRICS_DRAFT + "extra"])
    assert "error" in bridge.invoke("preview_skill_install", [*args, "/other"])
    plan = f.app.preview_skill_install(*args)
    assert not folder.exists()
    assert plan["path"] == str(folder / "SKILL.md")
    f.app.install_skill_draft(plan["token"])
    assert [p.name for p in folder.iterdir()] == ["SKILL.md"]
    assert not folder.is_symlink() and (folder / "SKILL.md").read_bytes() == METRICS_DRAFT.encode()
    assert f.git("ls-files", "--stage") == index
    assert f.app.library_sources() == before and not f.calls
    assert f.app.discovery(args[0])["installed_draft"] == plan["path"]
    assert any(row["absolute"] == plan["path"] for row in f.app.deployments()["rows"])
    with pytest.raises(Problem, match="expired"):
        f.app.install_skill_draft(plan["token"])
    with pytest.raises(Problem, match="already occupies"):
        f.app.preview_skill_install(*args)
    (folder / "SKILL.md").write_text("Local changes")
    assert not f.app.discovery(args[0])["installed_draft"]
    with pytest.raises(Problem):
        f.app.preview_skill_install(*args)
    assert (folder / "SKILL.md").read_text() == "Local changes"


@pytest.mark.parametrize(
    "change", ["link", "file", "duplicate", "tracked", "parent", "draft", "resolved"]
)
def test_install_rechecks_destination_and_saved_draft(new_skill, tmp_path, change):
    f, args, folder = new_skill
    folder.parent.mkdir(parents=True)
    plan = f.app.preview_skill_install(*args)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    if change == "link":
        folder.symlink_to(elsewhere)
    elif change == "parent":
        folder.parent.rmdir()
        folder.parent.symlink_to(elsewhere)
    elif change == "file":
        folder.write_text("Do not overwrite")
    elif change == "duplicate":
        other = folder.parent / "other"
        other.mkdir()
        (other / "SKILL.md").write_text(METRICS_DRAFT)
    elif change == "tracked":
        folder.mkdir()
        file = folder / "SKILL.md"
        file.write_text("tracked")
        f.git("add", str(file))
        file.unlink()
        folder.rmdir()
    elif change == "draft":
        report = f.app.discovery(args[0])["draft"]
        report["skill_draft"] += "Changed"
        with f.app.db:
            f.app.db.execute("UPDATE discovery_drafts SET data=?", (json.dumps(report),))
    else:
        legacy_resolution(f, *args[:2])
        with pytest.raises(Problem, match="no longer current"):
            f.app.preview_skill_install(*args)
    with pytest.raises(Problem):
        f.app.install_skill_draft(plan["token"])
    assert not (folder / "SKILL.md").exists() and not list(elsewhere.iterdir())
    if change == "file":
        assert folder.read_text() == "Do not overwrite"


def test_interrupted_draft_install_can_be_retried(new_skill, monkeypatch):
    f, args, folder = new_skill
    plan = f.app.preview_skill_install(*args)

    def fail(*args, **kwargs):
        raise OSError("Interrupted")

    with monkeypatch.context() as patch:
        patch.setattr("obo.drafts.os.link", fail)
        with pytest.raises(OSError, match="Interrupted"):
            f.app.install_skill_draft(plan["token"])
    assert not folder.exists() and not list(folder.parent.iterdir())
    f.app.install_skill_draft(f.app.preview_skill_install(*args)["token"])
    assert (folder / "SKILL.md").read_text() == METRICS_DRAFT


def test_draft_recommendations():
    project = Path("/example/inventory")
    for draft, expected in [
        ("Follow the inventory release process.", "project"),
        ("Compare model performance across benchmarks.", "shared"),
        ("Use my preferred summary style.", "personal"),
    ]:
        assert drafts.recommend(project, {"skill_draft": draft})[0] == expected
    report = {
        "skill_draft": METRICS_DRAFT,
        "citations": ["a", "b"],
        "skill_destination": "shared",
        "destination_reason": "Use across teams.",
    }
    assert drafts.recommend(project, drafts.validate(report, ["a", "b"])) == (
        "shared",
        "Use across teams.",
    )
    for invalid in [
        {**report, "skill_destination": "/tmp"},
        {**report, "skill_draft": ""},
        {**report, "citations": ["a"]},
        {**report, "skill_draft": METRICS_DRAFT.replace("evaluate-discovery", "../invalid")},
        {**report, "destination_reason": ""},
    ]:
        with pytest.raises(Problem):
            drafts.validate(invalid, ["a", "b"])


def test_personal_draft_uses_home_only(new_skill, monkeypatch, tmp_path):
    f, args, folder = new_skill
    home = tmp_path / "personal"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    plan = f.app.preview_skill_install(*args, "personal")
    other = tmp_path / "other"
    other.mkdir()
    (home / ".agents").symlink_to(other)
    with pytest.raises(Problem):
        f.app.install_skill_draft(plan["token"])
    assert not list(other.iterdir())
    (home / ".agents").unlink()
    f.app.install_skill_draft(f.app.preview_skill_install(*args, "personal")["token"])
    path = home / ".agents/skills/evaluate-discovery/SKILL.md"
    assert path.read_text() == METRICS_DRAFT and not folder.exists()
    assert f.app.discovery(args[0])["installed_draft"] == str(path)
    with pytest.raises(Problem):
        f.app.preview_skill_commit(*args, "personal", "")


def test_shared_draft_requires_available_registered_library(new_skill, tmp_path):
    f, args, folder = new_skill
    other = tmp_path / "team"
    (other / "release").mkdir(parents=True)
    (other / "release/SKILL.md").write_bytes(f.path.read_bytes())
    with pytest.raises(Problem):
        f.app.preview_skill_install(*args, "shared", str(other))
    (key,) = f.app.register_directories([other])
    options = f.app.discovery(args[0])["destinations"]
    assert len([item for item in options["choices"] if item["scope"] == "shared"]) == 2
    plan = f.app.preview_skill_install(*args, "shared", key)
    other.rename(tmp_path / "moved")
    other.mkdir()
    with pytest.raises(Problem):
        f.app.install_skill_draft(plan["token"])
    assert not list(other.iterdir()) and not folder.exists()
    other.rmdir()
    (tmp_path / "moved").rename(other)
    f.app.install_skill_draft(f.app.preview_skill_install(*args, "shared", key)["token"])
    assert (other / "evaluate-discovery/SKILL.md").read_text() == METRICS_DRAFT
    assert not folder.exists()


@pytest.mark.parametrize("push", [False, True])
def test_draft_git_publishes_only_reviewed_file(new_skill, tmp_path, push):
    f, args, folder = new_skill
    f.git("config", "user.email", "test@example.invalid")
    f.git("config", "user.name", "Test")
    remote = tmp_path / "upstream.git"
    f.git("init", "-q", "--bare", str(remote))
    f.git("remote", "add", "origin", str(remote))
    f.git("push", "-qu", "origin", "HEAD")
    head = f.git("rev-parse", "HEAD")
    f.path.write_text("staged change")
    f.git("add", str(f.path))
    f.path.write_text("unstaged change")
    before = f.git("diff", "--cached")
    working = f.git("diff")
    library = next(
        c["library"]
        for c in f.app.discovery(args[0])["destinations"]["choices"]
        if c["scope"] == "shared"
    )
    target = ("shared", library) if push else ("project", "")
    plan = f.app.preview_skill_install(*args, *target)
    f.app.install_skill_draft(plan["token"])
    review = f.app.preview_skill_commit(*args, *target)
    assert review["url"] == str(remote)
    assert f.git("rev-parse", "HEAD") == head
    assert f.app.commit_skill_draft(review["token"], push) == (
        "Committed and pushed." if push else "Committed locally."
    )
    with pytest.raises(Problem, match="expired"):
        f.app.commit_skill_draft(review["token"], push)
    assert f.git("diff", "--cached") == before and f.git("diff") == working
    assert f.git("diff", "--name-only", "HEAD^", "HEAD").decode().strip() == review["path"]
    assert f.git("show", "HEAD:" + review["path"]) == METRICS_DRAFT.encode()
    assert f.git("--git-dir", str(remote), "rev-parse", "refs/heads/" + review["branchToPush"]) == (
        f.git("rev-parse", "HEAD") if push else head
    )
    assert folder.exists() != push
    (card,) = f.app.discoveries()
    assert card["bucket"] == ("resolved" if push else "followup")
    fix = card["fix"]
    assert bool(fix.get("auto_resolved")) == push
    assert fix["pushed"] == push and fix["action"] == ("Pushed" if push else "Committed")
    assert fix["repository"] == str(f.project) and fix["branch"] == review["branch"]
    assert fix["commit"] == git(f.project, "rev-parse", "HEAD")
    assert fix["path"] == plan["path"] and fix["created"]
    assert len(f.app.discovery(args[0])["fixes"]) == 2
    with pytest.raises(Problem, match="no longer current" if push else "tracked"):
        f.app.preview_skill_commit(*args, *target)


def test_draft_git_rechecks_file_and_branch(new_skill):
    f, args, folder = new_skill
    f.app.install_skill_draft(f.app.preview_skill_install(*args)["token"])
    head = f.git("rev-parse", "HEAD")
    for change in ("push", "branch", "content"):
        review = f.app.preview_skill_commit(*args, "project", "")
        assert not review["url"]
        if change == "branch":
            f.git("switch", "-qc", "other")
        elif change == "content":
            (folder / "SKILL.md").write_text("Changed")
        with pytest.raises(Problem):
            f.app.commit_skill_draft(review["token"], change == "push")
        assert f.git("rev-parse", "HEAD") == head


def test_recommended_draft_without_a_library_in_window(local, tmp_path, monkeypatch):
    import os

    from obo.desktop import document

    pw = pytest.importorskip("playwright.sync_api")
    f = local
    home = tmp_path / "account"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    metrics_conversation(f)
    f.setup()
    key = f.app.db.execute("SELECT id FROM libraries").fetchone()[0]
    f.app.unregister_library(key)
    reason = "Teams can reuse the same review process across projects."
    scan(f, METRICS_ASSESSMENT)
    generate(f, "shared", reason)
    bridge = Bridge(f.app, lambda: None)
    with pw.sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = browser.new_page(viewport={"width": 940, "height": 660})
        page.set_default_timeout(4000)
        page.expose_function("invoke", bridge.invoke)
        page.set_content(document())
        page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                        dispatchEvent(new Event("pywebviewready"))}""")
        page.get_by_role("button", name="Problems encountered").click()
        page.get_by_role("button", name="Review and install").click()
        dialog = page.get_by_role("dialog", name="Review draft")
        dialog.get_by_text(reason).wait_for()
        assert dialog.get_by_role("radio", name="Shared library").is_checked()
        install = dialog.get_by_role("button", name="Install skill")
        assert install.is_disabled()
        dialog.get_by_role("button", name="Register a library").wait_for()
        dialog.get_by_role("radio", name="Personal").check()
        install.click()
        dialog.get_by_text("Installed for your account", exact=True).wait_for()
        assert not dialog.get_by_role("button", name="Review Git changes").count()
        assert (home / ".agents/skills/evaluate-discovery/SKILL.md").read_text() == METRICS_DRAFT
        assert not (f.project / ".agents").exists() and not f.calls
        dialog.get_by_role("radio", name="Shared library").check()
        dialog.get_by_role("button", name="Register a library").click()
        page.get_by_role("heading", name="Registered skill sources").wait_for()
        browser.close()


def test_recommended_destination_wins_over_existing_project_copy(local, tmp_path):
    import os

    from obo.desktop import document

    pw = pytest.importorskip("playwright.sync_api")
    f = local
    metrics_conversation(f)
    f.setup()
    shared = tmp_path / "team"
    for folder in (f.project / ".agents/skills", shared):
        path = folder / "evaluate-discovery/SKILL.md"
        path.parent.mkdir(parents=True)
        path.write_text(METRICS_DRAFT)
    (library,) = f.app.register_directories([shared])
    scan(f, METRICS_ASSESSMENT)
    generate(f, "shared", "Use this workflow across projects.")
    bridge = Bridge(f.app, lambda: None)
    with pw.sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = browser.new_page(viewport={"width": 940, "height": 660})
        page.set_default_timeout(4000)
        page.expose_function("invoke", bridge.invoke)
        page.set_content(document())
        page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                        dispatchEvent(new Event("pywebviewready"))}""")
        page.get_by_role("button", name="Discovery options").click()
        page.get_by_role("button", name="Verification queue", exact=True).click()
        view = page.get_by_role("button", name="View installed skill")
        view.click()
        dialog = page.get_by_role("dialog", name="Review draft")
        selected = dialog.locator("label.chosen")
        selected.get_by_text("Recommended", exact=True).wait_for()
        assert selected.get_by_role("radio", name="Shared library").is_checked()
        assert dialog.get_by_role("combobox", name="Shared skill library").input_value() == library
        dialog.get_by_text(str(shared / "evaluate-discovery/SKILL.md"), exact=True).wait_for()
        dialog.get_by_role("radio", name="Project").check()
        assert selected.get_by_role("radio", name="Project").is_checked()
        dialog.get_by_role("button", name="Close for now").click()
        view.click()
        assert selected.get_by_role("radio", name="Shared library").is_checked()
        browser.close()


@pytest.fixture
def draft_library(new_skill, tmp_path):
    f, args, folder = new_skill
    f.app.install_skill_draft(f.app.preview_skill_install(*args)["token"])
    root = tmp_path / "team"
    git(tmp_path, "clone", "-q", str(f.project), str(root))
    git(root, "config", "user.name", "Test")
    git(root, "config", "user.email", "test@example.invalid")
    remote = tmp_path / "team.git"
    git(tmp_path, "init", "--bare", "-q", str(remote))
    git(root, "remote", "set-url", "origin", str(remote))
    git(root, "push", "-qu", "origin", "HEAD")
    key = f.app.register_library(root)
    return f, (*args, "shared", key), folder / "SKILL.md", root, remote


def test_publish_existing_shared_copy_after_legacy_resolution(draft_library):
    f, args, project_copy, root, remote = draft_library
    legacy_resolution(f, *args[:2])
    shared = root / "skills/evaluate-discovery/SKILL.md"
    shared.parent.mkdir()
    shared.write_text(METRICS_DRAFT)
    (card,) = f.app.discoveries()
    assert card["bucket"] == "followup"
    plan = f.app.preview_skill_commit(*args, "installed")
    assert plan["path"] == str(shared.relative_to(root))
    assert f.app.commit_skill_draft(plan["token"], True) == "Committed and pushed."
    assert git(remote, "show", "HEAD:" + plan["path"]) == METRICS_DRAFT.strip()
    assert project_copy.read_text() == METRICS_DRAFT
    assert f.app.discoveries()[0]["bucket"] == "resolved"
    with pytest.raises(Problem, match="no longer current"):
        f.app.preview_skill_commit(*args, "installed")


def library_skill(root):
    path = root / "skills/evaluate-discovery/SKILL.md"
    path.parent.mkdir()
    path.write_text(
        "---\nname: evaluate-discovery\ndescription: Existing team trigger.\n---\n\nKeep these team instructions.\n"
    )
    git(root, "add", str(path))
    git(root, "commit", "-qm", "Existing skill")
    git(root, "push", "-q", "origin", "HEAD")
    return path


@pytest.mark.parametrize("operation", ["add", "merge"])
def test_share_draft_directly_in_registered_git_library(draft_library, operation):
    f, args, local, root, remote = draft_library
    path = root / "skills/evaluate-discovery/SKILL.md"
    before = library_skill(root).read_text() if operation == "merge" else ""
    unrelated = root / "skills/release/SKILL.md"
    unrelated.write_text("staged")
    git(root, "add", str(unrelated))
    unrelated.write_text("unstaged")
    index = git(root, "diff", "--cached")
    project_head = f.git("rev-parse", "HEAD")
    review = f.app.preview_skill_commit(*args, operation)
    assert review["root"] == str(root) and review["url"] == str(remote)
    assert "+# Evaluate a discovery change" in review["diff"]
    assert path.exists() == bool(before)
    if before:
        assert path.read_text() == before and "+description:" not in review["diff"]
    assert f.app.commit_skill_draft(review["token"], True) == "Committed and pushed."
    assert f.git("rev-parse", "HEAD") == project_head and local.read_text() == METRICS_DRAFT
    assert git(root, "diff", "--cached") == index and unrelated.read_text() == "unstaged"
    assert git(root, "diff", "--name-only", "HEAD^", "HEAD") == review["path"]
    assert (
        git(remote, "show", review["branchToPush"] + ":" + review["path"])
        == path.read_text().strip()
    )
    assert path.read_text().startswith(before) and path.read_text().count("description:") == 1
    assert path.read_text().count("# Evaluate a discovery change") == 1
    target = next(
        c for c in f.app.discovery(args[0])["destinations"]["choices"] if c["library"] == args[-1]
    )
    assert target["installed"] and target["tracked"] and not target["merge"]
    (card,) = f.app.discoveries()
    assert card["bucket"] == "resolved" and card["fix"]["auto_resolved"]
    assert card["fix"]["outcome"] == "untested"
    assert not card["fix"]["commit_url"]
    f.app.resolve_discovery(card["id"], card["version"], False)
    assert f.app.discoveries()[0]["bucket"] == "followup"
    with pytest.raises(Problem):
        f.app.preview_skill_commit(*args, "merge")


@pytest.mark.parametrize(
    "change", ["worktree", "staged", "branch", "library", "ignored", "occupied"]
)
def test_draft_library_commit_rechecks_destination(draft_library, change):
    f, args, local, root, remote = draft_library
    path = root / "skills/evaluate-discovery/SKILL.md"
    if change == "ignored":
        (root / ".git/info/exclude").write_text("skills/evaluate-discovery/\n")
        with pytest.raises(Problem, match="ignores"):
            f.app.preview_skill_commit(*args, "add")
        return
    if change == "occupied":
        review = f.app.preview_skill_commit(*args, "add")
        path.parent.mkdir()
        path.write_text("occupied")
    else:
        path = library_skill(root)
        review = f.app.preview_skill_commit(*args, "merge")
    head = git(root, "rev-parse", "HEAD")
    if change == "worktree":
        path.write_text(path.read_text() + "Local edit")
    elif change == "staged":
        original = path.read_text()
        path.write_text(original + "Staged")
        git(root, "add", str(path))
        path.write_text(original)
    elif change == "branch":
        git(root, "switch", "-qc", "other")
    elif change == "library":
        f.app.unregister_library(args[-1])
    before = path.read_text()
    with pytest.raises(Problem):
        f.app.commit_skill_draft(review["token"], True)
    assert git(root, "rev-parse", "HEAD") == head and path.read_text() == before
    assert git(remote, "rev-parse", review["branchToPush"]) == head
    assert local.read_text() == METRICS_DRAFT


@pytest.mark.parametrize("ssh,retry", [(False, False), (True, False), (True, True)])
def test_review_draft_merge_and_push_in_window(draft_library, monkeypatch, ssh, retry):
    import os

    from obo.desktop import document

    pw = pytest.importorskip("playwright.sync_api")
    f, args, local, root, remote = draft_library
    path = library_skill(root)
    before = path.read_text()
    opened = []
    monkeypatch.setattr("obo.desktop.open_uri", opened.append)
    url = "https://github.com/team/skills.git"
    if ssh:
        from obo import skills

        git(root, "remote", "set-url", "origin", url)
        original = skills.git

        def local_transport(repo, *args, **options):
            if options.get("protocols"):
                rewrite = "url.git@github.com:team/skills.git.insteadOf=" + url
                if retry and rewrite not in args:
                    if "push" in args:
                        raise Problem("Git could not sign in.")
                    args = ("-c", rewrite, *args)
                assert rewrite in args and repo == root
                args = tuple(
                    f"url.{remote}.insteadOf={url}" if arg == rewrite else arg for arg in args
                )
                options["protocols"] = "file"
            return original(repo, *args, **options)

        monkeypatch.setattr(skills, "git", local_transport)
    bridge = Bridge(f.app, lambda: None)
    with pw.sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = browser.new_page(viewport={"width": 940, "height": 660})
        page.set_default_timeout(4000)
        page.expose_function("invoke", bridge.invoke)
        page.set_content(document())
        page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                        dispatchEvent(new Event("pywebviewready"))}""")
        page.get_by_role("button", name="Discovery options").click()
        page.get_by_role("button", name="Verification queue", exact=True).click()
        page.get_by_role("button", name="View installed skill").click()
        dialog = page.get_by_role("dialog", name="Review draft")
        dialog.get_by_role("button", name="Share in Git library").click()
        chooser = dialog.get_by_role("combobox", name="Shared skill library")
        assert chooser.input_value() == ""
        chooser.select_option(args[-1])
        dialog.get_by_role("button", name="Review merge").click()
        dialog.get_by_text("Merge into the library skill", exact=True).wait_for()
        if ssh and not retry:
            dialog.get_by_role("checkbox", name="Use SSH for this push").check()
            assert "git@github.com:team/skills.git" in dialog.inner_text()
        else:
            assert (url if retry else str(remote)) in dialog.inner_text()
        assert dialog.locator("details pre").text_content() == before
        assert "Keep these team instructions." in dialog.locator(".diff").inner_text()
        assert "+# Evaluate a discovery change" in dialog.locator(".diff").inner_text()
        assert path.read_text() == before
        if directory := os.getenv("OBO_TEST_CAPTURE", ""):
            page.screenshot(path=Path(directory) / "draft-merge.png")
        diff = dialog.get_by_role("region", name="File comparison")
        assert (
            diff.get_by_role("button", name="Side by side").get_attribute("aria-pressed") == "true"
        )
        diff.get_by_role("button", name="Full file").click()
        assert "Existing team trigger" in diff.inner_text()
        diff.get_by_role("button", name="Unified diff").click()
        assert diff.locator(".inlineDiff").is_visible()
        diff.get_by_role("button", name="Find in diff").click()
        field = diff.get_by_role("searchbox")
        field.fill("Metrics → Performance")
        assert diff.locator("mark").inner_text() == "Metrics → Performance"
        field.press("Escape")
        diff.get_by_role("button", name="Side by side").click()
        diff.get_by_role("button", name="Expand diff").click()
        expanded = page.get_by_role("dialog", name="Expanded comparison")
        expanded.get_by_role("button", name="Exit expanded diff").click()
        dialog.get_by_text("Choose additions", exact=False).click()
        part = dialog.get_by_role("checkbox", name="Include addition 2")
        part.uncheck()
        pw.expect(diff).not_to_contain_text("State the decision and baseline")
        dialog.get_by_role("button", name="Undo selection").click()
        pw.expect(diff).to_contain_text("State the decision and baseline")
        dialog.get_by_role("button", name="Redo selection").click()
        pw.expect(diff).not_to_contain_text("State the decision and baseline")
        if ssh:
            dialog.get_by_role("button", name="Undo selection").click()
            pw.expect(diff).to_contain_text("State the decision and baseline")
        assert path.read_text() == before
        dialog.get_by_role("button", name="Commit and push").click()
        if retry:
            dialog.get_by_role("button", name="Retry push").wait_for()
            sha = git(root, "rev-parse", "HEAD")
            assert git(remote, "rev-parse", "HEAD") != sha
            dialog.get_by_role("button", name="Close for now").click()
            page.locator(".publishNext").get_by_role("button", name="Retry push").click()
            dialog.get_by_text("Push existing commit " + sha[:8]).wait_for()
            assert dialog.get_by_role("checkbox", name="Use SSH for this push").is_checked()
            assert not dialog.get_by_role("button", name="Commit and push").count()
            dialog.get_by_role("button", name="Push with SSH").click()
            dialog.get_by_text("Pushed existing commit.").wait_for()
            assert git(root, "rev-parse", "HEAD") == git(remote, "rev-parse", "HEAD") == sha
            from obo.common import digest

            assert f.app.setting("push_ssh:" + digest(url), False) is True
        else:
            dialog.get_by_text("Committed and pushed.").wait_for()
        if ssh:
            dialog.get_by_text("Resolved automatically", exact=False).wait_for()
            link = "https://github.com/team/skills/commit/" + git(root, "rev-parse", "HEAD")
            assert dialog.get_by_role("link").get_attribute("href") == link
            dialog.get_by_role("link").click()
            assert git(root, "remote", "get-url", "origin") == url
            assert f.app.discoveries()[0]["bucket"] == "resolved"
            dialog.get_by_role("button", name="Close" if retry else "Done", exact=True).click()
            page.get_by_text("The reviewed change matches", exact=False).first.wait_for()
            assert not page.get_by_role("button", name="Verification queue", exact=True).count()
            assert page.get_by_role("link").first.get_attribute("href") == link
            assert opened == [link]
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / "published.png")
        else:
            dialog.get_by_text("Only selected additions", exact=False).wait_for()
            assert f.app.discoveries()[0]["bucket"] == "followup"
        assert ("State the decision and baseline" in path.read_text()) == ssh
        assert "Metrics → Performance" in path.read_text()
        assert (
            git(remote, "show", "HEAD:skills/evaluate-discovery/SKILL.md")
            == path.read_text().strip()
        )
        assert local.read_text() == METRICS_DRAFT and path.read_text().startswith(before)
        assert not dialog.get_by_role("button", name="Review merge").count()
        browser.close()


@pytest.mark.parametrize("change", ["branch", "another_commit", "file", "remote", "dismissed"])
def test_retry_push_rechecks_review_and_checkout(draft_library, change):
    f, args, _, root, remote = draft_library
    review = f.app.preview_skill_commit(*args, "add")
    assert f.app.commit_skill_draft(review["token"], False) == "Committed locally."
    pending = f.app.preview_skill_commit(*args, "push")
    assert pending["commit"] == git(root, "rev-parse", "HEAD")
    tip = git(remote, "rev-parse", "HEAD")
    if change == "branch":
        git(root, "switch", "-qc", "other")
    elif change == "another_commit":
        git(root, "commit", "--allow-empty", "-qm", "Unrelated change")
    elif change == "file":
        (root / review["path"]).write_text("Changed")
    elif change == "remote":
        git(root, "remote", "set-url", "origin", str(root.parent / "other.git"))
    else:
        f.app.dismiss_discovery(args[0], True)
    with pytest.raises(Problem):
        f.app.commit_skill_draft(pending["token"], True)
    assert git(remote, "rev-parse", "HEAD") == tip


def test_failed_push_and_later_publication(draft_library, monkeypatch):
    import subprocess

    f, args, _, root, remote = draft_library
    review = f.app.preview_skill_commit(*args, "add")
    run = subprocess.run

    def refuse_push(command, **options):
        if "push" in command:
            return subprocess.CompletedProcess(
                command,
                128,
                b"",
                b"fatal: could not read Username for 'https://secret@example.org': terminal prompts disabled",
            )
        return run(command, **options)

    with monkeypatch.context() as patch:
        patch.setattr(subprocess, "run", refuse_push)
        message = f.app.commit_skill_draft(review["token"], True)
    assert "could not sign in" in message and "secret" not in message
    (pending,) = f.app.discoveries()
    assert pending["bucket"] == "followup"
    assert not pending["fix"]["published"] and not pending["fix"]["commit_url"]
    assert "secret" not in str(pending)
    commit = git(root, "rev-parse", "HEAD")
    f.app.close()
    git(root, "push", "-q", "origin", "HEAD")
    f.app = App(f.home, f.fake)
    assert discovery.decision(f.app.db, f.app.config, pending["id"])["resolved"]
    (published,) = f.app.discoveries()
    assert published["bucket"] == "resolved" and published["fix"]["published"]
    assert published["fix"]["commit"] == commit
    assert published["fix"]["id"] == pending["fix"]["id"]
    # An unrelated later commit preserves the verified file. A remote edit invalidates it.
    other = root.parent / "second-clone"
    git(root.parent, "clone", "-q", str(remote), str(other))
    git(other, "commit", "-qm", "Unrelated update", "--allow-empty")
    git(other, "push", "-q", "origin", "HEAD")
    git(root, "fetch", "-q", "origin")
    assert f.app.discoveries()[0]["bucket"] == "resolved"
    (other / review["path"]).write_text("Changed after publication")
    git(other, "commit", "-qam", "Change skill")
    git(other, "push", "-q", "origin", "HEAD")
    git(root, "fetch", "-q", "origin")
    assert f.app.discoveries()[0]["bucket"] == "verify"


def test_gitlab_confirmation_and_link_for_existing_commit(new_skill, tmp_path, monkeypatch):
    from obo import publish

    f, args, _ = new_skill
    path = f.skills / "evaluate-discovery/SKILL.md"
    path.parent.mkdir()
    path.write_text(METRICS_DRAFT)
    git(f.project, "add", str(path))
    git(f.project, "commit", "-qm", "Add skill")
    remote = tmp_path / "team.git"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    git(f.project, "remote", "add", "origin", str(remote))
    git(f.project, "push", "-qu", "origin", "HEAD")
    url = "https://gitlab.com/team/subgroup/skills.git"
    git(f.project, "remote", "set-url", "origin", url)
    assert publish.ssh_url(url) == "git@gitlab.com:team/subgroup/skills.git"
    assert not publish.ssh_url("https://github.com.example.org/team/skills.git")
    (card,) = f.app.discoveries()
    assert card["bucket"] == "resolved"
    fix = card["fix"]
    assert fix["commit_url"] == "https://gitlab.com/team/subgroup/skills/-/commit/" + git(
        f.project, "rev-parse", "HEAD"
    )
    opened = []
    monkeypatch.setattr("obo.desktop.open_uri", opened.append)
    bridge = Bridge(f.app, lambda: None)
    assert "error" in bridge.invoke("open_fix_commit", [args[0], "https://example.org"])
    bridge.invoke("open_fix_commit", [args[0], fix["id"]])
    assert opened == [fix["commit_url"]]
    git(f.project, "remote", "set-url", "origin", "https://gitlab.com/other/team")
    assert f.app.discoveries()[0]["bucket"] == "verify"


def test_merge_selection_bound_to_review_and_draft(draft_library):
    f, args, _, root, _ = draft_library
    path = library_skill(root)
    original = path.read_bytes()
    first = f.app.preview_skill_commit(*args, "merge")
    assert len(first["sections"]) == 4
    for indices in ([-1], [5], [1, 1], [True], "invalid", [0, 1, 2, 3]):
        with pytest.raises(Problem):
            f.app.revise_skill_merge(first["token"], indices)
    revised = f.app.revise_skill_merge(first["token"], [1])
    assert revised["token"] != first["token"] and "State the decision" not in revised["diff"]
    with pytest.raises(Problem, match="expired"):
        f.app.revise_skill_merge(first["token"], [])
    assert path.read_bytes() == original
    path.write_text(path.read_text() + "edited")
    with pytest.raises(Problem):
        f.app.commit_skill_draft(revised["token"], False)
    assert path.read_bytes() == original + b"edited"


def test_partial_draft_merge_keeps_fences_and_skips_identical_paragraphs():
    original = "---\nname: evaluate-discovery\ndescription: Existing.\n---\n\n# Evaluate a discovery change\n"
    sections = drafts.additions(original, METRICS_DRAFT)
    assert len(sections) == 3
    partial = drafts.combine(original, METRICS_DRAFT, [0])
    assert drafts.additions(partial, METRICS_DRAFT) == sections[:1]
    sample = original + "\n~~~sh\ncmd1\n\ncmd2\n~~~\n"
    assert len(drafts.additions(original, sample)) == 1


def test_verified_installation_requires_live_evidence_and_a_result(new_skill):
    f, args, folder = new_skill
    key, version, text = args
    with pytest.raises(Problem, match="verification"):
        f.app.resolve_discovery(key, version, True)
    f.app.confirm_discovery(key, version, "Install the evaluation workflow")
    assert f.app.discoveries()[0]["bucket"] == "inbox"
    plan = f.app.preview_skill_install(*args)
    assert f.app.discoveries()[0]["bucket"] == "inbox"
    f.app.install_skill_draft(plan["token"])
    (card,) = f.app.discoveries()
    assert card["bucket"] == "followup" and card["action"] is None
    fix = card["fix"]
    assert fix["path"] == plan["path"] and fix["action"] == "Installed"
    with pytest.raises(Problem, match="observation"):
        f.app.verify_discovery_fix(key, fix["id"], "worked", "  ")
    with pytest.raises(Problem):
        f.app.verify_discovery_fix(key, "forged", "worked", "Tried it.")
    with pytest.raises(Problem):
        f.app.resolve_discovery(key, version, True)
    f.app.verify_discovery_fix(key, fix["id"], "inconclusive", "Need more cases.")
    assert f.app.discoveries()[0]["bucket"] == "followup"
    f.app.verify_discovery_fix(key, fix["id"], "worked", "Checked the comparison in a new session.")
    assert f.app.discoveries()[0]["bucket"] == "resolved"
    f.app.close()
    f.app = App(f.home, f.fake)
    f.app.refresh(True)
    assert f.app.discoveries()[0]["bucket"] == "resolved"
    file = folder / "SKILL.md"
    file.write_text(text + "Different instructions")
    with pytest.raises(Problem, match="changed"):
        f.app.verify_discovery_fix(key, fix["id"], "worked", "Used an old file.")
    assert f.app.discoveries()[0]["bucket"] == "verify"
    file.write_text(text)
    (current,) = f.app.discoveries()
    assert current["bucket"] == "followup" and current["fix"]["id"] != fix["id"]
    f.app.verify_discovery_fix(
        key, current["fix"]["id"], "recurred", "The next run skipped the benchmark."
    )
    assert f.app.discoveries()[0]["bucket"] == "verify"
    f.app.resolve_discovery(key, version, False)
    assert f.app.discoveries()[0]["bucket"] == "followup"
    f.app.delete("DELETE")
    assert not f.app.db.execute("SELECT * FROM discovery_fixes").fetchall()
    assert not f.calls


def test_existing_git_draft_detected_only_by_reviewed_contents(new_skill):
    f, args, _ = new_skill
    file = f.skills / "evaluate-discovery/SKILL.md"
    file.parent.mkdir()
    file.write_text(METRICS_DRAFT.replace("baseline", "unrelated"))
    assert f.app.discoveries()[0]["bucket"] == "verify"
    file.write_text(METRICS_DRAFT)
    git(f.project, "add", str(file))
    git(f.project, "commit", "-qm", "Publish evaluation workflow")
    (card,) = f.app.discoveries()
    assert card["bucket"] == "followup"
    fix = card["fix"]
    assert fix["commit"] == git(f.project, "rev-parse", "HEAD")
    assert fix["path"] == str(file) and fix["scope"] == "shared"
    assert fix["action"] == "Detected in Git" and not fix.get("pushed")
    assert len(f.app.discovery(args[0])["fixes"]) == 1
    file.write_text("unrelated")
    with pytest.raises(Problem, match="changed"):
        f.app.verify_discovery_fix(args[0], fix["id"], "worked", "Tried it.")
    assert f.app.discoveries()[0]["bucket"] == "verify"


def test_verified_patch_detected_outside_obo_and_rechecked(local):
    f = local
    for name in ("one", "two"):
        conversation(f, name)
    f.setup()
    scan(f, SKILL_ASSESSMENT)
    (card,) = f.app.discoveries()
    key = card["id"]
    detail = f.app.discovery(key)
    refs = [e["correction"]["ref"] for e in detail["examples"]]
    origin = {"id": key, "version": card["version"], "sha256": f.app.skill(f.key)["sha256"]}
    rid = f.app.analyse(f.app.preview(refs, [], f.key, "standing", origin)["token"])
    review = f.app.get(rid)
    assert review["status"] == "proposed" and f.app.discoveries()[0]["bucket"] == "verify"
    f.path.write_text(review["after"] + "another change")
    assert f.app.discoveries()[0]["bucket"] == "verify"
    f.path.write_text(review["after"])
    (current,) = f.app.discoveries()
    assert current["bucket"] == "followup" and current["fix"]["external"]
    assert f.app.get(rid)["status"] == "proposed"
    f.app.verify_discovery_fix(key, current["fix"]["id"], "worked", "Test produced CycloneDX.")
    assert f.app.discoveries()[0]["bucket"] == "resolved"
    later_follow_up(f, "again", "The new build still runs pip instead of uv.")
    f.app.refresh()

    def recurrent(_, data):
        result = package_pattern(data, SKILL_ASSESSMENT)
        result["patterns"][0]["recurrence"] = {
            e["id"]: e["follow_up"] for e in json.loads(data["messages"][1]["content"])["exchanges"]
        }
        return result

    f.app.sender = recurrent
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    assert f.app.discoveries()[0]["bucket"] == "verify"
    with pytest.raises(Problem, match="changed"):
        f.app.verify_discovery_fix(key, current["fix"]["id"], "worked", "An old test.")


def test_git_tab_shares_installed_draft_and_tracks_push(draft_library):
    import os

    from obo.desktop import document

    pw = pytest.importorskip("playwright.sync_api")
    f, args, local, root, remote = draft_library
    path = library_skill(root)
    bridge = Bridge(f.app, lambda: None)
    with pw.sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = browser.new_page(viewport={"width": 1024, "height": 720})
        page.set_default_timeout(5000)
        page.expose_function("invoke", bridge.invoke)
        page.set_content(document())
        page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                        dispatchEvent(new Event("pywebviewready"))}""")

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        click("More")
        click("Git")
        click("Review changes")
        dialog = page.get_by_role("dialog", name="Review draft")
        dialog.get_by_text("Commit one new file").wait_for()
        dialog.get_by_role("button", name="Close", exact=True).click()
        page.get_by_role("combobox", name="Git library").select_option(args[-1])
        click("Review changes or merge")
        dialog.get_by_text("Merge into the library skill").wait_for()
        dialog.get_by_role("button", name="Commit skill").click()
        dialog.get_by_role("button", name="Close for now").click()
        page.locator(".gitFile").get_by_role("button", name="Review push").click()
        dialog.get_by_role("button", name="Push commit").click()
        dialog.get_by_text("Pushed existing commit.").wait_for()
        assert git(remote, "rev-parse", "HEAD") == git(root, "rev-parse", "HEAD")
        assert "Keep these team instructions" in path.read_text()
        assert local.read_text() == METRICS_DRAFT
        assert f.app.discoveries()[0]["bucket"] == "resolved"
        browser.close()


def test_verification_monitor_observes_push_and_reopens_drift(draft_library):
    import os

    from obo.desktop import document

    pw = pytest.importorskip("playwright.sync_api")
    f, args, _, root, remote = draft_library
    plan = f.app.preview_skill_commit(*args, "add")
    f.app.commit_skill_draft(plan["token"], False)
    bridge = Bridge(f.app, lambda: None)
    with pw.sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = browser.new_page(viewport={"width": 940, "height": 660})
        page.set_default_timeout(5000)
        page.clock.install()
        page.expose_function("invoke", bridge.invoke)
        page.set_content(document())
        page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                        dispatchEvent(new Event("pywebviewready"))}""")

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        queue = page.get_by_role("button", name="Verification queue", exact=True)
        page.get_by_role("button", name="Suggested Improvements", exact=True).wait_for()
        assert not queue.count()
        assert not page.get_by_role("button", name="Resolved", exact=True).count()
        click("Metrics")
        queue_count = page.locator("dt", has=queue).locator("..").locator("dd")
        pw.expect(queue_count).to_have_text("1")
        queue.click()
        page.get_by_text("Automatic verification", exact=True).wait_for()
        page.get_by_role("button", name="Review push", exact=True).wait_for()
        page.clock.fast_forward(61000)
        assert git(root, "rev-parse", "HEAD") != git(remote, "rev-parse", "HEAD")
        if directory := os.getenv("OBO_TEST_CAPTURE", ""):
            page.screenshot(path=Path(directory) / "monitor.png")
        click("Metrics")
        pw.expect(queue_count).to_have_text("1")
        git(root, "push", "-q", "origin", "HEAD")
        page.clock.fast_forward(61000)
        # Inspect persisted decisions without invoking another reconciliation.
        for _ in range(50):
            decision = discovery.decision(f.app.db, f.app.config, args[0])
            if decision and decision["resolved"]:
                break
            page.wait_for_timeout(50)
        assert decision and decision["resolved"]
        pw.expect(queue_count).to_have_text("0")
        resolved = page.get_by_role("button", name="Resolved", exact=True)
        pw.expect(page.locator("dt", has=resolved).locator("..").locator("dd")).to_have_text("1")
        resolved.click()
        page.get_by_role("button", name="Reopen").wait_for()
        click("Discovery options")
        queue.click()
        page.get_by_text("Verification queue clear").wait_for()
        (root / plan["path"]).write_text("Different content")
        page.clock.fast_forward(61000)
        pw.expect(
            page.get_by_role("button", name="Problems encountered", exact=True)
        ).to_contain_text("1")
        click("Problems encountered")
        page.get_by_text("The recorded fix changed", exact=False).first.wait_for()
        assert not f.calls
        browser.close()

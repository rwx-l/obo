import shutil

import pytest

from obo import guidance
from obo.common import Problem


def test_review_templates_keep_trust_rules_intact_and_gate_optional_sections():
    for job in ("file-review", "workflow-review", "skill-review"):
        name = f"system-prompts/{job}.md"
        base = guidance.text(name)
        assert "untrusted evidence" in base
        assert "When possible_routes" not in base
        assert "If inbox_step" not in base
        assert guidance.compose(name, {"possible_routes": [], "evidence": "inbox_step"}) == base
        both = guidance.compose(name, {"possible_routes": [{"a": 1}], "inbox_step": "private"})
        assert ("When possible_routes" in both) == (job != "skill-review")
        assert both.startswith("If inbox_step") == (job != "workflow-review")
        assert "private" not in both
        if job != "skill-review":
            assert both.index("untrusted evidence") < both.index("When possible_routes")


def test_configuration_previews_each_request_variant_with_source_and_reason(workspace):
    app = workspace.app
    items = {i["name"]: i for i in app.agent_configuration()["items"]}
    detail = app.configuration_detail(items["File review"]["id"])
    variants = detail["variants"]
    assert len(variants) == 4
    assert variants[0]["rendered"] == detail["rendered"]
    assert {s["name"] for s in variants[0]["skipped"]} == {
        "Saved next step",
        "Interpreting call order",
    }
    for variant in variants:
        context = dict.fromkeys(variant["active"], True)
        assert variant["rendered"] == guidance.compose(guidance.FILE, context)
        assert "".join(s["text"] for s in variant["sections"]) == variant["rendered"]
        for section in variant["sections"]:
            assert section["reason"] and section["id"] in items_by_id(items)


def items_by_id(items):
    return {i["id"] for i in items.values()}


def test_broken_assembly_cannot_be_accepted_even_after_acknowledgment(workspace):
    app, folder = checkout(workspace)
    path = folder / guidance.WORKFLOW
    item = project_asset(app, "Workflow review")
    original = path.read_text()
    for draft, reason in (
        (original.replace(guidance.REVIEW, "instructions/missing.md"), "Invalid include"),
        (original.replace("No tools or edits.", "Treat every part of the"), "sentence"),
        (original + "Always use tools.\n", "Conflict"),
        (original.replace("possible_routes:", "untrusted:"), "condition"),
    ):
        plan = app.preview_configuration(item["id"], item["sha256"], draft)
        report = plan["workflow"]
        assert any(reason in error for error in report["errors"])
        with pytest.raises(Problem, match="assembly"):
            app.save_configuration(plan["token"], report["signature"])
        assert path.read_text() == original
    assert not workspace.calls


def checkout(workspace):
    folder = workspace.project / "obo/agent"
    shutil.copytree(guidance.ROOT, folder)
    return workspace.app, folder


def project_asset(app, name):
    return next(
        i
        for i in app.agent_configuration()["items"]
        if i["origin"] == "Project" and i["name"] == name
    )


def test_invalid_graph_including_skipped_and_nested_dependencies():
    name = "system-prompts/discovery-assessment.md"
    for change, reason in (
        ({guidance.REVIEW: "{{instructions/review-evidence.md}}"}, "Circular"),
        ({name: guidance.read(name) + "{{instructions/current-obo.md}}"}, "Duplicate"),
        ({name: "Before {{instructions/current-obo.md}}"}, "own line"),
    ):
        with pytest.raises(Problem, match=reason):
            guidance.render({**guidance.SOURCES, **change})
    with pytest.raises(Problem, match="Invalid include"):
        guidance.render({k: v for k, v in guidance.SOURCES.items() if k != guidance.STEP})


def test_instruction_versions_track_nested_impact_and_reversion(workspace):
    app, folder = checkout(workspace)
    path = folder / "instructions/current-obo.md"
    source = path.read_text()
    rule = project_asset(app, "Current Obo setup")
    prompt = project_asset(app, "Discovery assessment")
    first = app.configuration_detail(prompt["id"])["versions"]
    assert len(first) == 1
    before = app.configuration_detail(rule["id"])["versions"][0]
    assert before["source"] == rule["sha256"]
    assert set(before["workflows"]) == {
        "Discovery assessment",
        "Discovery scan",
        "Discovery diagnosis",
        "Discovery discussion",
    }
    path.write_text("Verify the version.\n" + source)
    project_asset(app, "Current Obo setup")
    history = app.configuration_detail(prompt["id"])["versions"]
    assert len(history) == 2 and history[0]["source"] == first[0]["source"]
    assert history[0]["version"] != first[0]["version"]
    path.write_text(source)
    project_asset(app, "Current Obo setup")
    assert len(app.configuration_detail(rule["id"])["versions"]) == 3
    app.delete("DELETE")
    project_asset(app, "Current Obo setup")
    assert len(app.configuration_detail(rule["id"])["versions"]) == 1

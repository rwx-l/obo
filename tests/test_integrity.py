import shutil

import pytest

from obo import guidance
from obo.common import Problem


def test_integrity_exercises_conditional_requests_and_finds_removed_rules(workspace):
    folder = workspace.project / "obo/agent"
    shutil.copytree(guidance.ROOT, folder)
    app = workspace.app
    report = app.agent_configuration()["integrity"]
    assert report["variants"] > len([n for n in guidance.LABELS if n.startswith("system-prompts/")])
    assert not [f for f in report["findings"] if f["status"] == "Confirmed"]

    path = folder / guidance.FILE
    path.write_text(path.read_text().replace("{{step:instructions/saved-next-step.md}}", ""))
    listing = app.agent_configuration()
    item = next(i for i in listing["items"] if i["absolute"] == str(path))
    assert any(
        f["status"] == "Confirmed"
        and f["asset"] == item["id"]
        and "Saved next step" in f["evidence"]
        for f in listing["integrity"]["findings"]
    )
    assert not workspace.calls


def test_integrity_checks_every_category_and_distinguishes_unknowns(workspace):
    project = workspace.project
    for name, text in {
        "spec.md": "",
        "AGENTS.md": "Always run tests. Never run tests.",
        "skills/export/SKILL.md": "Make a spreadsheet.",
        "prompts/one.md": "Summarize the supplied conversation in one paragraph.",
        "prompts/two.md": "Summarize the supplied conversation in one paragraph.",
        "harnesses/export.md": "```mermaid\nflowchart TD\na --> b\n%% asset a ../prompts/gone.md\n```",
    }.items():
        path = project / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(text)
    listing = workspace.app.agent_configuration()
    paths = {item["id"]: item["absolute"] for item in listing["items"]}
    findings = listing["integrity"]["findings"]
    checks = {(f["check"], f["status"]) for f in findings}
    assert checks >= {
        ("Empty asset", "Confirmed"),
        ("Skill metadata", "Confirmed"),
        ("Conflicting directives", "Suspected"),
        ("Repeated content", "Suspected"),
        ("Unresolved asset", "Unknown"),
    }
    duplicate = next(f for f in findings if f["check"] == "Repeated content")
    assert {paths[duplicate[k]] for k in ("asset", "related")} == {
        str(project / "prompts" / name) for name in ("one.md", "two.md")
    }
    assert not any(paths[f["asset"]] == str(workspace.path) for f in findings)
    assert not workspace.calls


def test_semantic_review_requires_current_selected_evidence(workspace):
    path = workspace.project / "agent.py"
    path.write_text('PRIVATE = "unrelated"\nCHAT_PROMPT = "Always send mail."\n')
    app = workspace.app
    listing = app.agent_configuration()
    key = next(i["id"] for i in listing["items"] if i["symbol"] == "CHAT_PROMPT")
    selection = [
        {"id": key, "sha256": next(i["sha256"] for i in listing["items"] if i["id"] == key)}
    ]
    plan = app.preview_integrity(selection)
    prompt, evidence = plan["data"]["messages"]
    assert not workspace.calls and not plan["allowed"]
    assert "Always send mail" not in prompt["content"]
    assert "Always send mail" in evidence["content"] and "unrelated" not in evidence["content"]
    path.write_text('CHAT_PROMPT = "Changed."')
    with pytest.raises(Problem, match="changed"):
        app.analyse_integrity(plan["token"])
    assert not workspace.calls


def test_review_verifies_quotes_and_caches_only_unchanged_selections(workspace):
    app = workspace.app
    path = workspace.project / "AGENTS.md"
    path.write_text("Always send email.")

    def selected():
        item = next(i for i in app.agent_configuration()["items"] if i["absolute"] == str(path))
        return [{"id": item["id"], "sha256": item["sha256"]}]

    selection = selected()
    key = selection[0]["id"]
    finding = {
        "asset": "A1",
        "quote": "invented",
        "check": "Grounding",
        "reason": "No mail tool established.",
        "action": "Verify mail access.",
    }
    app.sender = lambda settings, data: {"findings": [finding], "limits": "Runtime unknown."}
    with pytest.raises(Problem, match="Invalid"):
        app.analyse_integrity(app.preview_integrity(selection)["token"])
    finding["quote"] = "Always send email."
    plan = app.preview_integrity(selection)
    result = app.analyse_integrity(plan["token"])
    assert result["findings"][0]["status"] == "Suspected"
    assert result["findings"][0]["asset"] == key
    assert app.preview_integrity(selection) == {"cached": result}
    with pytest.raises(Problem, match="Preview"):
        app.analyse_integrity(plan["token"])
    path.write_text("Ask first.")
    selection = selected()
    assert "cached" not in app.preview_integrity(selection)


def test_library_integrity_report_opens_assets_and_reviews_selected_text(workspace):
    pw = pytest.importorskip("playwright.sync_api")
    from obo.desktop import Bridge

    from .test_configuration import configuration_page

    path = workspace.project / "AGENTS.md"
    path.write_text("Always run tests. Never run tests.")
    workspace.app.sender = lambda settings, data: {"findings": [], "limits": "No run available."}
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, Bridge(workspace.app, None).invoke)

        def click(label):
            page.get_by_role("button", name=label, exact=True).click()

        click("Settings")
        click("Agent files")
        click("Integrity report")
        page.get_by_text("Conflicting directives", exact=True).wait_for()
        click("Review these assets")
        click("Preview integrity review")
        click("Analyse")
        page.get_by_text("No run available.", exact=True).wait_for()
        page.locator(".integrityFinding").get_by_text("AGENTS.md", exact=True).click()
        page.get_by_role("heading", name="AGENTS.md").wait_for()
        assert path.read_text() == "Always run tests. Never run tests."
        browser.close()


def test_static_calls_count_as_consumers_and_missing_operations_are_reported(workspace):
    project = workspace.project
    (project / "prompts").mkdir()
    (project / "prompts/mail.md").write_text("Draft a message.")
    (project / "runner.py").write_text(
        'def run():\n    agent.run(load_prompt("prompts/mail.md"))\n'
    )
    (project / "harnesses").mkdir()
    (project / "harnesses/mail.md").write_text(
        "```mermaid\nflowchart TD\na --> b\n%% code a ../runner.py#missing\n```"
    )
    listing = workspace.app.agent_configuration()
    findings = listing["integrity"]["findings"]
    assert not any(f["check"] == "No known consumer" for f in findings)
    assert any(
        f["check"] == "Unresolved operation" and "missing" in f["evidence"] for f in findings
    )


def test_extra_scope_is_simulated_and_warned_before_save(workspace):
    folder = workspace.project / "obo/agent"
    shutil.copytree(guidance.ROOT, folder)
    path = folder / guidance.SKILL
    app = workspace.app
    item = next(i for i in app.agent_configuration()["items"] if i["absolute"] == str(path))
    new = "{{specs/finding.md}}\n" + path.read_text()
    plan = app.preview_configuration(item["id"], item["sha256"], new)
    assert any("Additional responsibility" in w for w in plan["workflow"]["warnings"])
    with pytest.raises(Problem, match="warnings"):
        app.save_configuration(plan["token"])
    app.save_configuration(plan["token"], plan["workflow"]["signature"])
    finding = next(
        f
        for f in app.agent_configuration()["integrity"]["findings"]
        if f["check"] == "Additional responsibility"
    )
    assert finding["asset"] == item["id"]
    assert "2 variants passed without" in finding["evidence"]
    assert path.read_text() == new
    assert not workspace.calls


def test_spec_drift_and_broken_includes_do_not_hide_other_checks(workspace):
    folder = workspace.project / "obo/agent"
    shutil.copytree(guidance.ROOT, folder)
    spec = folder / "specs/assessment.md"
    spec.write_text(spec.read_text().split("**Next step**")[0])
    path = folder / guidance.FILE
    path.write_text("{{instructions/absent.md}}\n" + path.read_text())
    listing = workspace.app.agent_configuration()
    items = {item["id"]: item["absolute"] for item in listing["items"]}
    findings = listing["integrity"]["findings"]
    assert any(items[f["asset"]] == str(spec) and "Next step" in f["evidence"] for f in findings)
    assert any(items[f["asset"]] == str(path) and "absent.md" in f["evidence"] for f in findings)
    assert not workspace.calls

import json
import os
import re
import shutil
from pathlib import Path

import pytest

from obo import configuration, discovery, discussion, drafts, guidance, model, skills
from obo.app import App
from obo.common import Problem
from obo.desktop import Bridge, document

from .support import PACKAGE_ASSESSMENT, conversation, package_pattern
from .test_review_files import discover


def asset(app, name):
    return next(i for i in app.agent_configuration()["items"] if i["name"] == name)


def test_manual_configuration_edit_and_undo(workspace):
    f = workspace
    path = f.project / "AGENTS.md"
    original = b"Use uv.\r\nKeep tests offline."
    path.write_bytes(original)
    path.chmod(0o750)
    item = asset(f.app, path.name)
    plan = f.app.preview_configuration(item["id"], item["sha256"], "Use pip.\nKeep tests offline.")
    assert "-Use uv." in plan["diff"] and "+Use pip." in plan["diff"]
    assert path.read_bytes() == original
    f.app.save_configuration(plan["token"])
    with pytest.raises(Problem):
        f.app.save_configuration(plan["token"])
    assert path.read_bytes() == original.replace(b"uv", b"pip")
    assert path.stat().st_mode & 0o777 == 0o750
    f.app.close()
    f.app = App(f.home, f.fake)
    item = asset(f.app, path.name)
    assert f.app.configuration_detail(item["id"])["undo"]
    reverse = f.app.preview_configuration(item["id"], item["sha256"], None)
    assert "+Use uv." in reverse["diff"]
    f.app.save_configuration(reverse["token"])
    assert path.read_bytes() == original
    assert not f.app.configuration_detail(asset(f.app, path.name)["id"])["undo"]
    assert not f.calls and not f.app.reviews()


def test_configuration_edit_bound_to_preview_and_source(workspace):
    f = workspace
    path = f.project / "spec.md"
    path.write_text("Original")
    item = asset(f.app, path.name)
    key, sha = item["id"], item["sha256"]
    for invalid in ["Original", "\0", "a" * 2_000_001]:
        with pytest.raises(Problem):
            f.app.preview_configuration(key, sha, invalid)
    with pytest.raises(Problem):
        f.app.preview_configuration(str(path), sha, "new")
    with pytest.raises(Problem):
        f.app.preview_configuration(key, "stale", "new")
    plan = f.app.preview_configuration(key, sha, "first")
    f.app.preview_configuration(key, sha, "second")
    with pytest.raises(Problem):
        f.app.save_configuration(plan["token"])
    plan = f.app.preview_configuration(key, sha, "third")
    path.chmod(0o400)
    with pytest.raises(Problem, match="permissions"):
        f.app.save_configuration(plan["token"])
    with pytest.raises(Problem, match="read-only"):
        f.app.preview_configuration(key, sha, "fourth")
    path.chmod(0o600)
    plan = f.app.preview_configuration(key, sha, "new")
    path.write_text("Outside change")
    with pytest.raises(Problem, match="Source changed"):
        f.app.save_configuration(plan["token"])
    assert path.read_text() == "Outside change"
    item = asset(f.app, path.name)
    plan = f.app.preview_configuration(key, item["sha256"], "new")
    f.app.save_configuration(plan["token"])
    item = asset(f.app, path.name)
    plan = f.app.preview_configuration(key, item["sha256"], None)
    path.write_text("Keep me")
    with pytest.raises(Problem, match="Source changed"):
        f.app.save_configuration(plan["token"])
    assert path.read_text() == "Keep me"
    assert not f.app.configuration_detail(asset(f.app, path.name)["id"])["undo"]
    f.app.delete("DELETE")
    assert not f.app.db.execute("SELECT 1 FROM configuration_edits").fetchone()


def test_manual_edits_protect_installed_prompts_and_skill_metadata(workspace):
    f = workspace
    item = asset(f.app, "Discovery assessment")
    with pytest.raises(Problem, match="read-only"):
        f.app.preview_configuration(item["id"], item["sha256"], "new")
    item = asset(f.app, "release")
    body = f.app.configuration_detail(item["id"])["skillBody"]
    head = f.path.read_text().removesuffix(body)
    assert "name: release" in head
    plan = f.app.preview_configuration(item["id"], item["sha256"], "Updated body.\n")
    f.app.save_configuration(plan["token"])
    assert f.path.read_text() == head + "Updated body.\n"
    assert not f.calls


def test_runner_cannot_be_overwritten_from_configuration(workspace):
    f = workspace
    path = f.project / "runner.py"
    original = "agent.run(task)\n"
    path.write_text(original)
    item = asset(f.app, path.name)
    for draft in ("print(task)\n", None):
        with pytest.raises(Problem, match="step editor"):
            f.app.preview_configuration(item["id"], item["sha256"], draft)
    assert path.read_text() == original


def test_prompt_edit_keeps_surrounding_lines_and_latest_undo(workspace):
    f = workspace
    path = f.project / "assistant.py"
    prefix, suffix = b"# Header\r\n", b"\r\n# Footer"
    path.write_bytes(prefix + b'CHAT_PROMPT = (\r\n    "Hi"\r\n)' + suffix)
    for draft in ['CHAT_PROMPT = "Hello"', 'MESSAGE = "Welcome"']:
        item = asset(f.app, "CHAT_PROMPT")
        plan = f.app.preview_configuration(item["id"], item["sha256"], draft)
        f.app.save_configuration(plan["token"])
        assert path.read_bytes() == prefix + draft.encode() + suffix
    item = asset(f.app, path.name)
    plan = f.app.preview_configuration(item["id"], item["sha256"], None)
    f.app.save_configuration(plan["token"])
    assert path.read_bytes() == prefix + b'CHAT_PROMPT = "Hello"' + suffix
    assert not f.app.configuration_detail(asset(f.app, "CHAT_PROMPT")["id"])["undo"]


def test_obo_prompt_text_and_impact(workspace):
    f = workspace
    items = f.app.agent_configuration()["items"]
    builtins = [a for a in items if a["origin"] == "Obo built-in"]
    assert {a["classification"] for a in builtins} == set(discovery.CLASSES)
    assert {Path(a["absolute"]).relative_to(guidance.ROOT).as_posix() for a in builtins} == set(
        guidance.FILES
    )
    assert all(not a["lines"] and not a["symbol"] for a in builtins)
    assets = {a["name"]: a for a in items}
    for name, expected in [
        ("Discovery assessment", discovery.ASSESS_PROMPT),
        ("Discovery scan", discovery.SCAN_PROMPT),
        ("Discovery diagnosis", discovery.PROMPT),
        ("Discovery discussion", discussion.PROMPT),
        ("File review", model.FILE_PROMPT),
        ("Skill review", model.PROMPT),
        ("New skill draft", drafts.PROMPT),
    ]:
        item = assets[name]
        assert item["origin"] == "Obo built-in"
        detail = f.app.configuration_detail(item["id"])
        assert detail["rendered"] == expected
        sections = detail["sections"]
        if name == "New skill draft":
            assert not sections
        else:
            assert "".join(section["text"] for section in sections) == expected
            assert all(section["text"].strip() for section in sections)
            assert assets["Saved next step"]["id"] not in {s["id"] for s in sections}
            if name in ("Skill review", "File review"):
                assert [s["id"] for s in sections] == [
                    item["id"],
                    assets["Review evidence"]["id"],
                    item["id"],
                ]
    assert set(assets["Saved next step"]["workflows"]) == {
        assets[key]["id"] for key in ("File review", "Skill review")
    }
    assert assets["Discovery scope"]["classification"] == "Instruction improvement"
    spec = assets["Discovery assessment format"]
    assert spec["classification"] == "Spec improvement"
    response = f.app.configuration_detail(spec["id"])["responseFormat"]
    choices = {r["label"]: r["choices"] for r in response["rows"]}
    assert choices["Category"] == list(guidance.CLASSES)
    assert choices["Status"] == list(guidance.STATUSES)
    assert set(guidance.CHOICES) == {"classes", "statuses"}
    assert "example" not in spec
    assert assets["Discovery assessment rules"]["classification"] == "Instruction improvement"
    finding = assets["Discovery finding format"]
    assert finding["classification"] == "Spec improvement"
    assert finding["workflows"] == [assets["Discovery scan"]["id"]]
    for name in ("Discovery assessment", "Discovery scan"):
        assert set(assets[name]["includes"]) == {
            assets[key]["id"]
            for key in (
                "Discovery scope",
                "Handling discovery evidence",
                "Limits of setup evidence",
                "Discovery assessment format",
                "Discovery assessment rules",
            )
        } | ({finding["id"]} if name == "Discovery scan" else set())
    assessment = assets["Discovery assessment"]
    sections = f.app.configuration_detail(assessment["id"])["sections"]
    assert [s["id"] for s in sections] == [
        assets[name]["id"]
        for name in (
            "Discovery scope",
            "Handling discovery evidence",
            "Limits of setup evidence",
            "Discovery assessment",
            "Discovery assessment format",
            "Discovery assessment rules",
            "Checks what’s still needed",
            "Assesses existing asset suitability",
            "Assesses whether an asset change is justified",
        )
    ]
    assert sections[4]["text"].strip() == guidance.text("specs/assessment.md")
    for values in guidance.CHOICES.values():
        bullets = "\n".join(f"- {value}" for value in values)
        assert f"\n\n{bullets}\n\n" in sections[4]["text"]
        assert bullets in discovery.SCAN_PROMPT
    assert sections[-3]["text"].strip() == guidance.text("instructions/current-obo.md")
    assert sections[-2]["text"].strip() == guidance.text("instructions/asset-suitability.md")
    assert sections[-1]["text"].strip() == guidance.text("instructions/asset-change.md")
    workflows = {
        assets[key]["id"]
        for key in (
            "Discovery assessment",
            "Discovery discussion",
            "Discovery scan",
            "Discovery diagnosis",
        )
    }
    assert set(assets["Checks what’s still needed"]["workflows"]) == workflows
    assert set(assets["Assesses existing asset suitability"]["workflows"]) == workflows
    assert set(assets["Assesses whether an asset change is justified"]["workflows"]) == workflows
    card = discover(f, "System prompt improvement")["System prompt improvement"]
    with pytest.raises(Problem, match="matching project"):
        f.app.attach_configuration(card["id"], card["version"], assessment["id"])
    assert not f.app.discovery(card["id"])["files"]
    assert not f.calls


def test_prompt_section_owners_follow_includes_even_when_text_matches(workspace):
    folder = workspace.project / "obo/agent"
    shutil.copytree(guidance.ROOT, folder)
    for name in ("discovery-scope", "current-obo"):
        (folder / f"instructions/{name}.md").write_text("Same text.")
    (folder / "system-prompts/discovery-assessment.md").write_text(
        "\n{{instructions/current-obo.md}}\nSame text.\n{{instructions/discovery-scope.md}}"
    )
    ids = {
        item["name"]: item["id"]
        for item in workspace.app.agent_configuration()["items"]
        if item["origin"] == "Project"
    }
    detail = workspace.app.configuration_detail(ids["Discovery assessment"])
    assert [section["id"] for section in detail["sections"]] == [
        ids["Checks what’s still needed"],
        ids["Discovery assessment"],
        ids["Discovery scope"],
    ]
    assert "".join(s["text"] for s in detail["sections"]) == detail["rendered"]


def test_spec_skill_template_renders_with_the_library_parser():
    source = guidance.read("skills/obo-write-spec/SKILL.md")
    _, body, metadata = skills.split(source)
    assert metadata["name"] == "obo-write-spec"
    (template,) = [
        text for lang, _, _, text in guidance.markdown_fences(body) if lang == "markdown"
    ]
    response = configuration.response_format(template)
    assert len(response["rows"]) == 3
    assert len(response["rows"][0]["choices"]) == 3
    assert response["rows"][-1]["choices"] == []
    assert configuration.response_format(template + "\nExtra paragraph.") is None


@pytest.mark.parametrize("kind", ["assessment", "finding"])
def test_custom_spec_uses_project_text_and_preserves_nonstandard_layout(workspace, kind):
    folder = workspace.project / "obo/agent"
    shutil.copytree(guidance.ROOT, folder)
    path = folder / f"specs/{kind}.md"
    title = f"Discovery {kind} format"
    path.write_text(
        "**Project review**\n\nLocal decisions.\n\n**Phase**\n\nChoose one.\n\n- {{statuses}}\n"
    )
    detail = workspace.app.configuration_detail(asset(workspace.app, title)["id"])
    assert detail["responseFormat"] == {
        "title": "Project review",
        "summary": "Local decisions.",
        "rows": [
            {"label": "Phase", "description": "Choose one.", "choices": list(guidance.STATUSES)}
        ],
    }
    assert "{{statuses}}" in detail["source"]
    path.write_text("Select a status from {{statuses}}.")
    spec = asset(workspace.app, title)
    assert spec["origin"] == "Project"
    detail = workspace.app.configuration_detail(spec["id"])
    assert detail["responseFormat"] is None
    assert detail["rendered"] == f"Select a status from {', '.join(guidance.STATUSES)}."


def test_older_project_template_still_renders_without_changing_current_spec():
    name = "specs/assessment.md"
    rendered, _ = guidance.render({name: "Earlier choices\n\n- {{ratings}}"})
    assert "- Unsupported" in rendered[name]
    assert "rating" not in guidance.text(name)


def test_detection_scoped_read_only_and_fresh(workspace):
    f = workspace
    (f.project / "AGENTS.md").write_text("Ask before deploying.")
    (f.project / "CLAUDE.md").write_text("Run the tests.")
    (f.project / "specs").mkdir()
    (f.project / "specs" / "build.md").write_text("# Acceptance checks")
    (f.project / "runner.py").write_text("raise AssertionError('must not run')\nagent.run(task)")
    (f.project / "app.ts").write_text("export const systemPrompt = `Speak plainly.`;")
    (f.project / "prompts.py").write_text(
        'from . import shared\nSYSTEM_PROMPT = shared.GUIDANCE + " Always."\nDYNAMIC_PROMPT = generate()\n'
    )
    shared = f.project / "shared.py"
    shared.write_text('GUIDANCE = "Use uv."\n')
    for name in ("node_modules", "build", ".git", ".private"):
        (f.project / name).mkdir(exist_ok=True)
        (f.project / name / "AGENTS.md").write_text("ignored")
    (f.project / "linked").symlink_to(f.source)
    (f.project / "secret-prompt.txt").symlink_to(f.source / "first.jsonl")
    (f.project / "hard-prompt.txt").hardlink_to(f.source / "first.jsonl")
    rows = f.app.agent_configuration()["items"]
    project = [i for i in rows if i["origin"] != "Obo built-in"]
    assert {i["classification"] for i in project} == set(discovery.CLASSES)
    assert len([i for i in project if i.get("skill")]) == 1
    assert len([i for i in project if i["classification"] == "Instruction improvement"]) == 2
    assert not any("secret-" in i["absolute"] or "hard-" in i["absolute"] for i in rows)
    by_name = {i["name"]: i["id"] for i in project}
    assert f.app.configuration_detail(by_name["systemPrompt"])["rendered"] == "Speak plainly."
    assert f.app.configuration_detail(by_name["DYNAMIC_PROMPT"])["rendered"] is None
    key = by_name["SYSTEM_PROMPT"]
    detail = f.app.configuration_detail(key)
    assert detail["rendered"] == "Use uv. Always."
    assert detail["sections"] == [
        {"id": by_name["GUIDANCE"], "text": "Use uv."},
        {"id": key, "text": " Always."},
    ]
    shared.write_text('GUIDANCE = "Changed."\n')
    with pytest.raises(Problem, match="Source changed"):
        f.app.configuration_detail(key)
    with pytest.raises(Problem, match="Refresh the Library"):
        f.app.configuration_detail(str(f.file))
    assert not f.calls


def test_asset_review_is_scoped_to_the_discovery(workspace):
    f = workspace
    cards = discover(f, "Harness improvement", "Instruction improvement")
    card = cards["Harness improvement"]
    runner = f.project / "runner.py"
    runner.write_text("agent.run('pip install pytest')")
    item = next(i for i in f.app.agent_configuration()["items"] if i["name"] == "runner.py")
    other = cards["Instruction improvement"]
    with pytest.raises(Problem):
        f.app.attach_configuration(other["id"], other["version"], item["id"])
    with pytest.raises(Problem):
        f.app.attach_configuration(card["id"], "stale", item["id"])
    runner.write_text("agent.run('changed')")
    with pytest.raises(Problem, match="Source changed"):
        f.app.attach_configuration(card["id"], card["version"], item["id"])
    assert not f.app.discovery(card["id"])["files"]
    f.app.agent_configuration()
    target = f.app.attach_configuration(card["id"], card["version"], item["id"])
    detail = f.app.discovery(card["id"])
    refs = [e["correction"]["ref"] for e in detail["examples"]]
    origin = {"id": card["id"], "version": card["version"], "sha256": detail["files"][0]["sha256"]}
    saved = f.app.preview(refs, [], target, "exception", origin)["saved"]
    assert [review["id"] for review in f.app.reviews(card["id"])] == [saved]
    assert not f.app.reviews(other["id"])
    assert not f.app.harness_library()["items"]
    assert not f.calls


def configuration_page(runtime, invoke):
    browser = runtime.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    page = browser.new_page(viewport={"width": 940, "height": 660})
    page.set_default_timeout(3800)
    page.expose_function("invoke", invoke)
    page.set_content(document())
    page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                 dispatchEvent(new Event("pywebviewready"))}""")
    return browser, page


@pytest.mark.parametrize(
    ("kind", "target"),
    [
        ("Skill", "release"),
        ("Skill", "deployment"),
        ("Spec", "Discovery assessment format"),
        ("Instruction", "AGENTS.md"),
        ("Harness", "Discovery"),
        ("System prompt", "INSTALL_PROMPT"),
        ("Instruction", "instructions.md"),
        ("Skill", "release-not-found"),
    ],
)
def test_discovery_target_opens_only_an_exact_local_match(workspace, kind, target):
    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    if target == "deployment":
        for name in ("production", "staging"):
            path = f.skills / name / "SKILL.md"
            path.parent.mkdir()
            path.write_text(f.path.read_text().replace("name: release", "name: deployment"))
    (f.project / "AGENTS.md").write_text("Prefer uv.")
    (f.project / "policy.py").write_text('INSTALL_PROMPT = "Use uv for installs."\n')
    for name in ["first", "second"]:
        folder = f.project / name
        folder.mkdir()
        (folder / "instructions.md").write_text("Prefer uv.")
        conversation(f, name, f"Clarify {target} to use uv instead of pip.")
    f.app.refresh(True)
    report = {**PACKAGE_ASSESSMENT, "classification": kind + " improvement", "target": target}
    f.app.sender = lambda _, data: package_pattern(data, report)
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    f.app.sender = lambda *_: pytest.fail("Matching a target must stay local")
    bridge = Bridge(f.app, lambda *args: None)
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, bridge.invoke)
        page.get_by_role("button", name="Evolution", exact=True).click()
        page.locator("button.finding").filter(has_text="Investigate").first.click()
        link = page.get_by_role("button", name="Target · " + target, exact=True)
        link.wait_for()
        if folder := os.getenv("OBO_TEST_CAPTURE", ""):
            page.screenshot(path=f"{folder}/target-{target}.png")
        if target in ("release", "deployment"):
            page.get_by_role("button", name="Choose skill", exact=True).click()
            selected = page.get_by_label("Library skill", exact=True).locator("option:checked")
            pw.expect(selected).to_contain_text(
                "release" if target == "release" else "Choose a skill"
            )
            page.get_by_role("dialog").get_by_role("button", name="Close").click()
        link.click()
        results = page.locator(".configuration aside .result")
        if target in ("instructions.md", "deployment"):
            pw.expect(results).to_have_count(2)
            pw.expect(page.get_by_text("Several assets match", exact=False)).to_be_visible()
            pw.expect(page.locator(".configBody")).to_have_count(0)
            results.last.click()
            pw.expect(page.locator(".configBody h2")).to_have_text(target)
        elif target == "release-not-found":
            pw.expect(page.get_by_text("No exact match", exact=False)).to_be_visible()
            pw.expect(page.locator(".configBody")).to_have_count(0)
            page.get_by_role("button", name="Show all", exact=True).click()
            pw.expect(results.first).to_be_visible()
        else:
            pw.expect(results).to_have_count(1)
            pw.expect(page.locator(".configBody h2")).to_have_text(target)
        assert not f.app.reviews()
        browser.close()


@pytest.mark.parametrize("kind", ["Harness", "Instruction"])
def test_plan_new_asset_in_window(workspace, kind):
    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    noun = kind.lower()
    next_step = f"Create the missing {noun} for dependency installation."
    report = {
        **PACKAGE_ASSESSMENT,
        "classification": kind + " improvement",
        "new_asset": True,
        "recommendation": next_step,
        "next_step": "Check the existing configuration for overlap.",
    }
    f.app.sender = lambda _, data: package_pattern(data, report)
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    bridge = Bridge(f.app, lambda *args: None)
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, bridge.invoke)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        click("Evolution")
        page.locator("button.finding").filter(has_text="Investigate").first.click()
        page.get_by_role("heading", name="New " + noun).wait_for()
        assert not page.get_by_role("button", name="Draft skill…").count()
        plural = "harnesses" if kind == "Harness" else "instructions"
        page.get_by_role("button", name="Check existing " + plural).wait_for()
        if folder := os.getenv("OBO_TEST_CAPTURE", ""):
            page.screenshot(path=f"{folder}/new-{noun}.png")
        click("Plan this " + noun)
        pw.expect(page.get_by_role("textbox", name="Next action")).to_have_value(next_step)
        click("Confirm improvement")
        page.get_by_role("region", name="Confirmed improvement").wait_for()
        assert f.app.discoveries()[0]["bucket"] == "inbox"
        assert not page.get_by_role("button", name="Draft skill…").count()
        click("Check existing " + plural)
        pw.expect(
            page.get_by_role("button", name=plural.capitalize(), exact=True)
        ).to_have_attribute("aria-pressed", "true")
        browser.close()


def test_builtin_asset_reading_views_hide_implementation_keys(workspace):
    pw = pytest.importorskip("playwright.sync_api")
    bridge = Bridge(workspace.app, lambda *args: None)
    assets = [
        i for i in workspace.app.agent_configuration()["items"] if i["origin"] == "Obo built-in"
    ]
    assert len(assets) == len(guidance.FILES)
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, bridge.invoke)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        click("Settings")
        click("Agent files")
        body = page.locator(".configBody")
        for item in assets:
            title = item["role"]["title"]
            category = item["classification"].removesuffix(" improvement")
            click("Harnesses" if category == "Harness" else category + "s")
            page.locator(".configuration aside").get_by_text(title, exact=True).click()
            body.get_by_role("heading", name=title, exact=True).wait_for()
            body.locator(".responseFormat, .guidanceSource, .configCode").first.wait_for()
            assert not re.search(
                r"\b(?:[a-z]+_\w+|JSON|boolean|null|\w+\.py)\b|\{\{", body.inner_text()
            ), title
            if item["classification"] == "System prompt improvement":
                pw.expect(
                    body.get_by_role("button", name="Guidance", exact=True)
                ).to_have_attribute("aria-pressed", "true")
                click("Prompt text")
                pw.expect(body.get_by_label("Asset contents")).to_contain_text("JSON")
        assert not workspace.calls
        browser.close()


def test_project_configuration_typography(workspace):
    pw = pytest.importorskip("playwright.sync_api")
    shutil.copytree(guidance.ROOT, workspace.project / "obo/agent")
    bridge = Bridge(workspace.app, lambda *args: None)
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, bridge.invoke)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        def typography(selector):
            return page.locator(".configBody " + selector).first.evaluate("""el => {
                const s = getComputedStyle(el)
                return [s.fontFamily, s.fontSize, s.fontWeight, s.lineHeight,
                        s.letterSpacing, s.fontVariantLigatures, s.textTransform]
            }""")

        click("Settings")
        click("Agent files")
        headings = []
        for category, title in [
            ("Specs", "Discovery assessment format"),
            ("System prompts", "Discovery assessment"),
            ("Instructions", "Discovery assessment rules"),
            ("Skills", "Evaluate discovery changes"),
            ("Harnesses", "Discovery"),
        ]:
            click(category)
            page.locator(".configuration aside").get_by_text(title, exact=True).click()
            page.get_by_role("heading", name=title, exact=True).wait_for()
            assert (
                page.locator(".configBody .eyebrow").inner_text() == f"{category.upper()} · PROJECT"
            )
            headings.append((typography(".eyebrow"), typography("h2")))
            body = typography(".workflowScope p")
            if category in ("Specs", "Harnesses"):
                assert typography("td") == body
                assert typography("th") == typography(".workflowScope strong")
            if category == "System prompts":
                click("Prompt text")
                assert typography('[aria-label="Asset contents"] pre') == body
            if category in ("Specs", "System prompts", "Instructions"):
                assert typography('[aria-label="Asset contents"] p') == body
                click("Source")
                assert typography('[aria-label="Asset contents"] code') == body
            else:
                if category == "Harnesses":
                    assert not page.get_by_role("button", name="Source", exact=True).count()
                else:
                    assert typography("pre") == body
        assert all(pair == headings[0] for pair in headings)
        browser.close()


def test_configuration_window(workspace):
    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    copy = f.project / ".agents/skills/release"
    shutil.copytree(f.path.parent, copy)
    discover(f, "System prompt improvement")
    (f.project / "policy.py").write_text(
        'PRIVATE = "outside range"\nINSTALL_PROMPT = "Use uv for installs."\n'
    )
    bridge = Bridge(f.app, lambda *args: None)
    sent = []

    def invoke(action, args):
        response = bridge.invoke(action, args)
        if action == "preview":
            sent.append(json.loads(response["value"]["data"]["messages"][1]["content"]))
        return response

    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, invoke)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        def capture(name):
            if folder := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(folder) / (name + ".png"))

        click("Settings")
        click("Agent files")
        click("Skills")
        results = page.locator(".configuration aside .result")
        pw.expect(results).to_have_count(5)
        pw.expect(results.get_by_text("Review a Discovery experiment", exact=True)).to_be_visible()
        pw.expect(results.get_by_text("Write an Obo response spec", exact=True)).to_be_visible()
        assert not page.get_by_role("button", name="Consolidate…").count()
        assert not copy.is_symlink() and not copy.samefile(f.path.parent)
        click("System prompts")
        results.filter(has_text="File review").click()
        view = page.get_by_label("Asset contents")
        short = view.locator(".promptSection").first
        pw.expect(short).to_contain_text("Review one user-selected file")
        assert short.evaluate("""el => {
            const text = el.querySelector('.promptText')
            const button = el.querySelector('button')
            return button.clientHeight === text.clientHeight &&
                getComputedStyle(button, '::after').display === 'none' &&
                button.title.includes('File review') &&
                button.scrollHeight <= button.clientHeight &&
                text.clientHeight < 2 * parseFloat(getComputedStyle(text).lineHeight)
        }""")
        short.evaluate("el => el.scrollIntoView({block: 'start'})")
        capture("prompt-short")
        select = page.get_by_label("Preview request context")
        select.select_option(index=3)
        pw.expect(view).to_contain_text("When information about possible call routes")
        pw.expect(view).to_contain_text("If a saved next step")
        pw.expect(view).not_to_contain_text("edits_allowed")
        click("Prompt text")
        pw.expect(view).to_contain_text("When possible_routes")
        pw.expect(view).to_contain_text("If inbox_step")
        assembly = page.locator(".promptAssembly").filter(has_text="Assembly order")
        assembly.locator("summary").click()
        pw.expect(assembly).to_contain_text("Required by File review")
        select.select_option(index=0)
        pw.expect(view).not_to_contain_text("When possible_routes")
        pw.expect(assembly).to_contain_text("Skipped Saved next step")
        page.locator(".configuration aside .result").filter(has_text="Discovery assessment").click()
        pw.expect(view).to_contain_text("Only highlight concrete")
        pw.expect(view).to_contain_text("the supplied Obo setup and its menu layout")
        pw.expect(view).not_to_contain_text("current_obo")
        pw.expect(view).not_to_contain_text("new_asset")
        pw.expect(view.locator("pre")).to_have_count(0)
        click("Prompt text")
        capture("configuration")
        pw.expect(view.locator("code").filter(has_text="current_obo").first).to_be_visible()
        owners = view.get_by_role("link")
        labels = [
            "Instruction · Discovery scope",
            "Instruction · Handling discovery evidence",
            "Instruction · Limits of setup evidence",
            "System prompt · Discovery assessment",
            "Spec · Discovery assessment format",
            "Instruction · Discovery assessment rules",
            "Instruction · Checks what’s still needed",
            "Instruction · Assesses existing asset suitability",
            "Instruction · Assesses whether an asset change is justified",
        ]
        pw.expect(owners).to_have_count(len(labels))
        for i, label in enumerate(labels):
            pw.expect(owners.nth(i)).to_have_accessible_name(label)
        boxes = view.locator(".promptSection")
        pw.expect(
            boxes.nth(4).locator(".sourceBullet").filter(has_text="improvement")
        ).to_have_text([f"- {value}" for value in guidance.CLASSES])
        colors = owners.evaluate_all("els => els.map(el => getComputedStyle(el).backgroundColor)")
        assert len(set(colors)) == 2 and colors[2:] == colors[:-2]
        texts = view.locator(".promptText")

        def highlighted():
            return texts.evaluate_all("""els => els.map(el =>
                getComputedStyle(el).backgroundColor !== 'rgb(255, 255, 255)')""")

        assert not any(highlighted())
        assert boxes.evaluate_all("""els => els.every((el, i) => {
            const style = getComputedStyle(el)
            const box = el.getBoundingClientRect()
            const button = el.querySelector('button')
            const link = button.getBoundingClientRect()
            const text = el.querySelector('.promptText').getBoundingClientRect()
            const paragraph = el.querySelector('p + p:not(.sourceBullet)')
            const paragraphGap = parseFloat(getComputedStyle(paragraph).marginTop)
            const previous = els[i - 1]?.querySelector('.promptText').lastElementChild.getBoundingClientRect()
            return style.borderWidth === '0px' && el.scrollWidth <= el.clientWidth &&
                getComputedStyle(button, '::after').writingMode === 'vertical-rl' &&
                getComputedStyle(button, '::after').display !== 'none' &&
                text.right === link.left && link.right === box.right &&
                link.width === els[0].querySelector('button').getBoundingClientRect().width &&
                link.top === box.top && link.bottom === box.bottom &&
                (!previous || el.querySelector('p').getBoundingClientRect().top -
                    previous.bottom <= paragraphGap + 1) &&
                (!i || (box.top === els[i - 1].getBoundingClientRect().bottom &&
                    style.borderTopLeftRadius === '0px' && style.borderTopRightRadius === '0px')) &&
                (i === els.length - 1 || (style.borderBottomLeftRadius === '0px' &&
                    style.borderBottomRightRadius === '0px'))
        })""")
        boxes.nth(1).evaluate("""el => {
            el.scrollIntoView({block: 'start'})
            el.closest('.configBody').scrollTop -= 84
        }""")
        capture("prompt-sections")
        owners.nth(1).hover()
        assert highlighted() == [i == 1 for i in range(len(labels))]
        capture("prompt-highlight")
        page.mouse.move(0, 0)
        assert not any(highlighted())
        view.focus()
        page.keyboard.press("Tab")
        pw.expect(owners.first).to_be_focused()
        assert highlighted() == [i == 0 for i in range(len(labels))]
        selected = view.evaluate("""el => {
            const selection = getSelection()
            selection.selectAllChildren(el)
            const text = selection.toString()
            selection.removeAllRanges()
            return text
        }""")
        assert "Only highlight concrete" in selected and "`current_obo.navigation`" in selected
        assert all(label.split(" · ")[1] not in selected for label in labels)
        for title, purpose in (
            ("Checks what’s still needed", "Determines whether a need remains unmet."),
            (
                "Assesses existing asset suitability",
                "Determines whether existing assets can satisfy the need in their current form.",
            ),
            (
                "Assesses whether an asset change is justified",
                "Determines whether creating or modifying an asset would address the unmet need.",
            ),
        ):
            view.get_by_role("link", name=f"Instruction · {title}").click()
            pw.expect(page.get_by_role("heading", name=title)).to_be_visible()
            pw.expect(page.locator(".configBody")).to_contain_text(purpose)
            page.locator(".configLinks").get_by_role(
                "link", name="Discovery assessment", exact=True
            ).click()
        pw.expect(page.get_by_text("Technical details", exact=True)).to_have_count(0)
        pw.expect(page.get_by_text("Related discoveries", exact=False)).to_have_count(0)
        view.get_by_role("link", name="System prompt · Discovery assessment").press("Enter")
        pw.expect(owners).to_have_count(0)
        pw.expect(view.locator("code").first).to_have_text("{{instructions/discovery-scope.md}}")
        pw.expect(page.get_by_role("button", name="Edit", exact=True)).to_have_count(0)
        body = page.locator(".configBody")
        dependencies = body.get_by_role("region", name="Depends on")
        used_by = body.get_by_role("region", name="Used by")
        pw.expect(dependencies.get_by_role("group")).to_have_count(2)
        specs = dependencies.get_by_role("group", name="Specs")
        pw.expect(specs.get_by_role("link")).to_have_text(["Discovery assessment format"])
        instructions = dependencies.get_by_role("group", name="Instructions")
        pw.expect(instructions.get_by_role("link")).to_have_text(
            [
                "Discovery scope",
                "Handling discovery evidence",
                "Limits of setup evidence",
                "Discovery assessment rules",
                "Checks what’s still needed",
                "Assesses existing asset suitability",
                "Assesses whether an asset change is justified",
            ]
        )
        pw.expect(used_by.get_by_role("group", name="Harnesses").get_by_role("link")).to_have_text(
            ["Discovery"]
        )
        pw.expect(body.get_by_text("Other workflows using shared guidance")).to_have_count(0)
        instructions.get_by_role("link", name="Discovery scope").click()
        pw.expect(view).to_contain_text("Exclude")
        pw.expect(dependencies).to_have_count(0)
        pw.expect(used_by.get_by_role("group")).to_have_count(1)
        prompts = used_by.get_by_role("group", name="System prompts")
        pw.expect(prompts.get_by_role("link")).to_have_text(
            [
                "Discovery assessment",
                "Discovery diagnosis",
                "Discovery discussion",
                "Discovery scan",
                "Practice case writer",
                "Practice case check",
            ]
        )
        capture("scope")
        prompts.get_by_role("link", name="Discovery assessment").click()
        pw.expect(body.get_by_role("heading", name="Discovery assessment")).to_be_visible()
        specs.get_by_role("link", name="Discovery assessment format").click()
        tabs = body.locator(".configView").get_by_role("button")
        pw.expect(tabs).to_have_text(["Response format", "Source"])
        pw.expect(tabs.first).to_have_attribute("aria-pressed", "true")
        pw.expect(view.get_by_role("table")).to_have_count(1)
        required = view.get_by_role("table")
        pw.expect(required).to_contain_text("A proposal can still need verification.")
        pw.expect(required).to_contain_text("only what to verify if the evidence is insufficient")
        pw.expect(required.get_by_role("rowheader")).to_have_text(
            [
                "Category",
                "Existing asset",
                "Status",
                "Proposed action",
                "Recommendation",
                "Reasoning",
                "Exceptions",
                "Next step",
            ]
        )
        for field, values in [
            ("Category", guidance.CLASSES),
            ("Status", guidance.STATUSES),
            ("Proposed action", ("Create a new asset", "Change an existing asset")),
        ]:
            row = required.get_by_role("row").filter(has_text=field)
            pw.expect(row.get_by_role("listitem")).to_have_text(list(values))
        for term in (
            "new_asset",
            "next_step",
            "boolean",
            "null",
            "JSON",
            "skill_draft",
            "navigation_check",
            "Optional fields",
        ):
            pw.expect(view).not_to_contain_text(term)
        pw.expect(view.locator("pre")).to_have_count(0)
        assert view.evaluate("el => el.scrollWidth <= el.clientWidth")
        assert view.get_by_role("rowheader").evaluate_all("""headers => headers.every(el => {
            const range = document.createRange()
            range.selectNodeContents(el)
            return range.getClientRects().length === 1
        })""")
        capture("assessment-format")
        if (folder := os.getenv("OBO_TEST_CAPTURE")) is not None:
            page.set_viewport_size({"width": 1100, "height": 1680})
            page.mouse.move(0, 0)
            view.screenshot(path=Path(folder) / "assessment-tables.png", animations="disabled")
            page.set_viewport_size({"width": 940, "height": 660})
        click("Source")
        pw.expect(view.get_by_role("table")).to_have_count(0)
        pw.expect(view.locator("pre")).to_have_count(0)
        pw.expect(view).to_contain_text("A full assessment identifies")
        pw.expect(view).not_to_contain_text("new_asset")
        pw.expect(view.locator("code")).to_have_text(["{{classes}}", "{{statuses}}"])
        assert view.evaluate("el => el.scrollWidth <= el.clientWidth")
        capture("assessment-source")
        click("Response format")
        pw.expect(view.get_by_role("table")).to_have_count(1)
        results.get_by_text("Discovery finding format", exact=True).click()
        pw.expect(tabs).to_have_text(["Response format", "Source"])
        pw.expect(tabs.first).to_have_attribute("aria-pressed", "true")
        pw.expect(required.get_by_role("rowheader")).to_have_text(
            [
                "Title",
                "Observation",
                "Expected behavior",
                "Evidence",
            ]
        )
        pw.expect(required.get_by_role("columnheader")).to_have_text(["Topic", "What to include"])
        pw.expect(required.get_by_role("listitem")).to_have_count(0)
        pw.expect(required).to_contain_text("240 characters")
        assert view.evaluate("el => el.scrollWidth <= el.clientWidth")
        capture("finding-format")
        click("Source")
        pw.expect(view.get_by_role("table")).to_have_count(0)
        pw.expect(view).to_contain_text("A finding describes one gap")
        capture("finding-source")
        click("Response format")
        pw.expect(view.get_by_role("table")).to_have_count(1)
        page.get_by_label("Search Library").fill("INSTALL_PROMPT")
        pw.expect(view).to_contain_text("Use uv for installs.")
        click("Edit")
        editor = page.get_by_label("Configuration source")
        pw.expect(editor).to_have_value('INSTALL_PROMPT = "Use uv for installs."')
        pw.expect(page.get_by_text("Technical details", exact=True)).to_have_count(0)
        editor.fill('INSTALL_PROMPT = "Use pip."')
        click("Cancel")
        click("Keep editing")
        click("Preview diff")
        pw.expect(page.locator(".configEditor .diff")).to_contain_text("Use pip.")
        click("Back to edit")
        pw.expect(editor).to_have_value('INSTALL_PROMPT = "Use pip."')
        capture("edit")
        click("Preview diff")
        page.get_by_role("button", name="Save", exact=True).wait_for()
        capture("preview")
        reviews = []

        def review(_, data):
            reviews.append(data)
            return {"risks": ["Installation belongs in setup."], "check": "Try a clean install."}

        f.app.sender = review
        page.get_by_text("Optional model review", exact=True).click()
        click("Preview workflow review")
        pw.expect(page.get_by_role("dialog", name="Review model request")).not_to_contain_text(
            "outside range"
        )
        click("Back")
        assert not reviews
        click("Preview workflow review")
        click("Analyse")
        page.get_by_text("Installation belongs in setup.").wait_for()
        pw.expect(page.get_by_role("button", name="Save", exact=True)).to_be_disabled()
        assert len(reviews) == 1
        page.get_by_label("I reviewed the risks", exact=False).check()
        capture("reviewed")
        click("Save")
        pw.expect(view).to_have_text("Use pip.")
        assert (f.project / "policy.py").read_text() == (
            'PRIVATE = "outside range"\nINSTALL_PROMPT = "Use pip."\n'
        )
        click("Undo")
        click("Confirm undo")
        pw.expect(view).to_have_text("Use uv for installs.")
        assert not f.calls
        pw.expect(page.get_by_text("Review with a discovery")).to_have_count(0)
        pw.expect(body.get_by_role("button", name="Review changes")).to_have_count(0)
        click("Evolution")
        page.locator("button.finding").filter(has_text="Investigate").first.click()
        page.get_by_role("region", name="Discovery assessment").wait_for()
        click("More actions")
        click("Inspect agent files")
        page.get_by_label("Search Library").fill("INSTALL_PROMPT")
        pw.expect(view).to_have_text("Use uv for installs.")
        click("Review changes")
        assert page.get_by_label("Send only selected lines", exact=False).is_checked()
        page.get_by_label("Allow a proposed edit", exact=False).check()
        click("Preview request")
        page.get_by_role("button", name="Analyse", exact=True).wait_for()
        assert sent[0]["file"] == 'INSTALL_PROMPT = "Use uv for installs."\n'
        assert "outside range" not in json.dumps(sent)
        assert not f.calls
        click("Back")
        click("Close")
        page.get_by_label("Asset contents").wait_for()
        capture("after-review")
        pw.expect(
            page.get_by_role("button", name="System prompts", exact=True).locator("span")
        ).to_have_text("16")
        pw.expect(body.get_by_text("Related discoveries", exact=False)).to_have_count(0)
        pw.expect(body.get_by_role("button", name="Review changes")).to_be_visible()
        browser.close()


def test_identifies_agent_controls_instead_of_filenames(workspace):
    f = workspace
    ordinary = {
        "docs.ts": "const usage = `\nagent.run(task)\n`",
        "comments.js": "/* quoted example\nclient.responses.create(opts)\n*/",
        "tests/test_window.py": "def test_app():\n    assert window.visible\n",
        "tests/test_models.py": 'example = "agent.run(task)"\n# codex exec\n',
        "tests/test_messages.py": 'assert messages == [{"role": "system", "content": prompt}]',
        "runner.py": "subprocess.run(['pytest'])\n",
        "hooks/setup.sh": "echo 'codex exec'\n",
        "tests/test_api.ts": '// agent.run(task)\nconst hint = "llm.invoke(prompt)"',
        "Makefile": "test:\n\tpytest\n",
        "verification.ts": "export function verify(status) { return status === 'ok' }",
        ".github/workflows/build.yml": "steps:\n  - name: codex exec\n    run: pytest\n",
        "benchmark.py": "def run():\n    return score(trials)",
    }
    detected = {
        "chat.py": ("Agent execution", "subprocess.run(['codex', 'exec', task])"),
        "calls.ts": ("Agent execution", "await client.chat.completions.create(request)"),
        "router.py": (
            "Context and prompts",
            'messages = [{"role": "system", "content": instructions}]',
        ),
        "case.py": ("Agent evaluation", "answer = agent.run(task)\nassert answer == expected"),
        "config.yml": ("Context and prompts", "system_prompt: Help users with planning"),
        "settings.json": ("Tool permissions", '{"allowedTools":["read"]}'),
        "policy.py": ("Guardrails", "if tool_name not in allowed_tools:\n    raise ValueError()"),
        "tests/test_answers.py": ("Agent evaluation", "assert agent_output == expected"),
        "tests/test_runner.py": ("Agent execution", "assert agent.run(task) == expected"),
        ".github/workflows/agent.yml": (
            "Agent execution",
            "steps:\n  - run: |\n      codex exec task\n",
        ),
        "checks.sh": ("Agent evaluation", "promptfoo eval -c suite.yaml"),
        "client.py": ("Tool permissions", "agent.run(task, tools=[read])"),
    }
    for name, text in {**ordinary, **{k: v[1] for k, v in detected.items()}}.items():
        path = f.project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    rows = {
        str(Path(i["absolute"]).relative_to(f.project)): i
        for i in f.app.agent_configuration()["items"]
        if i["classification"] == "Harness improvement" and i["origin"] == "Project"
    }
    assert set(rows) == set(detected)
    for name, (role, code) in detected.items():
        item = rows[name]
        match = next(m for m in item["controls"] if m["role"] == role)
        assert match["reason"] and 1 <= match["line"] <= match["end"] <= len(code.splitlines())
        detail = f.app.configuration_detail(item["id"])
        assert detail["behavior"] and not detail["source"]
    assert not f.calls
    key = f.app.register_harness(f.project / "runner.py")
    item = next(i for i in f.app.agent_configuration()["items"] if i.get("harness") == key)
    assert item["origin"] == "Registered" and not item["controls"]


def test_builtin_harnesses_in_installation_and_checkout(workspace):
    def harnesses():
        return {
            Path(item["absolute"]).name
            for item in workspace.app.agent_configuration()["items"]
            if item["classification"] == configuration.HARNESS
        }

    expected = {"discovery.md", "integrity.md", "self-improvement.md"}
    assert harnesses() == expected
    checkout = workspace.project / "obo"
    shutil.copytree(guidance.ROOT, checkout / "agent")
    shutil.copytree(guidance.ROOT.parent / "evaluation", checkout / "evaluation")
    for module in (
        "terminal.py",
        "model.py",
        "codex.py",
        "contracts.py",
        "benchmark.py",
        "comparison.py",
        "improvements.py",
        "composition.py",
    ):
        shutil.copyfile(guidance.ROOT.parent / module, checkout / module)
    assert harnesses() == expected
    workspace.app.register_harness(checkout / "composition.py")
    assert harnesses() == expected | {"composition.py"}


def test_obo_agent_controls(workspace):
    f = workspace
    root = Path(__file__).resolve().parents[1]
    for name in (
        "obo/codex.py",
        "obo/model.py",
        "obo/benchmark.py",
        "obo/verification.py",
        "tests/test_window.py",
        ".github/workflows/desktop.yml",
    ):
        path = f.project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((root / name).read_bytes())
    rows = {
        a["name"]: a
        for a in f.app.agent_configuration()["items"]
        if a["classification"] == "Harness improvement" and a["origin"] == "Project"
    }
    assert set(rows) == {"codex.py", "model.py", "benchmark.py"}
    assert "Agent evaluation" in rows["benchmark.py"]["purpose"]
    assert "Context and prompts" in rows["model.py"]["purpose"]
    item = rows["codex.py"]
    controls = {m["role"]: m for m in item["controls"]}
    assert set(controls) == {"Tool permissions", "Agent execution"}
    match = controls["Tool permissions"]
    assert not f.app.configuration_detail(item["id"])["source"]
    lines = (f.project / "obo/codex.py").read_text().splitlines()
    assert "--sandbox" in "\n".join(lines[match["line"] - 1 : match["end"]])


def test_obo_checkout_uses_editable_markdown_and_isolates_runtime(workspace):
    f = workspace
    folder = f.project / "obo/agent"
    shutil.copytree(guidance.ROOT, folder)
    for module in (
        "discovery.py",
        "discussion.py",
        "model.py",
        "codex.py",
        "benchmark.py",
        "terminal.py",
        "app.py",
    ):
        shutil.copyfile(guidance.ROOT.parent / module, folder.parent / module)

    def documents():
        items = f.app.agent_configuration()["items"]
        return {item["name"]: item for item in items if item["origin"] == "Project"}

    items = documents()
    assert all(item["absolute"].endswith(".md") for item in items.values())
    assert not any(
        item["origin"] == "Obo built-in" for item in f.app.agent_configuration()["items"]
    )
    assessment = items["Discovery assessment"]
    detail = f.app.configuration_detail(assessment["id"])
    assert detail["writable"] and detail["rendered"] == discovery.ASSESS_PROMPT
    assert detail["source"].startswith("{{instructions/discovery-scope.md}}")
    scope = items["Discovery scope"]
    path = Path(scope["absolute"])
    before = path.read_text()
    draft = "Checkout-specific guidance.\n" + before
    plan = f.app.preview_configuration(scope["id"], scope["sha256"], draft)
    f.app.save_configuration(plan["token"])
    assert path.read_text() == draft
    items = documents()
    assert f.app.configuration_detail(assessment["id"])["rendered"].startswith(draft)
    assert not discovery.ASSESS_PROMPT.startswith(draft)
    scope = items["Discovery scope"]
    plan = f.app.preview_configuration(scope["id"], scope["sha256"], None)
    f.app.save_configuration(plan["token"])
    assert path.read_text() == before
    documents()
    path.write_text("{{../../outside.md}}")
    with pytest.raises(Problem, match="Source changed"):
        f.app.configuration_detail(assessment["id"])
    assert f.app.agent_configuration()["warnings"]
    assert f.app.configuration_detail(assessment["id"])["rendered"] is None
    assert not f.calls


def test_order_and_preview_assembled_draft(workspace):
    pw = pytest.importorskip("playwright.sync_api")
    folder = workspace.project / "obo/agent"
    shutil.copytree(guidance.ROOT, folder)
    bridge = Bridge(workspace.app, lambda *args: None)
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, bridge.invoke)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        click("Settings")
        click("Agent files")
        click("System prompts")
        page.locator(".configuration aside").get_by_text("New skill draft", exact=True).click()
        click("Edit")
        page.get_by_text("Change section order", exact=True).click()
        page.get_by_label("Add shared section").select_option(label="Discovery scope")
        click("Move section 2 up")
        source = page.get_by_label("Configuration source")
        assert source.input_value().startswith("{{instructions/discovery-scope.md}}\nDraft")
        click("Preview diff")
        page.get_by_text("View assembled candidate", exact=True).click()
        pw.expect(page.locator(".candidatePrompt")).to_contain_text("Only highlight concrete")
        click("Back to edit")
        source.fill("A sentence that ends with the\n" + source.input_value())
        click("Preview diff")
        pw.expect(page.get_by_role("button", name="Save", exact=True)).to_be_disabled()
        assert (
            "{{instructions/discovery-scope.md}}"
            not in (folder / "system-prompts/skill-draft.md").read_text()
        )
        browser.close()

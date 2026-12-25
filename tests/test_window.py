"""Run after npm run build, with Playwright and Chromium installed."""

import json
import os
from pathlib import Path

import pytest

from obo.desktop import Bridge, document

from .support import (
    NEW,
    OLD,
    Fixture,
    LibraryFixture,
    conversation,
    diagnosis,
    project,
    upstream_change,
)

playwright = pytest.importorskip("playwright.sync_api")


@pytest.mark.skipif(not Path("obo/assets/app.js").exists(), reason="Build UI first")
def test_window(tmp_path, monkeypatch):
    fixture = Fixture(tmp_path)
    fixture.file.write_text(
        fixture.file.read_text().replace(
            "Build the release SBOM.", "<img src=x onerror=alert(1)> Write another file."
        )
    )
    rules = fixture.project / "AGENTS.md"
    rules.write_text("Always preserve the separate vulnerability scan.")
    user = tmp_path / "account/.agents/skills"
    user.mkdir(parents=True)
    (user / "release").symlink_to(fixture.path.parent)
    alternate = tmp_path / "other-sessions"
    alternate.mkdir()
    (tmp_path / "codex").mkdir()
    (tmp_path / "codex/sessions").symlink_to(fixture.source)
    choices = iter([alternate, fixture.path.parent])
    extras = [tmp_path / "team", tmp_path / "tools"]
    for folder in extras:
        folder.mkdir()
        (folder / "SKILL.md").write_bytes(fixture.path.read_bytes())

    def pick(*, multiple=False):
        return list(map(str, extras)) if multiple else str(next(choices))

    bridge = Bridge(fixture.app, pick)
    errors = []
    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        # Keep the inventory deterministic even if the test host has custom skills.
        monkeypatch.setenv("HOME", str(tmp_path / "account"))
        monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
        monkeypatch.chdir(fixture.path.parent)
        page = browser.new_page(viewport={"width": 1240, "height": 800})
        page.set_default_timeout(4000)
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.expose_function("invoke", bridge.invoke)
        page.set_content(document())
        page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                           dispatchEvent(new Event("pywebviewready"))}""")

        def click(name):
            page.get_by_role("button", name=name, exact=True).first.click()

        def screenshot(name):
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / (name + ".png"))

        try:
            page.get_by_text("Set up Obo").wait_for()
            screenshot("setup")
            for index, expected in enumerate([fixture.project, fixture.source, fixture.skills]):
                assert page.locator(".path code").nth(index).text_content() == str(expected)
            assert page.get_by_label("Skill scope").input_value() == "project"
            assert not fixture.app.config and not fixture.app.report
            page.locator('[data-picker="source"]').click()
            page.get_by_text(str(alternate), exact=True).wait_for()
            page.locator(".path").nth(1).get_by_text("Use default").click()
            page.get_by_text(str(fixture.source), exact=True).wait_for()
            click("Remove review folder")
            page.get_by_text("No review folder selected").wait_for()
            page.locator(".path").nth(2).get_by_text("Use default").click()
            page.get_by_text(str(fixture.skills), exact=True).wait_for()
            page.get_by_role("heading", name="Skill directories", exact=True).wait_for()
            click("Add skill directories")
            for folder in extras:
                page.get_by_text(str(folder), exact=True).wait_for()
            screenshot("skill-directories")
            page.get_by_label("Model connection").select_option("api")
            page.get_by_label("Chat Completions URL").fill(
                "http://127.0.0.1:9981/v1/chat/completions"
            )
            page.get_by_label("Model ID").fill("test")
            click("Save and index")
            click("Settings")
            for folder in extras:
                page.get_by_text(str(folder), exact=True).wait_for()
                click("Remove " + str(folder))
            page.get_by_text("Personal and system folders").click()
            page.locator('[data-picker="plugins"]').click()
            page.get_by_text(str(fixture.path.parent), exact=True).wait_for()
            click("Save and index")
            click("Settings")
            page.get_by_text("Personal and system folders").click()
            page.get_by_text(str(fixture.path.parent), exact=True).wait_for()
            click("Clear override")
            click("Save and index")
            click("Conversations")
            click("Skill context")
            page.get_by_text("What could have shaped this turn?").wait_for()
            screenshot("inventory")
            page.get_by_label("Filter sources").select_option("Instructions")
            page.locator("aside .result").filter(has_text="AGENTS.md").click()
            page.get_by_text("Always preserve the separate vulnerability scan.").wait_for()
            assert not page.get_by_text("Preview request").count()
            page.get_by_label("Your assessment").select_option("Followed")
            page.wait_for_function(
                """document.querySelector('[aria-label="Your assessment"]').value === 'Followed'"""
            )
            screenshot("instructions")
            click("Conversations")
            page.get_by_label("Search conversations").fill("spdx-json")
            click("Search")
            page.locator("main mark").first.wait_for()
            assert not page.locator("img").count()
            page.locator(".turn").nth(1).get_by_text("Select", exact=True).click()
            page.locator(".turn").nth(2).get_by_text("Select", exact=True).click()
            screenshot("conversation")
            click("Review skill")
            page.get_by_text("What could have shaped this turn?").wait_for()
            page.locator("aside .result").filter(has_text="release/SKILL.md").click()
            page.get_by_text("Source and version").click()
            page.get_by_text("Linked from", exact=False).first.wait_for()
            page.get_by_text("Standing rule for this project").click()
            screenshot("skill")
            click("Preview request")
            click("Back")
            assert not fixture.calls
            click("Preview request")
            click("Analyse")
            page.get_by_text("Proposed change").wait_for()
            screenshot("proposal")
            assert len(fixture.calls) == 1
            click("Accept")
            page.get_by_role("button", name="Apply", exact=True).wait_for()
            assert OLD in fixture.path.read_text()
            click("Apply")
            page.get_by_role("button", name="Undo").wait_for()
            assert NEW in fixture.path.read_text()
            page.get_by_label("Outcome").select_option("worked")
            page.get_by_placeholder("Observation").fill("Checked in a fresh session.")
            click("Save outcome")
            page.get_by_text("Follow-up · worked").wait_for()
            click("Undo")
            page.get_by_text("undone", exact=True).first.wait_for()
            assert OLD in fixture.path.read_text()
            assert not errors
        except Exception as exc:
            screenshot("failure")
            raise AssertionError((page.locator("body").inner_text()[-800:], errors)) from exc
        finally:
            browser.close()
            fixture.app.close()


@pytest.mark.skipif(not Path("obo/assets/app.js").exists(), reason="Build UI first")
def test_subscription_settings_and_preview(tmp_path, monkeypatch):
    fixture = Fixture(tmp_path)
    lines = fixture.file.read_text().splitlines()
    lines.insert(
        6,
        json.dumps(
            {
                "type": "event_msg",
                "payload": {
                    "type": "exec_command_end",
                    "command": ["cat", str(fixture.path)],
                    "exit_code": 0,
                },
            }
        ),
    )
    fixture.file.write_text("\n".join(lines) + "\n")
    fixture.setup("shared")
    other = fixture.skills / "audit/SKILL.md"
    other.parent.mkdir()
    other.write_text(fixture.path.read_text().replace("name: release", "name: audit"))
    fixture.git("add", str(other))
    cli = tmp_path / "codex"
    cli.write_text("#!/bin/sh\necho 'Logged in using ChatGPT' >&2\n")
    cli.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    bridge = Bridge(fixture.app, lambda: None)
    try:
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page(viewport={"width": 1240, "height": 800})
            page.set_default_timeout(4000)
            page.expose_function("invoke", bridge.invoke)
            page.set_content(document())
            page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                            dispatchEvent(new Event("pywebviewready"))}""")

            def click(name):
                page.get_by_role("button", name=name, exact=True).first.click()

            click("Conversations")
            page.locator(".turn").first.wait_for()
            click("Settings")
            selector = page.get_by_label("Model connection")
            assert selector.input_value() == "api"
            selector.select_option("codex")
            page.get_by_text("Signed in with ChatGPT.", exact=True).wait_for()
            assert not page.get_by_label("Chat Completions URL").count()
            click("Save and index")
            page.locator(".status").get_by_text("Codex subscription").wait_for()
            click("Settings")
            assert selector.input_value() == "codex"
            selector.select_option("off")
            click("Close")
            click("Skills")
            page.locator("aside .result").filter(has_text="audit/SKILL.md").click()
            click("Find related turns")
            page.get_by_text("No related replies found").wait_for()
            assert not page.locator("aside .result:visible").count()
            click("Show all turns")
            page.locator(".caption", has_text="Recent turns").wait_for()
            click("Skills")
            page.locator("aside .result").filter(has_text="release/SKILL.md").click()
            click("Find related turns")
            page.locator(".caption", has_text="Related turns · 1").wait_for()
            assert "File read · L7" in page.locator("aside .result:visible").inner_text()
            assert "spdx-json" in page.locator("aside .result:visible").inner_text()
            assert "Context" in page.locator(".turn").first.inner_text()
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / "related.png")
            fixture.path.write_text(fixture.path.read_text() + "\nUpdated instructions.\n" * 60)
            page.locator(".turn.focused").get_by_text("Select", exact=True).click()
            click("Review skill")
            page.get_by_role("heading", name="release", exact=True).wait_for()
            assert "audit/SKILL.md" in page.locator("aside .result:visible").first.inner_text()
            assert "Updated instructions." in page.locator("main .paper > pre").inner_text()
            playwright.expect(page.get_by_text("Selected evidence · 1")).to_be_in_viewport()
            question = page.get_by_text("Would clearer instructions have changed the response?")
            playwright.expect(question).to_be_in_viewport(timeout=1000)
            context = page.locator(".reviewContext").inner_text()
            assert "You selected release" in context
            assert "Build the Obo release SBOM with Trivy." in context
            assert "File read at line 7" in page.locator(".cite").inner_text()
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / "shared-review.png")
            page.get_by_text("Check a standing rule for this project · diagnosis only").click()
            click("Preview request")
            dialog = page.get_by_role("dialog")
            assert "Diagnosis only" in dialog.inner_text()
            assert "Codex subscription" in dialog.inner_text()
            assert "Updated instructions." in dialog.inner_text()
            assert "API use" not in dialog.inner_text()
            click("Back")
            click("Skip review")
            page.get_by_text("0 selected", exact=True).wait_for()
            assert not fixture.app.reviews() and not fixture.calls
            click("Select")
            click("Review skill")
            page.get_by_text("What could have shaped this turn?").wait_for()
            page.locator("aside .result").filter(has_text="release/SKILL.md").click()
            assert "Use unknown" in page.locator(".cite").inner_text()
            click("Browse conversations")
            fixture.path.unlink()
            click("Review skill")
            page.get_by_text("What could have shaped this turn?").wait_for()
            assert not fixture.calls
            browser.close()
    finally:
        fixture.app.close()


def deployment_projects(tmp_path, monkeypatch):
    from .support import CONNECTION

    monkeypatch.setenv("HOME", str(tmp_path / "account"))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    user = Path.home() / ".agents/skills"
    user.mkdir(parents=True)
    f = Fixture(tmp_path)
    for name in ("kitted-adr", "kitted-commits", "kitted-python", "kitted-tickets"):
        path = f.skills / name / "SKILL.md"
        path.parent.mkdir()
        path.write_text(f.path.read_text().replace("name: release", "name: " + name))
        if name in ("kitted-adr", "kitted-commits"):
            (user / name).symlink_to(path.parent)
    f.git("add", ".")
    f.setup()
    f.app.configure("project", CONNECTION, True)
    for name in ("petai", "obo", "api"):
        project = tmp_path / name
        links = project / ".agents/skills"
        links.mkdir(parents=True)
        (links / "release").symlink_to(f.path.parent)
        (links / "tickets").symlink_to(f.skills / "kitted-tickets")
        if name != "api":
            (links / "python").symlink_to(f.skills / "kitted-python")
        f.app.choose("project", project)
        f.app.choose("source", f.source)
        f.app.choose("skills", f.skills)
        f.app.configure("shared", CONNECTION, True)
    f.app.switch(str(f.project))
    return f


@pytest.mark.skipif(not Path("obo/assets/app.js").exists(), reason="Build UI first")
def test_deployments_and_review_navigation(tmp_path, monkeypatch):
    with playwright.sync_playwright() as pw:
        # Resolve the browser from the runner's cache before isolating Obo's home.
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        f = deployment_projects(tmp_path, monkeypatch)
        bridge = Bridge(f.app, lambda: None)
        try:
            page = browser.new_page(viewport={"width": 1240, "height": 800})
            page.set_default_timeout(5000)
            page.expose_function("invoke", bridge.invoke)
            page.set_content(document())
            page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                           dispatchEvent(new Event("pywebviewready"))}""")

            def click(name):
                page.get_by_role("button", name=name, exact=True).first.click()

            click("Conversations")
            page.locator(".turn").first.wait_for()
            click("Select")
            click("Deployments")
            table = page.get_by_role("table", name="Skill installations")
            table.get_by_text("release", exact=True).click()
            page.get_by_text("This file is installed in 3 of 4 saved projects.").wait_for()
            assert table.get_by_text("Personal", exact=True).count() == 8
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / "deployments.png")
            page.get_by_label("Filter deployments").fill("release")
            assert table.locator("tbody tr").count() == 1
            page.get_by_label("Deployment group").select_option("No installation")
            click("Clear filters")
            click("Open in Skills")
            page.get_by_text("Selected evidence · 1").wait_for()
            click("Check project impact")
            page.locator(".deploymentDetail h2", has_text="release").wait_for()
            page.set_viewport_size({"width": 940, "height": 660})
            assert page.locator("nav").evaluate("el => el.scrollWidth <= el.clientWidth")
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / "narrow.png")
            f.path.write_text(f.path.read_text() + "\nNew local rule.")
            click("Open in Skills")
            page.get_by_role("alert").get_by_text("The skill changed.", exact=False).wait_for()
            click("Dismiss")
            click("Refresh")
            page.get_by_text("Modified", exact=False).first.wait_for()
            page.get_by_label("Active project").select_option(str(tmp_path / "api"))
            table.get_by_text("kitted-python", exact=True).click()
            click("Link to project…")
            modal = page.get_by_role("dialog")
            destination = tmp_path / "api/.agents/skills/kitted-python"
            assert str(destination) in modal.inner_text()
            click("Cancel")
            assert not destination.is_symlink()
            click("Link to project…")
            click("Create link")
            page.get_by_role("button", name="Remove project link…").wait_for()
            assert destination.resolve() == f.skills / "kitted-python"
            click("Remove project link…")
            click("Remove link")
            page.get_by_role("button", name="Link to project…").wait_for()
            assert not destination.is_symlink() and (f.skills / "kitted-python").is_dir()
            page.get_by_label("Active project").select_option(str(f.project))
            table.get_by_text("release", exact=True).click()
            click("Find related turns")
            page.locator(".caption", has_text="Related turns").wait_for()
            assert not f.calls
        finally:
            browser.close()
            f.app.close()


@pytest.mark.skipif(not Path("obo/assets/app.js").exists(), reason="Build UI first")
def test_register_link_and_fast_forward_library(tmp_path, monkeypatch):
    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        monkeypatch.setenv("HOME", str(tmp_path / "account"))
        monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
        f = LibraryFixture(tmp_path)
        root = project(f, "consumer")
        bridge = Bridge(f.app, lambda: str(f.repo))
        page = browser.new_page(viewport={"width": 940, "height": 660})
        page.set_default_timeout(5000)
        page.expose_function("invoke", bridge.invoke)
        page.set_content(document())
        page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                           dispatchEvent(new Event("pywebviewready"))}""")

        def click(name):
            page.get_by_role("button", name=name, exact=True).first.click()

        def screenshot(name):
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / (name + ".png"))

        try:
            click("Settings")
            click("Register checkout")
            dialog = page.get_by_role("dialog")
            dialog.get_by_text(str(f.repo / "skills"), exact=True).wait_for()
            screenshot("registered-settings")
            click("Close")
            click("Settings")
            dialog.get_by_text(str(f.repo / "skills"), exact=True).wait_for()
            click("Close")
            click("Deployments")
            click("Git libraries")
            assert not dialog.get_by_text("Register checkout", exact=True).count()
            dialog.get_by_text("1 skill", exact=True).wait_for()
            assert dialog.evaluate("""el => {
                const rect = el.getBoundingClientRect()
                return el.contains(document.elementFromPoint(rect.x + 50, rect.y + 50))
            }""")
            screenshot("libraries")
            click("Show skills")
            assert page.get_by_role("table").locator("tbody tr").count() == 1
            click("Read instructions")
            page.locator(".libraryPreview").get_by_text(
                "Generate the release SBOM.", exact=False
            ).wait_for()
            screenshot("library-skill")
            click("Link to project…")
            click("Create link")
            page.get_by_role("button", name="Remove project link…").wait_for()
            destination = root / ".agents/skills/release/SKILL.md"
            assert destination.resolve() == f.source_file
            old = destination.read_text()
            upstream_change(f)
            click("Git libraries")
            click("Check for updates")
            dialog.get_by_text(str(root), exact=True).wait_for()
            dialog.get_by_text("skills/release/SKILL.md", exact=True).wait_for()
            screenshot("update")
            click("Back")
            assert destination.read_text() == old
            click("Check for updates")
            click("Fast-forward checkout")
            dialog.get_by_text("Updated agent-kit", exact=False).wait_for()
            assert destination.read_text() == f.path.read_text() != old
            click("Unregister…")
            click("Unregister")
            dialog.get_by_text("Registration removed", exact=False).wait_for()
            click("Close")
            assert destination.is_file() and not f.calls
        except Exception:
            screenshot("library-error")
            raise
        finally:
            browser.close()
            f.app.close()


@pytest.mark.skipif(not Path("obo/assets/app.js").exists(), reason="Build UI first")
def test_discoveries_open_locally_and_investigate_only_on_approval(tmp_path):
    f = Fixture(tmp_path)
    f.file.unlink()
    conversation(f, "first", skill=f.path)
    f.setup()

    def send(settings, data):
        f.calls.append(data)
        return diagnosis(settings, data)

    f.app.sender = send
    bridge = Bridge(f.app, lambda: None)
    try:
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page(viewport={"width": 1240, "height": 800})
            page.set_default_timeout(3000)
            page.clock.install()
            page.expose_function("invoke", bridge.invoke)
            page.set_content(document())
            page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                           dispatchEvent(new Event("pywebviewready"))}""")

            def click(name):
                page.get_by_role("button", name=name, exact=True).click()

            page.get_by_role("heading", name="Discoveries").wait_for()
            page.get_by_text("No recurring corrections").wait_for()
            conversation(f, "second", skill=f.path)
            page.clock.fast_forward(301000)
            page.get_by_text("2 conversations", exact=True).first.wait_for()
            page.get_by_text("File read · L3").first.wait_for()
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / "discoveries.png")
            assert not f.calls
            click("Dismiss pattern")
            page.get_by_text("No recurring corrections").wait_for()
            click("Dismissed")
            click("Restore pattern")
            click("Inbox")
            page.get_by_role("checkbox", name="Include example").first.uncheck()
            click("Preview analysis")
            dialog = page.get_by_role("dialog")
            assert dialog.inner_text().count("pip install pytest") == 1
            click("Back")
            assert not f.calls
            click("Preview analysis")
            click("Analyse")
            page.get_by_text("Repeated package manager preference").wait_for()
            assert len(f.calls) == 1
            page.set_viewport_size({"width": 940, "height": 660})
            assert page.locator("nav").evaluate("el => el.scrollWidth <= el.clientWidth")
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / "discovery-narrow.png")
            click("Review skill")
            page.get_by_role("heading", name="release", exact=True).wait_for()
            page.get_by_text("Selected evidence · 3").wait_for()
            assert len(f.calls) == 1
            browser.close()
    finally:
        f.app.close()

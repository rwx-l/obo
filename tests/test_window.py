"""Run after npm run build, with Playwright and Chromium installed."""

import json
import os
from pathlib import Path

import pytest

from obo.common import Problem
from obo.desktop import Bridge, document

from .support import (
    NEW,
    OLD,
    PACKAGE_ASSESSMENT,
    SKILL_ASSESSMENT,
    Fixture,
    LibraryFixture,
    conversation,
    diagnosis,
    git,
    local_ssh,
    package_pattern,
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
    worktree = tmp_path / "worktree"
    fixture.git("worktree", "add", "--detach", "-q", str(worktree))
    external = user / "external/SKILL.md"
    external.parent.mkdir()
    external.write_text(fixture.path.read_text().replace("name: release", "name: external"))
    lines = fixture.file.read_text().splitlines()
    lines.insert(
        6,
        json.dumps(
            {
                "type": "event_msg",
                "payload": {
                    "type": "exec_command_end",
                    "command": ["cat", str(external)],
                    "exit_code": 0,
                },
            }
        ),
    )
    fixture.file.write_text("\n".join(lines) + "\n")
    choices = iter([alternate, worktree, fixture.skills, external.parent])
    extras = [tmp_path / "team", tmp_path / "tools"]
    for folder in extras:
        folder.mkdir()
        (folder / "SKILL.md").write_bytes(fixture.path.read_bytes())

    batches = iter([[fixture.project], extras])

    def pick(*, multiple=False):
        return list(map(str, next(batches))) if multiple else str(next(choices))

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
            for index, expected in enumerate([fixture.project, fixture.source]):
                assert page.locator(".path code").nth(index).text_content() == str(expected)
            assert (
                not page.get_by_label("Skill scope").count()
                and not page.get_by_text("Review folder").count()
            )
            assert not fixture.app.config and not fixture.app.report
            page.locator('[data-picker="source"]').click()
            page.get_by_text(str(alternate), exact=True).wait_for()
            page.locator(".path").nth(1).get_by_text("Use default").click()
            page.get_by_text(str(fixture.source), exact=True).wait_for()
            click("Add local folder")
            page.locator(".skillDirectories summary").filter(has_text="project").click()
            page.get_by_text(str(fixture.skills), exact=True).wait_for()
            page.get_by_role("heading", name="Registered skill sources").wait_for()
            page.get_by_role("button", name="Add repository", exact=True).wait_for()
            assert not page.get_by_text("Read-only discovery").count()
            assert not page.locator('[data-picker="extra"]').count()
            worktrees = (
                page.locator(".path")
                .filter(has_text="Project")
                .get_by_text("Additional Git worktrees")
            )
            worktrees.click()
            click("Add worktree")
            page.get_by_text(str(worktree), exact=True).wait_for()
            worktrees.click()
            assert not page.get_by_text("Advanced settings", exact=True).count()
            assert not page.get_by_label("Inspect other Codex instructions").count()
            screenshot("skill-directories")
            page.get_by_label("Model connection").select_option("api")
            page.get_by_label("Chat Completions URL").fill(
                "http://127.0.0.1:9981/v1/chat/completions"
            )
            page.get_by_label("Model ID").fill("test")
            click("Save and index")
            click("Settings")
            worktrees.click()
            page.get_by_text(str(worktree), exact=True).wait_for()
            click("Clear worktrees")
            page.get_by_text(str(worktree), exact=True).wait_for(state="detached")
            click("Save and index")
            page.get_by_role("dialog").wait_for(state="detached")
            assert not fixture.app.config["worktrees"]
            click("More")
            click("Conversations")
            click("Skill context")
            page.get_by_text("What could have shaped this turn?").wait_for()
            screenshot("inventory")
            click("Inspect external instructions")
            page.get_by_label("Filter sources").select_option("External instructions")
            page.locator("aside .result").filter(has_text="external/SKILL.md").click()
            page.get_by_role("heading", name="Current instructions").wait_for()
            click("Overview")
            click("Hide external instructions")
            page.get_by_role("button", name="Inspect external instructions").wait_for()
            page.get_by_label("Filter sources").select_option("Instructions")
            page.locator("aside .result").filter(has_text="AGENTS.md").click()
            page.get_by_text("Always preserve the separate vulnerability scan.").wait_for()
            assert not page.get_by_text("Preview request").count()
            page.get_by_label("Your assessment").select_option("Followed")
            page.wait_for_function(
                """document.querySelector('[aria-label="Your assessment"]').value === 'Followed'"""
            )
            screenshot("instructions")
            click("More")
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
            click("Inspect external instructions")
            page.get_by_role("button", name="Hide external instructions").wait_for()
            page.locator("aside .result").filter(has_text="release/SKILL.md").click()
            page.get_by_text("Source and version").click()
            page.get_by_text("Linked from", exact=False).first.wait_for()
            page.get_by_text("Standing rule for all linked projects").click()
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
            click("More")
            click("Conversations")
            click("Skill context")
            click("external · File read")
            page.get_by_text("Transcript paths are never opened directly.", exact=False).wait_for()
            click("Register with Obo")
            page.get_by_role("dialog").get_by_text(str(external), exact=True).wait_for()
            screenshot("register-observed")
            click("Choose folder and register")
            page.get_by_role("alert").filter(has_text="does not contain").wait_for()
            click("Choose folder and register")
            page.get_by_text("Review available", exact=True).wait_for()
            assert str(external.parent) in fixture.app.library_folders()
            assert len(fixture.calls) == 1
            click("Settings")
            click("Add local folder")
            for folder in extras:
                page.locator(".skillDirectories summary").filter(has_text=folder.name).click()
                page.locator(".skillDirectories").get_by_text(str(folder), exact=True).wait_for()
            click("Close")
            click("More")
            click("Agent Configuration")
            click("Skills")
            page.locator(".configuration .result").filter(has_text="team/SKILL.md").click()
            click("Open in Skills")
            page.get_by_label("Filter sources").select_option("Registered")
            page.locator("aside .result").filter(has_text=str(extras[0])).click()
            page.get_by_text("Local directory", exact=True).wait_for()
            assert page.get_by_role("button", name="Preview request").count()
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
    fixture.setup()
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

            click("More")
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
            click("More")
            click("Agent Configuration")
            click("Skills")
            page.locator(".configuration .result").filter(has_text="audit/SKILL.md").click()
            click("Open in Skills")
            click("Find related turns")
            page.get_by_text("No related replies found").wait_for()
            assert not page.locator("aside .result:visible").count()
            click("Show all turns")
            page.locator(".caption", has_text="Recent turns").wait_for()
            click("More")
            click("Agent Configuration")
            click("Skills")
            page.locator(".configuration .result").filter(has_text="release/SKILL.md").click()
            click("Open in Skills")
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
                page.screenshot(path=Path(directory) / "diagnosis-review.png")
            page.get_by_text("I’m unsure whether this skill applies · diagnosis only").click()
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
        f.app.configure(CONNECTION)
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

            click("More")
            click("Conversations")
            page.locator(".turn").first.wait_for()
            click("Select")
            click("More")
            click("Deployments")
            table = page.get_by_role("table", name="Skill installations")
            table.get_by_text("release", exact=True).click()
            page.get_by_text("This file is installed in 3 of 4 saved projects.").wait_for()
            assert not table.get_by_text("Personal", exact=True).count()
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
def test_add_repository_in_settings_preserves_unsaved_directories(tmp_path, monkeypatch):
    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        monkeypatch.setenv("HOME", str(tmp_path / "account"))
        monkeypatch.delenv("XDG_DATA_HOME", raising=False)
        default = Path.home() / ".local/share/obo/repos"
        monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
        f = LibraryFixture(tmp_path)
        local_ssh(monkeypatch, f.project)
        Path.home().mkdir(exist_ok=True)
        git(
            tmp_path,
            "config",
            "--global",
            "url.git@example.invalid:team/.insteadOf",
            "https://github.com/example/",
        )
        url = "https://skills.sh/example/toolkit/release"
        parent = tmp_path / "repos"
        parent.mkdir()
        checkout = parent / "toolkit"
        worktree = tmp_path / "additional"
        git(f.project, "worktree", "add", "--detach", "-q", str(worktree))
        folders = iter([worktree, parent, parent])
        bridge = Bridge(f.app, lambda: str(next(folders)))
        page = browser.new_page(viewport={"width": 940, "height": 660})
        page.set_default_timeout(4000)
        page.expose_function("invoke", bridge.invoke)
        page.set_content(document())
        page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                           dispatchEvent(new Event("pywebviewready"))}""")

        def click(name):
            page.get_by_role("button", name=name, exact=True).first.click()

        try:
            click("Settings")
            worktrees = page.get_by_text("Additional Git worktrees")
            worktrees.click()
            click("Add worktree")
            saved_folder = page.get_by_text(str(worktree), exact=True)
            saved_folder.wait_for()
            click("Add repository")
            page.get_by_text(str(default), exact=True).wait_for()
            page.get_by_label("Repository URL").fill("file:///untrusted")
            click("Preview checkout")
            page.get_by_role("alert").filter(has_text="HTTPS or SSH").wait_for()
            page.get_by_label("Repository URL").fill(url)
            click("Preview checkout")
            page.get_by_text(str(default / "toolkit"), exact=True).wait_for()
            page.get_by_text("https://github.com/example/toolkit.git", exact=True).wait_for()
            click("Change location")
            page.get_by_text(str(checkout), exact=True).wait_for()
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / "repository-preview.png")
            click("Cancel")
            assert not checkout.exists() and not default.exists()
            click("Add repository")
            page.get_by_label("Repository URL").fill(url)
            click("Change location")
            click("Clone and register")
            registered = page.locator(".skillDirectories summary").filter(
                has_text="example/toolkit"
            )
            playwright.expect(registered).to_be_in_viewport(ratio=1)
            registered.get_by_text("via skills.sh").wait_for()
            registered.get_by_role("img", name="GitHub").wait_for()
            path = page.get_by_text(str(checkout / "skills"), exact=True)
            assert not path.is_visible()
            registered.click()
            path.wait_for()
            page.get_by_text("https://github.com/example/toolkit.git", exact=True).wait_for()
            worktrees.click()
            saved_folder.wait_for()
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / "repository-added.png")
            click("Close")
            click("Settings")
            registered.wait_for()
            worktrees.click()
            assert not saved_folder.count()
            click("Close")
            click("More")
            click("Deployments")
            click("Skill sources")
            page.get_by_role("dialog").get_by_text("via skills.sh").wait_for()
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
        bridge = Bridge(f.app, lambda *, multiple: [str(f.repo)])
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
            click("Add local folder")
            dialog = page.get_by_role("dialog")
            dialog.locator("summary").filter(has_text="agent-kit").click()
            dialog.get_by_text(str(f.repo / "skills"), exact=True).wait_for()
            screenshot("registered-settings")
            click("Close")
            click("Settings")
            dialog.locator("summary").filter(has_text="agent-kit").click()
            dialog.get_by_text(str(f.repo / "skills"), exact=True).wait_for()
            click("Close")
            click("More")
            click("Deployments")
            click("Skill sources")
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
            click("Skill sources")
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

    fail_once = True

    def send(settings, data):
        nonlocal fail_once
        if fail_once:
            fail_once = False
            raise Problem("API rate limit reached. Wait before trying again.")
        f.calls.append(data)
        if "exchanges" in json.loads(data["messages"][1]["content"]):
            return package_pattern(data, SKILL_ASSESSMENT)
        return {**diagnosis(settings, data), "classification": "Skill improvement"}

    f.app.sender = send
    bridge = Bridge(f.app, lambda: str(f.project))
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

            page.get_by_role("heading", name="Discoveries", exact=True).wait_for()
            nav = page.get_by_role("navigation")
            assert nav.get_by_role("button", name="Conversations").count() == 0
            click("More")
            nav.get_by_role("button", name="Improvement history").wait_for()
            assert not nav.get_by_role("button", name="Skills", exact=True).count()
            nav.get_by_role("button", name="Agent Configuration").wait_for()
            page.keyboard.press("Escape")
            page.get_by_role("button", name="Review 1 pending exchange").wait_for()
            conversation(f, "second", skill=f.path)
            page.clock.fast_forward(301000)
            page.get_by_role("button", name="Review 2 pending exchanges").wait_for()
            assert not f.calls
            click("Review 2 pending exchanges")
            click("Preview discovery")
            dialog = page.get_by_role("dialog", name="Review model request")
            assert dialog.inner_text().count("pip install pytest") == 2
            click("Back")
            assert not f.calls
            click("Preview discovery")
            click("Analyse")
            warning = page.get_by_role("alert")
            warning.wait_for()
            assert "API rate limit" in warning.inner_text()
            page.get_by_text("Analysis failed", exact=True).wait_for()
            assert not page.get_by_role("progressbar").count()
            assert not page.get_by_text("0 of 2 analysed", exact=True).count()
            assert page.get_by_role("checkbox", checked=True).count() == 2
            click("Preview discovery")
            # Hold the bridge response while the webview continues to update.
            page.evaluate("""() => {
                window.pywebview.api.invoke = async (action,args) => {
                    if (action === "analyse_scan") {
                        await new Promise(resolve => {window.resumeScan = resolve})
                    }
                    return window.invoke(action,args)
                }
            }""")
            click("Analyse")
            page.get_by_role("progressbar", name="Request activity").wait_for()
            page.clock.fast_forward(3200)
            page.get_by_text("3s elapsed").wait_for()
            page.evaluate("window.resumeScan()")
            page.get_by_text("Analysed 2 exchanges. 1 new discovery.").wait_for()
            assert not page.get_by_text("2 of 2 analysed", exact=True).count()
            assert not page.get_by_role("progressbar").count()
            page.clock.fast_forward(10000)
            assert not page.get_by_text("1 new discovery.", exact=False).count()
            assert not page.get_by_role("button", name="Analysis history").count()
            click("Discovery options")
            click("Analysis history")
            history = page.get_by_role("dialog", name="Analysis history")
            history.get_by_text("2 of 2 analysed", exact=True).wait_for()
            history.get_by_text("1 pattern", exact=False).wait_for()
            history.get_by_text("API rate limit", exact=False).wait_for()
            history.get_by_role("button", name="Close").click()
            page.get_by_text("2 conversations", exact=True).first.wait_for()
            report = page.get_by_role("region", name="Discovery assessment")
            report.get_by_role("heading", name="Next action").wait_for()
            text_fields = {k: v for k, v in SKILL_ASSESSMENT.items() if isinstance(v, str)}
            playwright.expect(report.get_by_text(text_fields["next_step"])).to_be_visible()
            assert "pip install pytest" not in (report.text_content() or "")
            for value in text_fields.values():
                assert value in (report.text_content() or "")
            playwright.expect(report.get_by_text(text_fields["recommendation"])).to_be_visible()
            assert not page.get_by_role("checkbox", name="Include example").count()
            page.get_by_text("Supporting evidence", exact=True).click()
            evidence = page.locator(".inboxEvidence")
            assert evidence.locator(".example").count() == 2
            assert not evidence.get_by_role("checkbox").count()
            assert "of 2 selected" not in evidence.inner_text()
            page.get_by_text("pip install pytest", exact=True).first.wait_for()
            assert "compatibility jobs" not in page.locator(".results").first.inner_text()
            assert page.get_by_text("Cited in assessment").count() == 2
            page.get_by_text("File read · L3").first.wait_for()
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                evidence.locator("article").first.scroll_into_view_if_needed()
                page.screenshot(path=Path(directory) / "needs-assessment.png")
            click("Still an issue")
            step = page.get_by_role("textbox", name="Next action")
            step.fill(" ")
            assert page.get_by_role("button", name="Move to Suggested Improvements").is_disabled()
            step.fill("Use uv in the main installation job.")
            click("Move to Suggested Improvements")
            step = page.get_by_role("region", name="Confirmed improvement")
            step.get_by_role("heading", name="Recommended change").wait_for()
            playwright.expect(
                step.get_by_text("Use uv in the main installation job.")
            ).to_be_in_viewport()
            step.get_by_text(text_fields["observation"]).wait_for()
            step.get_by_role("heading", name="Problem").wait_for()
            click("Edit next step")
            editor = step.get_by_role("textbox", name="Next action")
            editor.fill(" ")
            assert page.get_by_role("button", name="Save next step").is_disabled()
            click("Cancel")
            click("Edit next step")
            updated = "Use uv only in nightly-ci.yml. Preserve the other jobs."
            editor.fill(updated)
            click("Save next step")
            step.get_by_text(updated).wait_for()
            search = page.get_by_role("searchbox")
            search.fill("NIGHTLY-CI")
            step.get_by_text(updated).wait_for()
            search.fill("")
            click("Discuss fix")
            dialog = page.get_by_role("dialog", name="Discuss fix")
            consent = dialog.get_by_role("checkbox", name="Include my saved next step", exact=False)
            assert not consent.is_checked()
            click("Preview request")
            preview = dialog.locator(".chatContext pre").last
            playwright.expect(preview).to_contain_text("examples")
            assert updated not in preview.inner_text()
            consent.check()
            playwright.expect(preview).to_contain_text(updated)
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / "inbox-consent.png")
            consent.uncheck()
            playwright.expect(preview).to_contain_text("examples")
            playwright.expect(preview).not_to_contain_text(updated)
            click("Close")
            assert not report.is_visible()
            assert not page.get_by_role("button", name="Dismiss pattern").count()
            assert not page.get_by_role("button", name="Diagnose separately…").count()
            assert not page.get_by_role("checkbox", name="Include example").count()
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / "discoveries.png")
            click("More actions")
            page.get_by_role("button", name="Dismiss pattern").wait_for()
            page.keyboard.press("Escape")
            reasoning = page.locator("summary", has_text="Reasoning and exceptions")
            reasoning.press("Enter")
            page.get_by_text("You confirmed the problem still exists.").wait_for()
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                reasoning.evaluate("el => el.scrollIntoView({block:'start'})")
                page.screenshot(path=Path(directory) / "reasoning-open.png")
            assert not page.get_by_role("checkbox", name="Include example").count()
            page.get_by_text("Supporting evidence", exact=True).click()
            assert not page.get_by_role("button", name="Diagnose separately…").count()
            evidence = page.locator(".inboxEvidence")
            assert evidence.locator(".example").count() == 2
            assert not evidence.get_by_role("checkbox").count()
            assert "of 2 selected" not in evidence.inner_text()
            click("More actions")
            page.get_by_role("button", name="Diagnose separately…").wait_for()
            click("Move back to Problems encountered")
            click("Still an issue")
            assert page.get_by_role("textbox", name="Next action").input_value() == updated
            click("Move to Suggested Improvements")
            step.get_by_role("heading", name="Recommended change").wait_for()
            assert len(f.calls) == 1
            assert not page.get_by_role("button", name="Mark resolved").count()
            click("More actions")
            click("Move back to Problems encountered")
            page.get_by_role("button", name="Still an issue").wait_for()
            click("More actions")
            click("Dismiss pattern")
            click("Suggested Improvements")
            page.get_by_text("Nothing needs your attention").wait_for()
            assert not page.get_by_role("main").get_by_role("button").count()
            assert not page.get_by_role("searchbox").count()
            assert not page.get_by_role("button", name="Resolved").count()
            click("Discovery options")
            click("Archived discoveries")
            page.get_by_role("button", name="Restore pattern").wait_for()
            assert not report.is_visible()
            assert not page.get_by_role("button", name="Diagnose separately…").count()
            search = page.get_by_role("searchbox", name="Search Archived discoveries")
            search.fill("unrelated")
            page.get_by_text("No matching discoveries").wait_for()
            search.fill("PREFER UV")
            assert len(f.calls) == 1
            click("Restore pattern")
            click("Problems encountered")
            page.get_by_text("Supporting evidence", exact=True).click()
            click("More actions")
            click("Diagnose separately…")
            dialog = page.get_by_role("dialog")
            payload = dialog.locator("pre").last
            playwright.expect(payload).to_contain_text("pip install pytest")
            assert payload.inner_text().count("pip install pytest") == 2
            click("Back")
            assert len(f.calls) == 1
            click("More actions")
            click("Diagnose separately…")
            dialog.get_by_text("Privacy exclusions", exact=True).click()
            dialog.get_by_role("checkbox", name="Exclude example 1").check()
            playwright.expect(dialog.get_by_role("button", name="Analyse")).to_be_enabled()
            assert payload.inner_text().count("pip install pytest") == 1
            click("Analyse")
            page.get_by_text("Clarify the project installer in setup instructions").wait_for()
            assert len(f.calls) == 2
            assert len(json.loads(f.calls[-1]["messages"][1]["content"])["examples"]) == 1
            page.set_viewport_size({"width": 940, "height": 660})
            assert page.locator("nav").evaluate("el => el.scrollWidth <= el.clientWidth")
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / "discovery-narrow.png")
            click("Review skill")
            page.get_by_role("heading", name="release", exact=True).wait_for()
            page.get_by_text("Counterexamples", exact=True).click()
            assert page.locator(".reviewTurn").count() == 6
            assert len(f.calls) == 2

            # The original path is still in the log after unregistering a checkout.
            f.app.unregister_library(f.app.library_sources()[0]["id"])
            click("Close")
            # The previous diagnosis never restricts the evidence for a new request.
            page.get_by_text("Supporting evidence", exact=True).click()
            assert page.locator(".inboxEvidence .example").count() == 2
            assert not page.get_by_role("region", name="Current Obo setup").count()
            page.get_by_text("Earlier advice may be outdated.", exact=False).wait_for()
            assert not page.get_by_text(
                "Clarify the project installer in setup instructions"
            ).is_visible()
            page.get_by_text("Earlier diagnosis", exact=True).click()
            page.get_by_text("Clarify the project installer in setup instructions").wait_for()
            page.get_by_text("Related skills", exact=True).click()
            page.get_by_role("button", name="Register with Obo").click()
            page.get_by_role("dialog").get_by_text(str(f.path), exact=True).wait_for()
            click("Choose folder and register")
            page.get_by_text("Counterexamples", exact=True).wait_for()
            page.get_by_text("Review available", exact=True).wait_for()
            assert f.app.library_folders() == [str(f.skills)] and len(f.calls) == 2
            browser.close()
    finally:
        f.app.close()


@pytest.mark.skipif(not Path("obo/assets/app.js").exists(), reason="Build UI first")
def test_discovery_selection_spans_pages_and_one_approval_runs_the_queue(tmp_path):
    f = Fixture(tmp_path)
    f.file.unlink()
    for n in range(15):
        conversation(f, str(n), f"Example {n} for the queue.")
    f.setup()

    def send(_, data):
        f.calls.append(data)
        context = json.loads(data["messages"][1]["content"])
        if "examples" in context:
            return {
                "citations": [e["id"] for e in context["examples"]],
                "assessment": PACKAGE_ASSESSMENT,
            }
        return package_pattern(data)

    f.app.sender = send
    bridge = Bridge(f.app, lambda: str(f.project))
    try:
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page(viewport={"width": 950, "height": 720})
            page.set_default_timeout(3000)
            page.expose_function("invoke", bridge.invoke)
            page.set_content(document())
            page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                           dispatchEvent(new Event("pywebviewready"))}""")

            def click(name):
                page.get_by_role("button", name=name, exact=True).click()

            click("Review 15 pending exchanges")
            page.get_by_text("15 of 15 selected").wait_for()
            click("Clear selection")
            click("Select all")
            conversation(f, "recent", "A follow-up before preview.")
            click("Preview discovery")
            dialog = page.get_by_role("dialog", name="Review model request")
            dialog.get_by_text("16 exchanges · 2 requests").wait_for()
            dialog.get_by_text("History changed.", exact=False).wait_for()
            click("Back")
            page.get_by_text("16 of 16 selected").wait_for()
            item = page.get_by_role("checkbox", name="Example").first
            excluded = item.evaluate("el => el.parentElement.innerText.split('Example ')[1]")
            item.uncheck()
            click("Older")
            page.get_by_text("13–16 of 16 pending").wait_for()
            page.get_by_text("15 of 16 selected").wait_for()
            click("Newer")
            page.get_by_text("1–12 of 16 pending").wait_for()
            assert not item.is_checked()
            click("Preview discovery")
            dialog = page.get_by_role("dialog", name="Review model request")
            dialog.get_by_text("15 exchanges · 2 requests").wait_for()
            assert not f.calls
            click("Analyse")
            page.get_by_text("Analysed 15 exchanges. 1 new discovery.").wait_for()
            page.get_by_role("button", name="Review 1 pending exchange").wait_for()
            assert len(f.calls) == 2
            assert "Example " + excluded not in json.dumps(f.calls)
            assert f.app.scan_batch()["items"][0]["text"] == "Example " + excluded
            assert f.app.discoveries()[0]["count"] == 15
            page.get_by_text("The model matched an earlier pattern", exact=False).wait_for()
            page.get_by_text("Supporting evidence", exact=True).click()
            assert page.get_by_role("button", name="Open citation", exact=False).count() == 3

            click("Open citation 1")
            citation = page.get_by_role("region", name="Cited exchange")
            citation.get_by_text("pip install pytest", exact=True).wait_for()
            assert "Install pytest." in citation.inner_text()
            assert len(f.calls) == 2
            # An inbox from before automatic assessments still has its original evidence.
            with f.app.db:
                f.app.db.execute("DELETE FROM discovery_assessments")
            click("More")
            click("Conversations")
            click("Discoveries")
            click("Discovery options")
            click("Archived discoveries")
            page.get_by_text("Assess this discovery").wait_for()
            click("Preview assessment")
            dialog.get_by_text("Discovery assessment", exact=False).first.wait_for()
            body = dialog.locator("pre").last
            original = json.loads(body.inner_text())["examples"]
            assert len(original) == 8
            dialog.get_by_text("Privacy exclusions", exact=True).click()
            dialog.get_by_role("checkbox", name="Exclude example 1").check()
            playwright.expect(dialog.get_by_role("button", name="Analyse")).to_be_enabled()
            filtered = json.loads(body.inner_text())
            assert filtered["examples"] == original[1:]
            assert len(f.calls) == 2
            click("Analyse")
            page.get_by_role("region", name="Discovery assessment").wait_for()
            assert json.loads(f.calls[-1]["messages"][1]["content"]) == filtered
            page.locator(".results").get_by_text("Instruction improvement").wait_for()
            assert len(f.calls) == 3
            assert f.app.scan_batch()["pending"] == 1
            f.app.sender = lambda _, data: {
                "finding": None,
                "citations": [
                    e["id"] for e in json.loads(data["messages"][1]["content"])["examples"]
                ],
            }
            page.get_by_text("Supporting evidence", exact=True).click()
            click("More actions")
            click("Diagnose separately…")
            playwright.expect(body).to_contain_text("examples")
            assert json.loads(body.inner_text())["examples"] == original
            click("Analyse")
            page.get_by_text("No improvement found", exact=False).wait_for()
            assert page.get_by_role("region", name="Discovery assessment").is_visible()
            browser.close()
    finally:
        f.app.close()


@pytest.mark.skipif(not Path("obo/assets/app.js").exists(), reason="Build UI first")
def test_discuss_fix_keeps_context_and_draft_after_failure(tmp_path):
    f = Fixture(tmp_path)
    f.file.unlink()
    conversation(f, "first")
    conversation(f, "second")
    f.setup()
    f.app.sender = lambda _, data: package_pattern(data)
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])

    def send(_, data):
        f.calls.append(data)
        if len(f.calls) == 1:
            raise Problem("Model request timed out.")
        return {"reply": "Use uv in the main job.\nKeep pip in the fallback job."}

    f.app.sender = send
    bridge = Bridge(f.app, lambda: str(f.project))
    try:
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page(viewport={"width": 1140, "height": 760})
            page.set_default_timeout(3000)
            page.expose_function("invoke", bridge.invoke)
            page.set_content(document())
            page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                           dispatchEvent(new Event("pywebviewready"))}""")

            def click(name):
                page.get_by_role("button", name=name, exact=True).click()

            click("Review discoveries")
            click("Discuss fix")
            dialog = page.get_by_role("dialog", name="Discuss fix")
            dialog.get_by_text("What can we verify from the current setup?").wait_for()
            assert "compatibility jobs" not in dialog.inner_text()
            dialog.get_by_text("Current Obo navigation").click()
            dialog.get_by_text("Obo opens Discoveries.", exact=False).wait_for()
            draft = dialog.get_by_role("textbox", name="Message")
            draft.fill("How about the fallback job?")
            click("Preview request")
            request = dialog.locator(".chatContext pre").last
            playwright.expect(request).to_contain_text("How about the fallback job?")
            assert "current_obo" in request.inner_text()
            assert request.inner_text().count("pip install pytest") == 2
            dialog.get_by_text("Privacy exclusions", exact=True).click()
            dialog.get_by_role("checkbox", name="Exclude example 1").check()
            playwright.expect(dialog.get_by_role("button", name="Send", exact=True)).to_be_enabled()
            playwright.expect(request).to_contain_text("How about the fallback job?")
            assert request.inner_text().count("pip install pytest") == 1
            click("Show discovery")
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / "discussion.png")
            assert not f.calls
            click("Send")
            dialog.get_by_role("alert").wait_for()
            assert draft.input_value() == "How about the fallback job?"
            click("Send")
            dialog.get_by_text("Use uv in the main job.", exact=False).wait_for()
            assert len(f.calls) == 2
            for data in f.calls:
                assert len(json.loads(data["messages"][1]["content"])["examples"]) == 1
            click("Close")
            click("Discuss fix")
            dialog.get_by_text("Use uv in the main job.", exact=False).wait_for()
            page.set_viewport_size({"width": 940, "height": 660})
            draft.fill("How do we test that?")
            click("Preview request")
            playwright.expect(request).to_contain_text("How do we test that?")
            assert request.inner_text().count("pip install pytest") == 2
            dialog.get_by_text("Privacy exclusions", exact=True).click()
            dialog.get_by_role("checkbox", name="Exclude example 1").check()
            playwright.expect(dialog.get_by_role("button", name="Send", exact=True)).to_be_enabled()
            draft.press("Enter")
            playwright.expect(
                dialog.get_by_role("log").get_by_text("Use uv in the main job.", exact=False)
            ).to_have_count(2)
            assert len(f.calls) == 3
            assert (
                json.loads(f.calls[-1]["messages"][1]["content"])["previous"][0]["question"]
                == "How about the fallback job?"
            )
            assert dialog.evaluate("el => el.scrollWidth <= el.clientWidth")
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / "discussion-narrow.png")
            click("Clear chat")
            click("Confirm clear")
            playwright.expect(dialog.get_by_role("log")).not_to_contain_text("fallback job")
            click("Close")
            assert f.app.discoveries()[0]["status"] == "new" and not f.app.reviews()
            browser.close()
    finally:
        f.app.close()


@pytest.mark.skipif(not Path("obo/assets/app.js").exists(), reason="Build UI first")
@pytest.mark.parametrize("resolved", [False, True])
def test_discovery_review_and_verification(tmp_path, resolved):
    f = Fixture(tmp_path)
    f.file.unlink()
    link = f.project / ".agents/skills/release"
    link.parent.mkdir(parents=True)
    link.symlink_to(f.path.parent)
    for name in ("first", "second"):
        log = conversation(f, name, "Use CycloneDX for the SBOM.", skill=f.path)
        log.write_text(
            log.read_text().replace(
                "pip install pytest",
                "Background. " * 80 + "trivy image --format spdx-json --output sbom.json",
            )
        )
    f.setup()
    f.app.sender = lambda _, data: package_pattern(data, SKILL_ASSESSMENT)
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    f.app.sender = f.fake
    bridge = Bridge(f.app, lambda: None)
    try:
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page(viewport={"width": 940, "height": 660})
            page.set_default_timeout(3500)
            page.expose_function("invoke", bridge.invoke)
            page.set_content(document())
            page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                           dispatchEvent(new Event("pywebviewready"))}""")

            def click(name):
                page.get_by_role("button", name=name, exact=True).click()

            click("Problems encountered")
            click("Still an issue")
            click("Move to Suggested Improvements")
            step = page.get_by_role("region", name="Confirmed improvement")
            step.get_by_role("heading", name="Recommended change").wait_for()
            headers = page.locator(".inboxDetails > details > summary")
            playwright.expect(headers).to_have_count(3)
            assert headers.evaluate_all("""rows => rows.every(row =>
              row.offsetHeight === rows[0].offsetHeight &&
              row.offsetWidth === rows[0].offsetWidth &&
              row.scrollWidth <= row.clientWidth)""")
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / "inbox-narrow.png")
            page.get_by_text("Supporting evidence", exact=True).click()
            assert not page.get_by_role("region", name="Current skill instructions").count()
            page.get_by_text("Related skills", exact=True).click()
            page.get_by_role("region", name="Current skill instructions").get_by_text(
                OLD, exact=True
            ).wait_for()
            assert "spdx-json" in page.locator(".example").first.inner_text()
            page.get_by_text("Surrounding lines", exact=True).click()
            page.get_by_role("region", name="Current skill instructions").get_by_text(
                "Keep the separate vulnerability scan.", exact=False
            ).wait_for()
            click("Review skill")
            page.get_by_text("Counterexamples", exact=True).wait_for()
            page.get_by_text("Project impact").wait_for()
            page.get_by_role("region", name="Project impact").get_by_text(
                str(f.project), exact=True
            ).wait_for()
            page.get_by_label("Review a standing rule", exact=False).check()
            consent = page.get_by_role("checkbox", name="Include my saved next step", exact=False)
            assert not consent.is_checked()
            if not resolved:
                consent.check()
            click("Preview request")
            dialog = page.get_by_role("dialog", name="Review model request")
            dialog.get_by_text("6 complete", exact=False).wait_for()
            if not resolved:
                dialog.get_by_text("Privacy exclusions", exact=True).click()
                dialog.get_by_role("checkbox", name="Exclude turn 1", exact=True).check()
                dialog.get_by_text("5 complete", exact=False).wait_for()
                if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                    page.screenshot(path=Path(directory) / "privacy.png")
            assert not f.calls
            click("Analyse")
            page.get_by_role("heading", name="Proposed change").wait_for()
            playwright.expect(page.locator(".diff").first).to_be_in_viewport()
            assert NEW in page.locator(".diff").first.inner_text()
            request = json.loads(f.calls[0][1]["messages"][1]["content"])
            assert len(request["evidence"]) == (6 if resolved else 5)
            assert request.get("inbox_step") == (
                None if resolved else SKILL_ASSESSMENT["recommendation"]
            )
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / "discovery-review.png")
            click("Accept")
            assert OLD in f.path.read_text()
            click("Apply")
            page.get_by_text("Follow-up · untested").wait_for()
            click("Close")
            assert not page.get_by_role("button", name="Verification queue", exact=True).count()
            assert not page.get_by_role("button", name="Mark resolved").count()
            click("Metrics" if resolved else "Discovery options")
            click("Verification queue")
            page.get_by_text("Check in a fresh session").wait_for()
            page.get_by_label("Outcome").select_option("inconclusive")
            page.get_by_placeholder("Observation").fill("Need another run.")
            click("Save outcome")
            page.get_by_text("Follow-up · inconclusive").wait_for()
            click("Suggested Improvements")
            click("Discovery options")
            click("Verification queue")
            page.get_by_text("Follow-up · inconclusive").wait_for()
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / "verification.png")
            page.get_by_label("Outcome").select_option("worked")
            page.get_by_placeholder("Observation").fill("New session produced CycloneDX.")
            click("Save outcome")
            page.get_by_text("Verification queue clear").wait_for()
            click("Suggested Improvements")
            assert not page.get_by_role("button", name="Verification queue", exact=True).count()
            assert NEW in f.path.read_text()
            click("Refresh")
            click("Discovery options")
            click("Archived discoveries")
            page.get_by_role("button", name="release · applied · worked", exact=False).click()
            assert (
                page.get_by_placeholder("Observation").input_value()
                == "New session produced CycloneDX."
            )
            click("Undo")
            page.get_by_text("undone", exact=True).wait_for()
            assert OLD in f.path.read_text()
            assert len(f.calls) == 1
            browser.close()
    finally:
        f.app.close()


@pytest.mark.skipif(not Path("obo/assets/app.js").exists(), reason="Build UI first")
def test_one_conversation_stays_private_until_feedback_recurs(tmp_path):
    f = Fixture(tmp_path)
    f.file.unlink()
    conversation(f, "one")
    other = conversation(f, "two")
    reply = "For the CI job, " + "check the environment first. " * 8 + "pip install pytest"
    other.write_text(other.read_text().replace("pip install pytest", reply))
    f.setup()

    def send(_, data):
        f.calls.append(data)
        return package_pattern(data)

    f.app.sender = send
    bridge = Bridge(f.app, lambda: str(f.project))
    try:
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page(viewport={"width": 940, "height": 660})
            page.set_default_timeout(3000)
            page.expose_function("invoke", bridge.invoke)
            page.set_content(document())
            page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                           dispatchEvent(new Event("pywebviewready"))}""")

            def click(name):
                page.get_by_role("button", name=name, exact=True).click()

            click("Review 2 pending exchanges")
            # Identical follow-ups can be distinguished and selected by the preceding reply.
            items = page.get_by_role("checkbox", name="Use uv instead of pip.")
            assert items.count() == 2
            first, second = items.evaluate_all(
                "els => els.map(el => [el.offsetWidth, el.offsetHeight])"
            )
            assert first == second and first[0] == first[1] > 0
            page.get_by_role("checkbox", name="For the CI job").uncheck()
            assert page.get_by_role("checkbox", checked=True).count() == 1
            click("Preview discovery")
            dialog = page.get_by_role("dialog", name="Review model request")
            assert "For the CI job" not in dialog.inner_text()
            click("Analyse")
            page.get_by_text("Analysed 1 exchange. No new discoveries.").wait_for()
            assert "Seen once" not in page.locator("aside").first.inner_text()
            assert not page.get_by_text("Prefer uv for packages").count()
            assert not page.get_by_role("searchbox").count()
            assert len(f.calls) == 1
            click("Review 1 pending exchange")
            click("Preview discovery")
            click("Analyse")
            page.get_by_text("Analysed 1 exchange. 1 new discovery.").wait_for()
            assert not page.get_by_role("button", name="Mark resolved").count()
            page.get_by_role("heading", name="Prefer uv for packages").wait_for()
            assert len(f.calls) == 2
            browser.close()
    finally:
        f.app.close()


@pytest.mark.skipif(not Path("obo/assets/app.js").exists(), reason="Build UI first")
def test_schedule_notifies_then_analyses_across_tabs(tmp_path):
    f = Fixture(tmp_path)
    f.file.unlink()
    conversation(f, "first")
    f.setup()

    def send(_, data):
        if not f.calls:
            f.calls.append(data)
            raise Problem("Test quota reached.")
        f.calls.append(data)
        return package_pattern(data)

    f.app.sender = send
    bridge = Bridge(f.app, None)
    try:
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page(viewport={"width": 940, "height": 660})
            page.set_default_timeout(5000)
            page.clock.install()
            page.expose_function("invoke", bridge.invoke)
            page.set_content(document())
            page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                           dispatchEvent(new Event("pywebviewready"))}""")

            def click(name):
                page.get_by_role("button", name=name, exact=True).click()

            page.get_by_role("button", name="Review 1 pending exchange").wait_for()
            click("Settings")
            mode = page.get_by_label("Automatic discovery", exact=True)
            assert mode.input_value() == "manual"
            mode.select_option("notify")
            page.get_by_label("Pending exchanges", exact=True).fill("1")
            page.get_by_label("Minutes without a new message").fill("0")
            click("Save and index")
            page.get_by_text("Ready for approval").wait_for()
            assert not page.get_by_text("Exchange threshold", exact=True).count()
            click("Metrics")
            page.get_by_text("Exchange threshold", exact=True).wait_for()
            page.get_by_text("1/5 conversations", exact=False).wait_for()
            click("Discoveries")
            assert not f.calls
            click("Settings")
            mode.select_option("automatic")
            page.get_by_label("Automatic requests per day").fill("3")
            click("Save and index")
            page.get_by_text("Test quota reached.", exact=True).wait_for()
            page.clock.fast_forward(61000)
            assert len(f.calls) == 1
            click("Resume automatic discovery")
            page.get_by_text("Test quota reached.", exact=True).wait_for(state="hidden")
            assert not page.get_by_text("automatic requests left today", exact=False).count()
            assert not page.get_by_text("on compaction", exact=False).count()
            click("Metrics")
            page.get_by_text("1 of 3 automatic requests left today").wait_for()
            page.get_by_text("on compaction", exact=False).wait_for()
            assert page.get_by_role("main").evaluate("el => el.scrollHeight <= el.clientHeight")
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / "schedule-metrics.png")
            click("More")
            click("Conversations")
            conversation(f, "second")
            page.clock.fast_forward(61000)
            page.get_by_role("button", name="Daily limit reached").wait_for()
            assert len(f.calls) == 3
            click("Discoveries")
            click("Problems encountered")
            page.get_by_text("2 conversations", exact=True).first.wait_for()
            click("Discovery options")
            click("Analysis history")
            page.get_by_text("Automatic · Exchange threshold").first.wait_for()
            browser.close()
    finally:
        f.app.close()


def test_metrics_activity_and_project_switch(tmp_path, monkeypatch):
    monkeypatch.setattr("obo.app.now", lambda: "2026-12-26T12:00:00+00:00")
    f = Fixture(tmp_path)
    try:
        f.setup()
        other = project(f, "other")
        f.app.switch(str(f.project))
        bridge = Bridge(f.app, lambda: None)
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page(viewport={"width": 940, "height": 660})
            page.set_default_timeout(4000)
            page.expose_function("invoke", bridge.invoke)
            page.set_content(document())
            page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                           dispatchEvent(new Event("pywebviewready"))}""")

            def click(name):
                page.get_by_role("button", name=name, exact=True).click()

            click("Metrics")
            page.get_by_text("0 of 1 exchanges analysed").wait_for()
            click("7 days")
            page.get_by_text("No turns in the last 7 days.").wait_for()
            click("30 days")
            conversation(f, "second")
            click("Refresh")
            page.get_by_text("0 of 2 exchanges analysed").wait_for()
            metrics = page.get_by_role("main")
            assert metrics.evaluate("el => el.scrollHeight <= el.clientHeight")
            page.get_by_text("Collecting data").wait_for()
            page.get_by_role("button", name="Open conversations for 2026-12-02").hover()
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / "metrics.png")
            panel = page.locator(".scanPerformance")
            panel.locator("summary").click()
            panel.get_by_text("— / 5m", exact=True).first.wait_for()
            original = f.app.metrics
            timings = original()["performance"]

            def measured():
                return {**original(), "performance": timings}

            with monkeypatch.context() as patch:
                patch.setattr(f.app, "metrics", measured)
                timings.update(completed=5, exchanges=10, median_seconds=15, per_minute=8)
                for peak, speed, limits, trigger in [
                    (299, 8, 0, None),
                    (300, 8, 0, "Peak daily scan time"),
                    (299, 0.4, 0, "Est. time for 2 pending"),
                    (299, 8, 1, None),
                    (299, 8, 2, "Quota or rate errors"),
                ]:
                    timings.update(
                        peak_seconds=peak, per_minute=speed, limits=limits, failures=limits
                    )
                    click("Refresh")
                    panel.get_by_text(
                        "Benchmark MiniLM" if trigger is not None else "Below review thresholds"
                    ).wait_for()
                    if trigger is not None:
                        panel.locator("dl div").filter(has_text=trigger).locator(
                            "dd.caution"
                        ).wait_for()
            panel.locator("summary").click()
            click("Open conversations for 2026-12-02 · 4 turns")
            assert page.get_by_label("From", exact=True).input_value() == "2026-12-02"
            assert page.get_by_label("Through", exact=True).input_value() == "2026-12-02"
            click("Metrics")
            page.get_by_label("Active project").select_option(str(other))
            page.get_by_text("No turns in the last 30 days.").wait_for()
            page.get_by_text("0 of 0 exchanges analysed").wait_for()
            click("Open Discoveries")
            page.get_by_role("heading", name="Discoveries", exact=True).wait_for()
            assert not f.calls
            browser.close()
    finally:
        f.app.close()


def test_navigate_skill_diff(tmp_path):
    f = Fixture(tmp_path)
    try:
        f.setup()
        original = f.path.read_text()
        f.path.write_text(
            original.replace("Build the Obo", "Create the Obo").replace("spdx-json", "cyclonedx")
            + "\nLast line [test]"
        )
        bridge = Bridge(f.app, lambda: None)
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page(viewport={"width": 1050, "height": 720})
            page.set_default_timeout(4000)
            page.expose_function("invoke", bridge.invoke)
            page.set_content(document())
            page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                            dispatchEvent(new Event("pywebviewready"))}""")
            page.get_by_role("button", name="More", exact=True).click()
            page.get_by_role("button", name="Agent Configuration", exact=True).click()
            page.get_by_role("button", name="Skills", exact=True).click()
            page.locator(".configuration .result").filter(has_text="release/SKILL.md").click()
            page.get_by_role("button", name="Open in Skills", exact=True).click()
            page.get_by_text("Local changes from HEAD", exact=True).click()
            diff = page.get_by_role("region", name="File comparison")
            assert diff.locator(".diffMap button").count() == 3
            assert "spdx-json" in diff.locator(".diffRemove em").all_inner_texts()
            diff.get_by_role("button", name="Next change").click()
            assert "cyclonedx" in diff.locator(".activeChange").inner_text()
            diff.get_by_role("button", name="Jump to change 3").click()
            assert "No newline at end of file" in diff.locator(".activeChange").last.inner_text()
            diff.press("Alt+ArrowDown")
            assert "Create the Obo" in diff.locator(".activeChange").inner_text()
            diff.press("Control+f")
            field = diff.get_by_role("searchbox")
            field.fill("[test]")
            assert diff.locator("mark").inner_text() == "[test]"
            field.fill("obo")
            field.press("Enter")
            assert "Obo" in diff.locator(".found").inner_text()
            field.press("Escape")
            diff.get_by_role("button", name="Expand diff").click()
            page.get_by_role("dialog", name="Expanded comparison").wait_for()
            page.keyboard.press("Escape")
            diff.get_by_role("button", name="Unified diff").click()
            assert diff.locator(".inlineDiff").is_visible()
            browser.close()
    finally:
        f.app.close()


def test_find_in_page(workspace):
    f = workspace
    path = f.project / "AGENTS.md"
    path.write_text("First [tag].\n" + "Body line\n" * 130 + "Last [TAG].")
    bridge = Bridge(f.app, lambda *args: None)
    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = browser.new_page(viewport={"width": 940, "height": 660})
        page.set_default_timeout(3500)
        page.expose_function("invoke", bridge.invoke)
        page.set_content(document())
        page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                        dispatchEvent(new Event("pywebviewready"))}""")

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        click("More")
        click("Agent Configuration")
        click("Instructions")
        page.locator(".configuration .result").filter(has_text="AGENTS.md").click()
        content = page.get_by_label("Asset contents")
        playwright.expect(content).to_contain_text("Last [TAG]")
        content.focus()
        page.keyboard.press("Control+f")
        field = page.get_by_role("searchbox", name="Find in page")
        count = page.get_by_label("Find results")
        playwright.expect(field).to_be_focused()
        field.fill("[tag]")
        playwright.expect(count).to_have_text("1 of 2")
        field.press("Enter")
        playwright.expect(count).to_have_text("2 of 2")
        assert page.evaluate("String([...CSS.highlights.get('obo-current')][0])") == "[TAG]"
        assert page.locator(".configBody").evaluate("el => el.scrollTop > 0")
        field.press("Enter")
        playwright.expect(count).to_have_text("1 of 2")
        field.press("Shift+Enter")
        playwright.expect(count).to_have_text("2 of 2")
        field.fill("not-in-this-view")
        playwright.expect(count).to_have_text("No matches")
        field.press("Escape")
        playwright.expect(field).to_have_count(0)
        playwright.expect(content).to_be_focused()
        assert page.evaluate("CSS.highlights.size") == 0
        click("Edit")
        editor = page.get_by_label("Configuration source")
        editor.press("Control+f")
        field.fill("[tag]")
        playwright.expect(count).to_have_text("1 of 2")
        click("Next match")
        playwright.expect(count).to_have_text("2 of 2")
        assert editor.evaluate("el => el.scrollTop > 0")
        field.press("Escape")
        playwright.expect(editor).to_be_focused()
        playwright.expect(editor).to_have_value(path.read_text())
        click("Cancel")
        click("Settings")
        page.get_by_role("dialog").wait_for()
        page.keyboard.press("Meta+f")
        field.fill("[tag]")
        playwright.expect(count).to_have_text("No matches")
        field.press("Escape")
        playwright.expect(page.get_by_role("dialog")).to_be_visible()
        assert not f.calls
        browser.close()

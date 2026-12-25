"""Run after npm run build, with Playwright and Chromium installed."""

import os
from pathlib import Path

import pytest

from obo.desktop import Bridge, document

from .support import NEW, OLD, Fixture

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
    bridge = Bridge(fixture.app, lambda: str(next(choices)))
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
            page.get_by_text("Model connection · optional").click()
            page.get_by_label("Chat Completions URL").fill(
                "http://127.0.0.1:9981/v1/chat/completions"
            )
            page.get_by_label("Model ID").fill("test")
            click("Save and index")
            click("Settings")
            page.get_by_text("Personal and system folders").click()
            page.locator('[data-picker="plugins"]').click()
            page.get_by_text(str(fixture.path.parent), exact=True).wait_for()
            click("Save and index")
            click("Settings")
            page.get_by_text("Personal and system folders").click()
            page.get_by_text(str(fixture.path.parent), exact=True).wait_for()
            click("Clear override")
            click("Save and index")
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

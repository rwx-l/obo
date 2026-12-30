import json
import shutil

import pytest

from obo import guidance
from obo.common import Problem
from obo.desktop import Bridge

from .test_configuration import configuration_page


def checkout(f):
    folder = f.project / "obo/agent"
    shutil.copytree(guidance.ROOT, folder)
    code = folder.parent / "discovery.py"
    code.write_bytes(
        b"PRIVATE = 123\r\n\r\ndef preview():\r\n    return helper()\r\n\r\ndef helper():\r\n    return 12\r\n"
    )
    return folder / "harnesses/discovery.md", code


def batch(app):
    item = next(i for i in app.agent_configuration()["items"] if i["name"] == "discovery.md")
    node = app.configuration_detail(item["id"])["diagram"]["nodes"][0]
    return node["step"], app.harness_step(node["step"], [])


def test_installed_calls_are_navigable_but_read_only(workspace):
    app = workspace.app
    step, data = batch(app)
    assert not data["writable"]
    assert "implementation" not in data and "read_exchanges" not in str(data)
    index = next(i for i, r in enumerate(data["behavior"]["rows"]) if r.get("expand"))
    helper = app.harness_step(step, [index])
    assert helper["behavior"]["rows"] and "full" not in helper
    assert not helper["writable"]
    with pytest.raises(Problem):
        app.preview_step(step, [], data["version"], {"note": "Unexpected"})
    with pytest.raises(Problem):
        app.preview_step_request(step, [], data["version"], "Change it", True)
    with pytest.raises(Problem):
        app.harness_step(step, ["../other.py#read_exchanges"])
    assert not workspace.calls


def test_step_draft_uses_only_approved_fields_and_checks_files(workspace):
    doc, code = checkout(workspace)
    app = workspace.app
    step, data = batch(app)
    args = (step, [], data["version"])
    draft = app.preview_step_request(*args, "Use eight")
    data = json.loads(draft["data"]["messages"][1]["content"])
    assert set(data) == {"goal", "settings"}
    assert "PRIVATE" not in str(draft) and "return 12" not in str(draft)
    app.sender = lambda *_: {"reason": "Test", "changes": {"note": "Not requested"}}
    with pytest.raises(Problem):
        app.propose_step(draft["token"])
    with pytest.raises(Problem):
        app.propose_step(draft["token"])
    draft = app.preview_step_request(*args, "Use eight", True)
    assert "Manual and scheduled" in str(draft)
    original = code.read_bytes()
    code.write_text("def preview(): pass")
    app.sender = lambda *_: pytest.fail("Sent stale code")
    with pytest.raises(Problem, match="Refresh"):
        app.propose_step(draft["token"])
    code.write_bytes(original)
    plan = app.preview_step(*args, {"note": "Use eight", "settings": {"scan_batch": 8}})
    doc.write_text(doc.read_text() + "\nNew text.")
    with pytest.raises(Problem, match="Refresh"):
        app.save_step(plan["token"], True)
    assert code.read_bytes() == original


def test_step_rejects_invalid_or_out_of_scope_changes(workspace):
    doc, code = checkout(workspace)
    app = workspace.app
    step, data = batch(app)
    for draft in [
        {"code": "def preview(): return 8"},
        {"declarations": {"Unknown": "Unsafe"}},
        {"declarations": {"State": "One\n%% code a private"}},
        {"code": "def preview(): return ("},
        {"code": "def preview(): pass\nprint('extra')"},
        {"code": "def replaced(): pass"},
        {"note": "Test\n%% code batch other.py#main"},
        {"settings": {"scan_batch": 0}},
        {"settings": {"other": 1}},
        {"settings": {"scan_batch": True}},
        {"path": str(doc)},
    ]:
        with pytest.raises(Problem):
            app.preview_step(step, [], data["version"], draft)
    code.unlink()
    code.symlink_to(doc)
    with pytest.raises((OSError, Problem)):
        app.harness_step(step, [])


def test_proposal_cannot_edit_runner(workspace):
    doc, code = checkout(workspace)
    before = doc.read_bytes(), code.read_bytes()
    app = workspace.app
    step, data = batch(app)
    request = app.preview_step_request(step, [], data["version"], "Use eight", True)
    app.sender = lambda *_: {
        "reason": "Unsafe",
        "changes": {"code": {"old": "return 12", "replacement": "return 8"}},
    }
    with pytest.raises(Problem):
        app.propose_step(request["token"])
    assert (doc.read_bytes(), code.read_bytes()) == before


def test_step_changes_are_scoped_and_reversible(workspace):
    doc, code = checkout(workspace)
    before = doc.read_bytes(), code.read_bytes()
    app = workspace.app
    step, data = batch(app)
    draft = app.preview_step(
        step,
        [],
        data["version"],
        {
            "settings": {"scan_batch": 8},
            "declarations": {"State": "Read only", "Data": "Multiple exchanges"},
            "note": "Group exchanges.",
        },
    )
    assert len(draft["changes"]) == 4 and draft["warnings"]
    assert "files" not in draft and "discovery.py" not in str(draft)
    with pytest.raises(Problem, match="Review the impact"):
        app.save_step(draft["token"])
    app.save_step(draft["token"], True)
    assert code.read_bytes() == before[1]
    assert "%% State batch Read only" in doc.read_text()
    step, data = batch(app)
    assert data["undo"] and data["settings"]["scan_batch"] == 8
    restore = app.preview_step(step, [], data["version"], {"undo": True})
    assert len(restore["changes"]) == 4
    app.save_step(restore["token"], True)
    assert (doc.read_bytes(), code.read_bytes()) == before


def test_local_diagram_edits_selected_description_only(workspace):
    app = workspace.app
    path = workspace.project / "harnesses/runner.md"
    path.parent.mkdir()
    path.write_text("~~~mermaid\ngraph TD\na --> b\n%% code a ../runner.ts#review\n~~~\n")
    code = workspace.project / "runner.ts"
    code.write_text("async function review() {await agent.run('first')}\n")
    item = next(i for i in app.agent_configuration()["items"] if i["absolute"] == str(path))
    step = app.configuration_detail(item["id"])["diagram"]["nodes"][0]["step"]
    data = app.harness_step(step, [])
    assert "Await" in str(data) and "first" not in str(data)
    plan = app.preview_step(step, [], data["version"], {"note": "Run once"})
    app.save_step(plan["token"], True)
    assert "%% note a Run once\n~~~" in path.read_text()
    assert code.read_text() == "async function review() {await agent.run('first')}\n"
    assert not workspace.calls


def test_step_editor_in_library(workspace):
    pw = pytest.importorskip("playwright.sync_api")
    doc, code = checkout(workspace)
    before = code.read_bytes()

    def propose(_, data):
        workspace.calls.append(data)
        return {
            "reason": "Use eight and check the limit.",
            "changes": {
                "settings": {"scan_batch": 8},
                "note": "Group eight exchanges.",
            },
        }

    workspace.app.sender = propose
    bridge = Bridge(workspace.app, lambda *args: None)
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, bridge.invoke)
        errors = []
        page.on("pageerror", errors.append)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        click("Settings")
        click("Agent files")
        click("Harnesses")
        page.locator(".configuration aside").get_by_text("Discovery", exact=True).first.click()
        click("Select exchanges")
        click("Behavior")
        view = page.get_by_label("Operation behavior")
        pw.expect(view).not_to_contain_text("helper")
        view.get_by_text("Nested operation").first.click()
        click("Explore operation")
        pw.expect(view).to_contain_text("Return")
        page.get_by_role("button", name="Back one level").click()
        for width in (800, 940, 1280):
            page.set_viewport_size({"width": width, "height": 660})
            assert page.locator(".configBody").evaluate("el => el.scrollWidth <= el.clientWidth")
        click("Edit step")
        page.get_by_text("Behavior descriptions", exact=True).click()
        page.get_by_label("State", exact=True).fill("No shared state")
        click("Preview changes")
        pw.expect(page.get_by_role("dialog")).to_contain_text("No shared state")
        click("Back to edit")
        click("Cancel")
        click("Discard changes")
        assert not workspace.calls
        click("Edit step")
        click("Describe a change")
        page.get_by_label("What should change?").fill("Use eight")
        page.get_by_label("Include the step description").check()
        click("Preview request")
        preview = page.get_by_role("dialog", name="Review model request")
        pw.expect(preview).not_to_contain_text("return 12")
        pw.expect(preview).not_to_contain_text("PRIVATE")
        assert not workspace.calls
        click("Generate draft")
        page.get_by_role("dialog", name="Review step changes").wait_for()
        assert len(workspace.calls) == 1 and code.read_bytes() == before
        pw.expect(page.locator(".stepComparison tbody tr")).to_have_count(2)
        page.get_by_label("I reviewed the impact").check()
        click("Save changes")
        page.get_by_text("Group eight exchanges.", exact=True).wait_for()
        assert code.read_bytes() == before
        assert "scan_batch = 8\n" in doc.read_text()
        click("Edit step")
        click("Undo step edit")
        click("Preview changes")
        page.get_by_label("I reviewed the impact").check()
        click("Confirm undo")
        page.get_by_text("Edit undone.", exact=True).wait_for()
        assert code.read_bytes() == before
        assert not errors
        browser.close()

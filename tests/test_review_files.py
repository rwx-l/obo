"""File-backed fixes from Discoveries, using the native picker boundary."""

import json
from pathlib import Path

import pytest

from obo.app import App
from obo.common import Problem
from obo.desktop import Bridge

from .support import CONNECTION, PACKAGE_ASSESSMENT, conversation


def discover(f, *categories):
    preview = f.app.preview_scan(f.app.scan_batch()["refs"])
    f.app.sender = lambda *_: {
        "patterns": [
            {
                "title": "Specify uv for dependency installs",
                "observation": "The reply includes pip.",
                "expected_behavior": "Use uv for dependencies.",
                "assessment": {**PACKAGE_ASSESSMENT, "classification": category},
                "citations": ["E1", "E2"],
            }
            for category in categories
        ]
    }
    f.app.analyse_scan(preview["token"])
    return {c["classification"]: c for c in f.app.discoveries()}


def attach(f, card, path):
    bridge = Bridge(f.app, lambda *, file: str(path) if file else None)
    result = bridge.invoke("attach_file", [card["id"], card["version"]])
    assert "error" not in result, result
    return result["value"]


@pytest.mark.parametrize(
    ("category", "name"),
    [
        ("Spec improvement", "acceptance.md"),
        ("Instruction improvement", "AGENTS.md"),
        ("Harness improvement", "runner.py"),
        ("System prompt improvement", "system.txt"),
    ],
)
def test_local_file_review_through_verification_and_undo(workspace, category, name):
    f = workspace
    card = discover(f, category)[category]
    path = f.project / name
    before = b"# Install dependencies\r\ninstall = 'pip install pytest'\r\n"
    path.write_bytes(before)
    path.chmod(0o750)
    target = attach(f, card, path)
    detail = f.app.discovery(card["id"])
    (file,) = detail["files"]
    assert file["id"] == target and "pip install pytest" in file["passage"]
    assert file["line"] == 2
    refs = [e["correction"]["ref"] for e in detail["examples"]]
    origin = {"id": card["id"], "version": detail["version"], "sha256": file["sha256"]}
    preview = f.app.preview(refs, [], target, "standing", origin)
    context = json.loads(preview["data"]["messages"][1]["content"])
    assert context["classification"] == category
    assert context["file"] == before.decode() and str(f.project) not in json.dumps(context)
    assert "skill" not in context
    f.app.sender = lambda *_: {
        "decision": "edit",
        "reason": "Use the configured installer.",
        "instruction": "Replace pip in the dependency step.",
        "uncertainty": "Check CI.",
        "citations": refs,
        "task": "Install pytest.",
        "expected": "Uses uv.",
        "preserve": "Retain compatibility tests.",
        "old": "pip install",
        "replacement": "uv add",
    }
    rid = f.app.analyse(preview["token"])
    assert "+install = 'uv add pytest'" in f.app.inspect(rid)["review"]["diff"]
    f.app.decide(rid, "accept")
    assert path.read_bytes() == before
    f.app.close()
    f.app = App(f.home)
    f.app.change(rid)
    assert path.read_bytes() == before.replace(b"pip install", b"uv add")
    assert path.stat().st_mode & 0o777 == 0o750
    assert f.app.discoveries()[0]["bucket"] == "followup"
    f.app.follow(rid, "worked", "Tested in a new session.", "")
    assert f.app.discoveries()[0]["bucket"] == "resolved"
    (review,) = f.app.reviews(card["id"])
    assert review["classification"] == category and review["outcome"] == "worked"
    f.app.change(rid, undo=True)
    assert path.read_bytes() == before and f.app.get(rid)["status"] == "undone"
    assert f.app.discoveries()[0]["bucket"] == "verify"


def test_same_exchange_supports_independent_skill_and_harness_reviews(workspace):
    f = workspace
    cards = discover(f, "Skill improvement", "Harness improvement")
    assert len(cards) == 2
    harness = cards["Harness improvement"]
    skill = cards["Skill improvement"]
    path = f.project / "runner.py"
    path.write_text("install = 'pip install pytest'")
    file_id = attach(f, harness, path)
    registered = f.app.catalog([])["skills"]
    skill_id = next(s["id"] for s in registered if s["managed"])
    for card, target in ((harness, file_id), (skill, skill_id)):
        key = card["id"]
        detail = f.app.discovery(key)
        refs = [e["correction"]["ref"] for e in detail["examples"]]
        assert f.app.discussion(key, refs)["context"]["classification"] == card["classification"]
        sha = (detail["files"][0] if target == file_id else f.app.skill(skill_id))["sha256"]
        origin = {"id": key, "version": detail["version"], "sha256": sha}
        f.app.preview(refs, [], target, "exception", origin)
        (review,) = f.app.reviews(key)
        assert review["skill"] == target
    with pytest.raises(Problem, match="verification"):
        f.app.resolve_discovery(skill["id"], skill["version"], True)
    f.app.dismiss_discovery(skill["id"], True)
    assert {c["classification"]: c["bucket"] for c in f.app.discoveries()} == {
        "Skill improvement": "dismissed",
        "Harness improvement": "verify",
    }


@pytest.mark.skipif(not Path("obo/assets/app.js").exists(), reason="Build UI first")
@pytest.mark.parametrize("inbox", [False, True])
def test_harness_review_in_discoveries(workspace, inbox):
    import os

    from obo.desktop import document

    playwright = pytest.importorskip("playwright.sync_api")
    f = workspace
    discover(f, "Harness improvement")
    path = f.project / "runner.py"
    path.write_text("install = 'pip install pytest'")
    bridge = Bridge(f.app, lambda *, file: str(path) if file else None)

    def send(_, data):
        context = json.loads(data["messages"][1]["content"])
        f.calls.append(context)
        if "diff" in context:
            return {
                "risks": ["Another stage may install dependencies."],
                "check": "Test the runner.",
            }
        return {
            "decision": "edit",
            "reason": "Fix the runner command.",
            "instruction": "Use uv.",
            "uncertainty": "Check CI.",
            "citations": [e["id"] for e in context["evidence"]],
            "task": "Run the harness.",
            "expected": "Uses uv.",
            "preserve": "Keep pytest.",
            "old": "pip install",
            "replacement": "uv add",
        }

    f.app.sender = send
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
        page.get_by_role("button", name="Choose harness file").wait_for()
        assert not page.get_by_role("region", name="Review files").count()
        assert not page.get_by_role("region", name="Current Obo setup").count()
        assert not page.get_by_role("button", name="Preview assessment").count()
        assert not page.get_by_role("button", name="Preview analysis").count()
        headers = page.locator("main .discoverySection > summary")
        playwright.expect(headers).to_have_count(2)
        assert headers.evaluate_all("""headers => {
            const [a, b] = headers.map(h => h.getBoundingClientRect());
            return a.x === b.x && a.width === b.width && a.height === b.height &&
                   a.height >= 40 && b.top - a.bottom <= 12;
        }""")
        if directory := os.getenv("OBO_TEST_CAPTURE", ""):
            headers.last.scroll_into_view_if_needed()
            page.screenshot(path=Path(directory) / "harness.png")
        page.get_by_text("Supporting evidence", exact=True).click()
        assert not page.get_by_role("button", name="Reassess discovery…").count()
        assert not page.get_by_role("button", name="Diagnose separately…").count()
        click("More actions")
        click("Reassess discovery…")
        page.get_by_role("dialog").get_by_text("Discovery assessment", exact=False).first.wait_for()
        page.get_by_text("Privacy exclusions", exact=True).click()
        assert page.get_by_role("checkbox", name="Exclude example 1").is_disabled()
        click("Back")
        assert not f.calls
        page.get_by_text("Supporting evidence", exact=True).click()
        if inbox:
            click("Still an issue")
            click("Move to Suggested Improvements")
            page.get_by_role("region", name="Confirmed improvement").wait_for()
        click("Choose harness file")
        page.get_by_role("dialog").get_by_text(str(path), exact=True).first.wait_for()
        click("Close")
        card = page.get_by_role("region", name="Harness", exact=True)
        card.get_by_text(str(path), exact=True).wait_for()
        click("View")
        dialog = page.get_by_role("dialog", name="runner.py")
        playwright.expect(dialog.locator("pre")).to_contain_text("pip install pytest")
        click("Close")
        click("Manage")
        click("Add to library")
        page.get_by_role("button", name="Remove from library").wait_for()
        click("Close")
        assert not f.calls
        click("Review changes")
        page.get_by_label("Allow a proposed edit", exact=False).check()
        click("Preview request")
        assert not f.calls
        click("Analyse")
        if inbox:
            page.get_by_text("Optional model review", exact=True).click()
            click("Preview workflow review")
            assert len(f.calls) == 1
            click("Analyse")
            page.get_by_text("Another stage may install dependencies.").wait_for()
            assert page.get_by_role("button", name="Accept", exact=True).is_disabled()
            assert "Fix the runner command." not in str(f.calls[-1])
            page.get_by_label("I reviewed the risks", exact=False).check()
        click("Accept")
        click("Apply")
        click("Close")
        assert path.read_text() == "install = 'uv add pytest'"
        click("Discovery options")
        click("Verification queue")
        page.get_by_label("Outcome").select_option("worked")
        page.get_by_placeholder("Observation").fill("Used uv.")
        click("Save outcome")
        page.get_by_text("Verification queue clear").wait_for()
        click("Discovery options")
        click("Archived discoveries")
        page.get_by_role("button", name="runner.py · applied · worked", exact=False).click()
        click("Undo")
        page.get_by_text("undone", exact=True).wait_for()
        assert path.read_text() == "install = 'pip install pytest'"
        assert len(f.calls) == (2 if inbox else 1)
        browser.close()


def test_large_harness_limits_disclosure_and_edits_to_selected_lines(workspace):
    f = workspace
    card = discover(f, "Harness improvement")["Harness improvement"]
    path = f.project / "runner.py"
    path.write_text(
        "# Private note\n" + "# Long file\n" * 7000 + "install = 'pip install pytest'\n"
    )
    target = attach(f, card, path)
    detail = f.app.discovery(card["id"])
    (file,) = detail["files"]
    refs = [e["correction"]["ref"] for e in detail["examples"]]
    origin = {
        "id": card["id"],
        "version": detail["version"],
        "sha256": file["sha256"],
        "lines": [7002, 7002],
    }
    preview = f.app.preview(refs, [], target, "standing", origin)
    context = json.loads(preview["data"]["messages"][1]["content"])
    assert context["file"] == "install = 'pip install pytest'\n"
    assert "Private note" not in json.dumps(preview)
    f.app.sender = lambda *_: {
        "decision": "edit",
        "reason": "Change the comment.",
        "instruction": "Change note.",
        "uncertainty": "Unknown.",
        "citations": refs,
        "task": "Run pytest.",
        "expected": "Uses uv.",
        "preserve": "Keep pytest.",
        "old": "Private note",
        "replacement": "Other",
    }
    with pytest.raises(Problem, match="selected lines"):
        f.app.analyse(preview["token"])
    assert not f.app.reviews()


def test_attach_requires_a_native_pick_and_rejects_unsafe_targets(workspace):
    f = workspace
    card = discover(f, "Spec improvement")["Spec improvement"]
    args = [card["id"], card["version"]]
    candidate = f.project / "spec.md"
    candidate.write_text("Example.")
    bridge = Bridge(f.app, lambda *, file: None)
    assert bridge.invoke("attach_file", args) == {"value": None}
    assert "error" in bridge.invoke("attach_file", [*args, str(candidate)])
    link = f.project / "link.md"
    link.symlink_to(candidate)
    binary = f.project / "binary"
    binary.write_bytes(b"test\x00")
    for path in (link, f.path, f.home / "private.sqlite", f.source / "first.jsonl", binary):

        def pick(*, file, chosen=path):
            return str(chosen)

        assert "error" in Bridge(f.app, pick).invoke("attach_file", args)
    assert f.app.discovery(card["id"])["files"] == []


def test_preview_is_bound_to_discovery_file_and_contents(workspace):
    f = workspace
    cards = discover(f, "Spec improvement", "Instruction improvement")
    card = cards["Spec improvement"]
    path = f.project / "requirements.md"
    path.write_text("Private spec")
    target = attach(f, card, path)
    detail = f.app.discovery(card["id"])
    (file,) = detail["files"]
    refs = [e["correction"]["ref"] for e in detail["examples"]]
    origin = {"id": card["id"], "version": detail["version"], "sha256": file["sha256"]}
    other = cards["Instruction improvement"]
    with pytest.raises(Problem, match="attached"):
        f.app.preview(
            refs, [], target, "standing", {**origin, "id": other["id"], "version": other["version"]}
        )
    assert "Private spec" not in json.dumps(f.app.discussion(card["id"], refs))
    assert "Private spec" not in json.dumps(f.app.preview_discovery(card["id"], refs))
    preview = f.app.preview(refs, [], target, "standing", origin)
    f.app.sender = f.fake
    path.write_text("New content")
    with pytest.raises(Problem, match="Working file changed"):
        f.app.analyse(preview["token"])
    assert not f.calls
    f.app.detach_file(card["id"], target)
    assert not f.app.discovery(card["id"])["files"]
    with pytest.raises(Problem, match="attached"):
        f.app.preview(refs, [], target, "standing", origin)
    assert path.read_text() == "New content"


def test_file_review_shares_only_the_current_opted_in_step(workspace):
    f = workspace
    card = discover(f, "Instruction improvement")["Instruction improvement"]
    step = "Keep the old installer for legacy jobs."
    f.app.confirm_discovery(card["id"], card["version"], step)
    rules = f.project / "AGENTS.md"
    rules.write_text("Use pip for all installs.")
    target = attach(f, card, rules)
    detail = f.app.discovery(card["id"])
    refs = [ex["correction"]["ref"] for ex in detail["examples"]]
    origin = {
        "id": card["id"],
        "version": detail["version"],
        "sha256": detail["files"][0]["sha256"],
    }
    private = f.app.preview(refs, [], target, "standing", origin)
    assert step not in json.dumps(private)
    with pytest.raises(Problem, match="next step changed"):
        f.app.preview(refs, [], target, "standing", {**origin, "inbox_step": "Wrong"})
    shared = f.app.preview(refs, [], target, "standing", {**origin, "inbox_step": step})
    assert json.loads(shared["data"]["messages"][1]["content"])["inbox_step"] == step
    assert shared["data"]["messages"][0]["content"].startswith("If inbox_step")
    assert not f.calls


def test_harness_suggestions_are_local_and_require_registration(workspace):
    f = workspace
    conversation(f, "first", "Fix scripts/runner.py and use uv instead of pip.")
    f.app.refresh()
    cards = discover(f, "Harness improvement", "Spec improvement")
    card = cards["Harness improvement"]
    args = (card["id"], card["version"])
    runner = f.project / "scripts" / "runner.py"
    runner.parent.mkdir()
    runner.write_text("print('private contents')")
    other = f.project / "runner.py"
    other.write_text("print('unrelated')")
    assert f.app.harness_library(*args) == {"items": [], "hints": ["scripts/runner.py"]}
    bridge = Bridge(f.app, lambda *, file: None)
    assert bridge.invoke("register_harness", []) == {"value": None}
    assert "error" in bridge.invoke("register_harness", [str(runner)])
    link = f.project / "link"
    link.symlink_to(runner)
    for path in (link, f.path, f.source / "first.jsonl"):

        def pick(*, file, chosen=path):
            return str(chosen)

        assert "error" in Bridge(f.app, pick).invoke("register_harness", [])
    f.app.register_harness(other)
    key = f.app.register_harness(runner)
    assert f.app.register_harness(runner) == key
    f.app.close()
    f.app = App(f.home)
    suggested, unrelated = f.app.harness_library(*args)["items"]
    assert suggested["id"] == key and "path" in suggested["reason"]
    assert "reason" not in unrelated
    assert f.app.discovery(card["id"])["files"] == []
    sha = suggested["sha256"]
    assert f.app.harness_text(key, sha) == runner.read_text()
    with pytest.raises(Problem, match="discovery changed"):
        f.app.attach_harness(card["id"], "old", key, sha)
    spec = cards["Spec improvement"]
    with pytest.raises(Problem, match="discovery changed"):
        f.app.attach_harness(spec["id"], spec["version"], key, sha)
    runner.write_text("print('changed')")
    with pytest.raises(Problem, match="Harness changed"):
        f.app.harness_text(key, sha)
    with pytest.raises(Problem, match="Harness changed"):
        f.app.attach_harness(*args, key, sha)
    assert f.app.discovery(card["id"])["files"] == []
    sha = f.app.harness_library(*args)["items"][0]["sha256"]
    attached = f.app.attach_harness(*args, key, sha)
    with pytest.raises(Problem, match="attached"):
        f.app.harness_text(attached, sha, spec["id"])
    assert f.app.harness_library(*args)["items"][0]["uses"] == 1
    f.app.unregister_harness(key)
    with pytest.raises(Problem, match="no longer registered"):
        f.app.harness_text(key, sha)
    assert f.app.harness_text(attached, sha, card["id"]) == runner.read_text()
    alternate = f.project / "other"
    alternate.mkdir()
    f.app.choose("project", alternate)
    f.app.choose("source", f.source)
    f.app.configure(CONNECTION)
    assert f.app.harness_library()["items"][0]["absolute"] == str(other)
    with pytest.raises(Problem, match="attached"):
        f.app.harness_text(attached, sha, card["id"])
    other.unlink()
    assert f.app.harness_library()["items"][0]["missing"]


def test_manage_suggested_harness_in_window(workspace):
    import os

    from obo.desktop import document

    playwright = pytest.importorskip("playwright.sync_api")
    f = workspace
    card = discover(f, "Harness improvement")["Harness improvement"]
    path = f.project / "runner.py"
    path.write_text(
        "# Private runner\ninstall = 'pip install pytest'\nagent.run(install, tools=[lookup])\n\n\n# Other code\n"
    )
    bridge = Bridge(f.app, lambda *, file: str(path) if file else None)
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

        def capture(name):
            if directory := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=Path(directory) / (name + ".png"))

        click("More")
        click("Library")
        click("Harnesses")
        source = page.get_by_label("Harness source")
        playwright.expect(source).to_contain_text("Private runner")
        playwright.expect(source.locator(".matched")).to_contain_text("agent.run(install")
        playwright.expect(source).not_to_contain_text("Other code")
        click("Tool permissions")
        page.get_by_text("Sets the tools or permissions available to the agent.").wait_for()
        click("View full file")
        playwright.expect(source).to_contain_text("Other code")
        click("Show relevant code")
        playwright.expect(source).not_to_contain_text("Other code")
        assert not f.app.harness_library()["items"]
        click("Discoveries")
        click("Problems encountered")
        click("Browse harnesses")
        page.get_by_role("button", name="Review changes", exact=True).wait_for()
        click("View full file")
        click("Review changes")
        assert page.get_by_label("Send only selected lines", exact=False).is_checked()
        assert page.get_by_role("dialog").locator('input[type="number"]').last.input_value() == "5"
        click("Close")
        click("Register harness")
        page.locator(".configuration .result.active").filter(has_text="Registered").wait_for()
        playwright.expect(source).to_contain_text("Private runner")
        capture("library")
        registered = f.app.harness_library()["items"][0]["id"]
        duplicate = f.project / "legacy" / "runner.py"
        duplicate.parent.mkdir()
        duplicate.write_text("# Legacy runner\ninstall = 'pip install pytest'\n")
        legacy = f.app.register_harness(duplicate)
        click("Discoveries")
        click("Problems encountered")
        harness = page.get_by_role("region", name="Harness", exact=True)
        harness.get_by_text("Attached", exact=True).wait_for()
        click("Manage")
        click("Detach")
        harness.get_by_text("Suggested", exact=True).wait_for()
        selector = harness.get_by_label("Harness file")
        playwright.expect(selector.locator("option")).to_have_count(2)
        assert set(selector.locator("option").all_text_contents()) == {
            "legacy/runner.py",
            "project/runner.py",
        }
        selector.select_option(legacy)
        playwright.expect(harness.locator("code")).to_have_text(str(duplicate))
        selector.select_option(registered)
        playwright.expect(harness.locator("code")).to_have_text(str(path))
        playwright.expect(harness).to_contain_text("Terms shared")
        playwright.expect(harness.locator("pre")).to_contain_text("pip install pytest")
        harness.scroll_into_view_if_needed()
        capture("suggested")
        click("View")
        playwright.expect(source.locator("mark")).to_have_text("install = 'pip install pytest'")
        click("Close")
        assert not f.app.discovery(card["id"])["files"]
        click("Review changes")
        page.get_by_role("dialog").get_by_text(str(path), exact=True).first.wait_for()
        click("Close")
        harness.get_by_text("Attached", exact=True).wait_for()
        detail = f.app.discovery(card["id"])
        refs = [e["correction"]["ref"] for e in detail["examples"]]
        assert "Private runner" not in json.dumps(f.app.discussion(card["id"], refs))
        assert "Private runner" not in json.dumps(f.app.preview_discovery(card["id"], refs))
        click("Manage")
        playwright.expect(source).to_contain_text("Private runner")
        capture("manage")
        click("Detach")
        harness.get_by_text("Suggested", exact=True).wait_for()
        selector.select_option(registered)
        click("Manage")
        click("Attach to discovery")
        harness.get_by_text("Attached", exact=True).wait_for()
        click("Manage")
        click("Remove from library")
        click("Remove registration")
        page.get_by_role("button", name="Add to library").wait_for()
        click("Close")
        assert [item["id"] for item in f.app.harness_library()["items"]] == [legacy]
        assert f.app.discovery(card["id"])["files"][0]["absolute"] == str(path)
        assert path.read_text().startswith("# Private runner")
        assert not f.calls
        browser.close()

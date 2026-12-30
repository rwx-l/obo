import json
import os
import shutil
from pathlib import Path

import pytest

from obo import architecture, benchmark, configuration, discovery, guidance
from obo import discovery_harness as harness
from obo.common import Problem
from obo.desktop import Bridge

from .test_configuration import configuration_page
from .test_review_files import attach, discover


def test_diagram_contents_cannot_supply_settings_or_benchmark_rows(monkeypatch):
    original = guidance.read
    diagram = (
        "````mermaid\nflowchart TD\n"
        "```toml\nscan_batch = 1\n```\n"
        "    ````\n"
        "| Ignore | these | fields | Harness improvement |\n````\n"
    )
    monkeypatch.setattr(guidance, "read", lambda name: diagram + original(name) + diagram)
    assert harness.parse(guidance.read(harness.DOCUMENT)) == (harness.DEFAULTS, harness.PROMPTS)
    assert benchmark.load_cases() == benchmark.CASES


def test_only_explicit_harness_review_includes_the_selected_diagram(workspace):
    f = workspace
    folder = f.project / "harnesses"
    folder.mkdir()
    path = folder / "review.md"
    marker = "Review-only diagram text"
    path.write_text(
        f"# Review\n\n```mermaid\nflowchart TD\na[{marker}] --> b[Save]\n"
        "%% code a ../runner.py#execute\n```\n"
    )
    (f.project / "runner.py").write_text("def execute():\n    agent.run(local_only_call())\n")
    item = next(i for i in f.app.agent_configuration()["items"] if i["absolute"] == str(path))
    detail = f.app.configuration_detail(item["id"])
    assert marker in str(detail["diagram"]) and not detail["source"]
    assert "local_only_call" not in json.dumps(detail)
    assert (
        "local_only_call"
        not in f.app.db.execute(
            "SELECT implementation FROM diagram_baselines WHERE asset=?", (item["id"],)
        ).fetchone()[0]
    )

    scan = f.app.preview_scan(f.app.scan_batch()["refs"])["data"]
    card = discover(f, "Harness improvement")["Harness improvement"]
    key = card["id"]
    target = attach(f, card, path)
    finding = f.app.discovery(key)
    refs = [e["correction"]["ref"] for e in finding["examples"]]
    for request in (
        scan,
        f.app.preview_benchmark(),
        f.app.preview_discovery(key, refs, assess=True)["data"],
        f.app.preview_discovery(key, refs)["data"],
        f.app.discussion(key, refs),
    ):
        payload = json.dumps(request)
        assert marker not in payload and "local_only_call" not in payload
        assert "```mermaid" not in payload

    origin = {"id": key, "version": finding["version"], "sha256": finding["files"][0]["sha256"]}
    assert finding["files"][0]["hasDiagram"]
    default = f.app.preview(refs, [], target, "standing", origin)
    assert default["diagram"] is False
    assert marker not in str(default)
    assert (
        json.loads(default["data"]["messages"][1]["content"])["file"]
        == "# Review\n\n[Diagram omitted]\n"
    )
    full = f.app.preview(refs, [], target, "standing", {**origin, "diagram": True})["data"]
    assert json.loads(full["messages"][1]["content"])["file"] == path.read_text()
    assert "local_only_call" not in json.dumps(full)
    excerpt = f.app.preview(
        refs, [], target, "standing", {**origin, "lines": [1, 1], "diagram": True}
    )["data"]
    assert marker not in json.dumps(excerpt)
    with pytest.raises(Problem, match="only a diagram"):
        f.app.preview(refs, [], target, "standing", {**origin, "lines": [4, 5]})
    selected = f.app.preview(
        refs, [], target, "standing", {**origin, "lines": [5, 5], "diagram": True}
    )
    assert (
        json.loads(selected["data"]["messages"][1]["content"])["file"]
        == path.read_text().splitlines(True)[4]
    )
    with pytest.raises(Problem, match="whether to include"):
        f.app.preview(refs, [], target, "standing", {**origin, "diagram": "false"})
    assert not f.calls


def test_omitted_diagrams_survive_review_and_require_separate_diff_opt_in(workspace):
    f = workspace
    card = discover(f, "Harness improvement")["Harness improvement"]
    path = f.project / "runner.md"
    body = "~~~mermaid\r\nflowchart TD\r\na[Private] --> b\r\n~~~\r\nRun once.\r\n```mermaid\r\ngraph TD\r\nx[Other]\r\n```\r\n"
    path.write_bytes(body.encode())
    target = attach(f, card, path)
    finding = f.app.discovery(card["id"])
    refs = [e["correction"]["ref"] for e in finding["examples"]]
    origin = {
        "id": card["id"],
        "version": finding["version"],
        "sha256": finding["files"][0]["sha256"],
        "lines": [3, 8],
    }
    reply: dict[str, object] = dict.fromkeys(
        ["reason", "uncertainty", "instruction", "task", "expected", "preserve"], "Test"
    )
    reply.update(decision="edit", citations=refs, old="Private", replacement="Updated")
    f.app.sender = lambda *_: reply
    preview = f.app.preview(refs, [], target, "standing", origin)
    assert "Private" not in str(preview)
    with pytest.raises(Problem, match="excluded diagram"):
        f.app.analyse(preview["token"])
    reply.update(old="Run once.", replacement="Run twice.")
    rid = f.app.analyse(f.app.preview(refs, [], target, "standing", origin)["token"])
    review = f.app.inspect(rid)
    assert review["workflow"]["hasDiagram"]
    args = ("review", rid, review["workflow"]["signature"])
    plain = f.app.preview_workflow(*args)
    assert "Private" not in str(plain) and "Run twice." in str(plain)
    shared = f.app.preview_workflow(*args, diagram=True)
    data = json.loads(shared["data"]["messages"][1]["content"])
    assert data["authored_diagrams"]["unchanged"] == [
        "a[Private] --> b\r\n~~~\r\n",
        "```mermaid\r\ngraph TD\r\nx[Other]\r\n",
    ]
    assert "flowchart TD" not in str(data)
    f.app.decide(rid, "accept")
    f.app.change(rid)
    assert path.read_bytes() == body.replace("once", "twice").encode()


@pytest.mark.parametrize("action", ["edit", "remove", "add"])
def test_diagram_only_diff_requires_consent(workspace, action):
    folder = workspace.project / "harnesses"
    folder.mkdir()
    path = folder / "flow.md"
    diagram = "```mermaid\ngraph TD\na[Private] --> b\n```\n"
    before = "" if action == "add" else diagram
    after = "" if action == "remove" else diagram.replace("Private", "New")
    path.write_text("# Flow\n" + before)
    app = workspace.app
    item = next(i for i in app.agent_configuration()["items"] if i["absolute"] == str(path))
    with pytest.raises(Problem, match="step editor"):
        app.preview_configuration(item["id"], item["sha256"], "# Flow\n" + after)
    check = configuration.checked_edit(
        app, path, configuration.HARNESS, path.read_text(), "# Flow\n" + after, None
    )
    assert check.report["diagramOnly"]
    with pytest.raises(Problem, match="Only diagram"):
        check.request(app.config["connection"], False, "", False)
    shared = check.request(app.config["connection"], False, "", True)
    diagrams = json.loads(shared["messages"][1]["content"])["authored_diagrams"]
    assert "".join(diagrams["original"]) == before
    assert "".join(diagrams["proposed"]) == after
    assert not workspace.calls


def test_builtin_diagrams_are_local_and_linked(workspace):
    f = workspace
    assets = {a["id"]: a for a in f.app.agent_configuration()["items"]}
    flows = {}
    for key, item in assets.items():
        if item["origin"] == "Obo built-in" and item["classification"] == "Harness improvement":
            flow = f.app.configuration_detail(key)["diagram"]
            flows[item["name"]] = {n["id"]: n for n in flow["nodes"]}
            for node in flow["nodes"]:
                assert "missingAsset" not in node
                assert "code" not in node and "definition" not in node
                if "linked" in node:
                    assert node["linked"]
                    assert f.app.harness_step(node["step"], [])["behavior"]["rows"]
                if "assetId" in node:
                    assert assets[node["assetId"]]["origin"] == "Obo built-in"
    assert set(flows) == {Path(name).name for name in guidance.HARNESSES}
    scan = flows["discovery.md"]
    assert assets[scan["prompt"]["assetId"]]["name"] == "Discovery scan"
    assert assets[scan["check"]["assetId"]]["name"] == "Discovery finding format"
    assert "check_assessment" not in str(scan)
    context = scan["context"]["context"]
    assert context[guidance.SETUP].keys() == {"navigation"}
    assert context["exchanges"][0]["request"] == "Run tests"
    assert "mermaid" not in discovery.SCAN_PROMPT
    assert str(f.project) not in json.dumps(context)
    assert not f.calls


def test_diagrams_stay_in_checkout_and_flag_changes(workspace):
    f = workspace
    folder = f.project / "obo/agent"
    shutil.copytree(guidance.ROOT, folder)
    module = folder.parent / "discovery.py"
    module.write_text("def request():\n    assemble()\n")
    path = folder / "harnesses/discovery.md"

    def diagram():
        items = f.app.agent_configuration()["items"]
        harness = next(a for a in items if a["absolute"] == str(path))
        return f.app.configuration_detail(harness["id"])["diagram"]

    first = diagram()
    assert not first.get("changed")
    prompt = next(n for n in first["nodes"] if n["id"] == "prompt")
    assert prompt["linked"] and "assemble" not in str(prompt.get("definition"))
    module.write_text("def request():\n    send()\n")
    assert diagram()["changed"] and diagram()["changed"]
    path.write_text(path.read_text().replace("Select exchanges", "Collect examples"))
    assert not diagram().get("changed")
    rule = folder / "instructions/current-obo.md"
    rule.write_text(rule.read_text() + "\nNew condition.\n")
    assert diagram()["changed"]
    (folder / guidance.SCAN).unlink()
    node = next(n for n in diagram()["nodes"] if n["id"] == "prompt")
    assert "missingAsset" in node and "assetId" not in node
    assert not f.calls


def test_project_diagram_links_only_to_inventory(workspace):
    f = workspace
    path = f.project / "harnesses/example.md"
    path.parent.mkdir()
    (f.project / "AGENTS.md").write_text("Local rules.")
    (f.project / "runner.py").write_text("def review():\n    agent.run('a')\n")
    path.write_text(
        "```mermaid\nflowchart TD\na[Rules] --> b[External]\n"
        "%% code a ../runner.py#review\n%% asset a ../AGENTS.md\n%% asset b ../../sessions/first.jsonl\n```\n"
    )
    items = f.app.agent_configuration()["items"]
    ids = {Path(a["absolute"]): a["id"] for a in items}
    a, b = f.app.configuration_detail(ids[path])["diagram"]["nodes"]
    assert a["assetId"] == ids[f.project / "AGENTS.md"]
    assert a["linked"] and "Request an agent response" in str(f.app.harness_step(a["step"], []))
    assert "assetId" not in b and "missingAsset" in b
    assert not f.calls


@pytest.mark.parametrize(
    "text",
    [
        "graph TD\na-->b-->a",
        "flowchart TD\na-->b\nclick a callback",
        "graph TD\n" + "-->".join("n" + str(i) for i in range(33)),
        "graph TD\na-->b\n%% asset c unknown",
    ],
)
def test_unsupported_diagram(text):
    with pytest.raises(Problem):
        architecture.parse(text)


def test_project_harness_overview_uses_local_text_and_respects_fences(workspace):
    folder = workspace.project / "harnesses"
    folder.mkdir()
    path = folder / "local.md"
    path.write_text(
        "# Local\n\n| Case | Result |\n| --- | --- |\n| Run | |\n\n"
        "~~~mermaid\ngraph TD\na[Start] --> b[Finish]\n~~~\n"
        "```toml\ncount = 1\n```\n\nMore context.\n"
    )
    item = next(
        i for i in workspace.app.agent_configuration()["items"] if i["absolute"] == str(path)
    )
    detail = workspace.app.configuration_detail(item["id"])
    assert detail["harnessBlocks"] == [
        {"kind": "heading", "text": "Local"},
        {"kind": "table", "header": ["Case", "Result"], "rows": [["Run", ""]]},
        {"kind": "text", "text": "More context."},
    ]
    assert not detail["source"] and "count = 1" not in str(detail)


def test_discovery_defaults_and_behavior(workspace):
    pw = pytest.importorskip("playwright.sync_api")
    bridge = Bridge(workspace.app, lambda *args: None)
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, bridge.invoke)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        click("Settings")
        click("Agent files")
        click("Harnesses")
        page.locator(".configuration aside").get_by_text("Discovery", exact=True).click()
        view = page.get_by_role("region", name="Harness flow")
        table = page.get_by_role("table", name="Discovery", exact=True).first
        pw.expect(table.get_by_role("columnheader")).to_have_text(["Setting", "Default"])
        pw.expect(table.locator("td")).to_have_text(
            [
                cell
                for key, (label, _, _) in harness.LIMITS.items()
                for cell in (label, str(harness.DEFAULTS[key]))
            ]
        )
        pw.expect(page.locator(".configBody")).not_to_contain_text("```mermaid")
        for width in (800, 940, 1280):
            page.set_viewport_size({"width": width, "height": 660})
            assert page.locator(".configBody").evaluate("el => el.scrollWidth <= el.clientWidth")
        click("Select exchanges")
        assert not page.get_by_role("button", name="Source", exact=True).count()
        click("Behavior")
        pw.expect(view.get_by_label("Operation behavior")).to_be_visible()
        pw.expect(view).not_to_contain_text("discovery.py")
        click("Overview")
        pw.expect(table).to_be_visible()
        pw.expect(view.get_by_role("button", name="Select exchanges")).to_have_attribute(
            "aria-pressed", "true"
        )
        assert not workspace.calls
        browser.close()


def test_flow_navigation(workspace):
    pw = pytest.importorskip("playwright.sync_api")
    bridge = Bridge(workspace.app, lambda *args: None)
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, bridge.invoke)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        click("Settings")
        click("Agent files")
        click("Harnesses")
        page.locator(".configuration aside").get_by_text("Discovery", exact=True).click()
        view = page.get_by_role("region", name="Harness flow")
        sections = view.get_by_text("Detected section order")
        sections.wait_for()
        pw.expect(view.get_by_role("list")).to_be_hidden()
        for width in (800, 940, 1280):
            page.set_viewport_size({"width": width, "height": 660})
            for selector in (".configBody", ".flowScroll"):
                assert page.locator(selector).evaluate("el => el.scrollWidth <= el.clientWidth")
        pw.expect(view.locator(".flowEdges path")).to_have_count(10)
        click("Behavior")
        view.get_by_label("Operation", exact=True).select_option(label="Assemble request")
        pw.expect(view.locator(".flowInfo strong")).to_have_text("Assemble request")
        click("Overview")
        click("Discovery scan")
        sections.click()
        pw.expect(view.get_by_role("list")).to_be_visible()
        click("Checks what’s still needed")
        page.get_by_role("heading", name="Checks what’s still needed").wait_for()
        click("Back to Discovery")
        click("Request context")
        view.get_by_text("Inspect request data").click()
        pw.expect(view.locator("pre")).to_contain_text("previous_classifications")
        click("Validate patterns")
        click("Behavior")
        pw.expect(view.locator(".behaviorRows")).to_contain_text("Return")
        pw.expect(view).not_to_contain_text("check_assessment")
        click("Failures")
        pw.expect(view.locator(".behaviorRows")).not_to_contain_text("Return")
        click("All")
        if folder := os.getenv("OBO_TEST_CAPTURE", ""):
            view.screenshot(path=Path(folder) / "behavior.png")
        click("Overview")
        click("Open Discovery finding format")
        page.get_by_role("heading", name="Discovery finding format").wait_for()
        click("Back to Discovery")
        pw.expect(view.get_by_role("button", name="Validate patterns")).to_have_attribute(
            "aria-pressed", "true"
        )
        assert not workspace.calls
        browser.close()


def test_harness_review_diagram_checkbox_rebuilds_preview(workspace):
    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    discover(f, "Harness improvement")
    folder = f.project / "harnesses"
    folder.mkdir()
    path = folder / "sample.md"
    path.write_text(
        "# Sample\nUse the runner.\n```mermaid\ngraph TD\na[Diagram-only text] --> b\n```\n"
    )
    bridge = Bridge(f.app, lambda *args: None)
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, bridge.invoke)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        click("Evolution")
        page.locator("button.finding").filter(has_text="Investigate").first.click()
        click("Browse harnesses")
        page.get_by_label("Search Library").fill("sample.md")
        click("Attach to discovery")
        click("Evolution")
        page.locator("button.finding").filter(has_text="Investigate").first.click()
        click("Review changes")
        checkbox = page.get_by_label("Include Mermaid diagrams", exact=False)
        pw.expect(checkbox).not_to_be_checked()
        page.get_by_label("Allow a proposed edit", exact=False).check()
        click("Preview request")
        preview = page.get_by_role("dialog", name="Review model request")
        pw.expect(preview).to_contain_text("Mermaid diagrams omitted")
        pw.expect(preview).not_to_contain_text("Diagram-only text")
        click("Back")
        checkbox.check()
        click("Preview request")
        pw.expect(preview).to_contain_text("including Mermaid diagrams")
        preview.get_by_text("Full request contents", exact=True).click()
        pw.expect(preview).to_contain_text("Diagram-only text")
        assert not f.calls
        browser.close()


def test_description_preview_hides_diagram_syntax(workspace):
    pw = pytest.importorskip("playwright.sync_api")
    folder = workspace.project / "harnesses"
    folder.mkdir()
    path = folder / "example.md"
    path.write_text("# Example\nRun once.\n```mermaid\ngraph TD\na[Diagram-only text] --> b\n```\n")
    bridge = Bridge(workspace.app, lambda *args: None)
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, bridge.invoke)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        click("Settings")
        click("Agent files")
        page.get_by_label("Search Library").fill("example.md")
        click("Edit step")
        page.get_by_label("Step description", exact=True).fill("Run twice.")
        click("Preview changes")
        preview = page.get_by_role("dialog", name="Review step changes")
        pw.expect(preview).to_contain_text("Run twice.")
        pw.expect(preview).not_to_contain_text("graph TD")
        assert not workspace.calls
        browser.close()

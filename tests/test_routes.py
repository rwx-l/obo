import json
import os
from pathlib import Path

import pytest

from obo import configuration
from obo.common import Problem
from obo.desktop import Bridge, document

from .test_configuration import asset
from .test_review_files import attach, discover

RUNNER = """
from pathlib import Path
A_PROMPT = Path("prompts/discover.md").read_text()

def pipeline():
    a = agent.run(A_PROMPT)
    if a.high_confidence:
        return agent.run(load_prompt("other/prompts/recommend.md"))
    b = llm.invoke(load_prompt("prompts/assess.md"))
    if not b.valid:
        return
    agent.run(load_prompt("diagnose.md"))
    agent.run(load_prompt("other/prompts/recommend.md"))

def separate():
    # agent.run(A_PROMPT)
    agent.run(pick_at_runtime())
"""

D = "Recommend the smallest concrete change and include a regression test."


def project(f):
    (f.project / "prompts").mkdir()
    (f.project / "other/prompts").mkdir(parents=True)
    for name in ["discover", "assess", "diagnose"]:
        (f.project / f"prompts/{name}.md").write_text(f"Purpose of {name}.")
    (f.project / "other/prompts/recommend.md").write_text(D)
    runner = f.project / "run.py"
    runner.write_text(RUNNER)
    return runner


def routes(f, name):
    key = asset(f.app, name)["id"]
    detail = f.app.configuration_detail(key)
    return detail["promptPaths"] if name == "run.py" else detail["routes"]


def names(paths):
    return [[s["name"] for s in p["steps"]] for p in paths]


def test_branching_loaders_early_returns_and_review(workspace):
    f = workspace
    runner = project(f)
    paths = routes(f, "discover.md")
    assert names(paths) == [
        ["Discover", "Recommend"],
        ["Discover", "Assess"],
        ["Discover", "Assess", "Diagnose", "Recommend"],
    ]
    assert paths[0]["conditions"] == ["If a.high_confidence"]
    assert paths[-1]["steps"][2]["confidence"] == "inferred"
    assert all(p["steps"][0]["target"] for p in paths)
    assert all(p["steps"][0]["confidence"] == "confirmed" for p in paths)
    assert len(routes(f, "assess.md")) == 2
    assert names(routes(f, "run.py")) == [*names(paths), ["Unknown prompt"]]
    item = asset(f.app, "discover.md")
    draft = f.app.preview_configuration(item["id"], item["sha256"], D)
    check = draft["workflow"]
    assert check["routes"] == paths and "Recommend" in check["warnings"][0]
    args = ("manual", draft["token"], check["signature"])
    preview = f.app.preview_workflow(*args)
    payload = json.loads(preview["data"]["messages"][1]["content"])
    assert "possible_routes" in payload and "nearby_documents" not in payload
    assert all(key not in str(payload) for key in ["run.py", "high_confidence", "assess.md"])
    preview = f.app.preview_workflow(*args, True)
    payload = json.loads(preview["data"]["messages"][1]["content"])
    peer = next(doc for doc in payload["nearby_documents"] if doc["text"] == D)
    assert peer["route_ids"] == [payload["possible_routes"][0]["calls"][1]["id"]]
    runner.write_text(RUNNER.replace("high_confidence", "verified"))
    with pytest.raises(Problem, match="context changed"):
        f.app.analyse_workflow(preview["token"])
    with pytest.raises(Problem, match="context changed"):
        f.app.save_configuration(draft["token"], check["signature"])
    assert not f.calls


@pytest.mark.parametrize("suffix", ["ts", "js"])
def test_named_imports_and_async_branches(workspace, suffix):
    f = workspace
    (f.project / f"templates.{suffix}").write_text(
        'export const scanPrompt = "Scan";\nexport const fixPrompt = "Fix";'
    )
    (f.project / f"agent.{suffix}").write_text("""
        import {scanPrompt as first, fixPrompt} from "./templates";
        async function work() {
          const result = await generateText({system: first});
          if (result.skip) return;
          await agent.run(fixPrompt);
        }
        // agent.run(fixPrompt)
        const example = "agent.run(fixPrompt)";
    """)
    assert names(routes(f, "scanPrompt")) == [["Scan"], ["Scan", "Fix"]]
    assert len(routes(f, "fixPrompt")) == 1


def test_local_helper_and_python_import_do_not_merge_scopes(workspace):
    f = workspace
    (f.project / "templates.py").write_text('SCAN_PROMPT="Scan"\nFIX_PROMPT="Fix"')
    (f.project / "flow.py").write_text("""
from templates import SCAN_PROMPT as start, FIX_PROMPT

def ask(template):
    return llm.invoke(template)

def workflow():
    ask(start)
    ask(FIX_PROMPT)

def other(start):
    agent.run(start)
    agent.run(FIX_PROMPT)
""")
    paths = routes(f, "SCAN_PROMPT")
    assert names(paths) == [["Scan", "Fix"]]
    assert paths[0]["steps"][0]["confidence"] == "inferred"
    assert names(routes(f, "FIX_PROMPT")) == [["Scan", "Fix"], ["Unknown prompt", "Fix"]]


def test_no_order_from_names_comments_parallel_calls_or_ambiguous_loads(workspace):
    f = workspace
    runner = project(f)
    (f.project / "other/prompts/discover.md").write_text("Other")
    runner.write_text("""
# agent.run(load_prompt("prompts/discover.md"))
agent.run(load_prompt("discover.md"))
agent.run(load_prompt(f"prompts/{name}.md"))
agent.run(load_prompt())
asyncio.gather(agent.run(load_prompt("prompts/assess.md")), agent.run(load_prompt("diagnose.md")))
""")
    assert not routes(f, "discover.md")
    assert not routes(f, "assess.md")
    assert names(routes(f, "run.py")) == [["Unknown prompt"] * 3]


def test_file_request_redacts_call_sites_and_checks_freshness(workspace):
    f = workspace
    runner = project(f)
    kind = "System prompt improvement"
    card = discover(f, kind)[kind]
    key = attach(f, card, f.project / "prompts/discover.md")
    detail = f.app.discovery(card["id"])
    refs = [example["correction"]["ref"] for example in detail["examples"]]
    origin = {
        "id": card["id"],
        "version": detail["version"],
        "sha256": detail["files"][0]["sha256"],
    }
    preview = f.app.preview(refs, [], key, "standing", origin)
    context = json.loads(preview["data"]["messages"][1]["content"])
    assert len(context["possible_routes"]) == 3
    assert "When possible_routes" in preview["data"]["messages"][0]["content"]
    assert all(v not in str(context) for v in (D, "high_confidence", "run.py", "A_PROMPT"))
    runner.write_text("")
    with pytest.raises(Problem, match="Workflow changed"):
        f.app.analyse(preview["token"])


def test_route_window(workspace):
    f = workspace
    project(f)
    pw = pytest.importorskip("playwright.sync_api")
    bridge = Bridge(f.app, lambda *args: None)
    with pw.sync_playwright() as runtime:
        browser = runtime.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = browser.new_page(viewport={"width": 940, "height": 660})
        page.set_default_timeout(4500)
        page.expose_function("invoke", bridge.invoke)
        page.set_content(document())
        page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                     dispatchEvent(new Event("pywebviewready"))}""")

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        click("Settings")
        click("Agent files")
        page.locator(".configuration .result").filter(has_text="discover.md").click()
        panel = page.get_by_role("region", name="Possible call order")
        pw.expect(panel.locator('[aria-current="step"]')).to_have_count(3)
        if folder := os.getenv("OBO_TEST_CAPTURE", ""):
            page.screenshot(path=Path(folder) / "routes.png")
        panel.get_by_role("button", name="Diagnose", exact=False).click()
        pw.expect(page.locator(".configTitle h2")).to_have_text("diagnose.md")
        page.locator(".configuration .result").filter(has_text="discover.md").click()
        click("Edit")
        editor = page.get_by_role("dialog")
        pw.expect(editor.locator(".routePath")).to_have_count(3)
        editor.get_by_label("Configuration source").fill(D)
        click("Preview diff")
        pw.expect(editor.locator(".routePath")).to_have_count(3)
        pw.expect(editor.get_by_role("alert")).to_contain_text("Recommend")
        pw.expect(editor.get_by_role("button", name="Save")).to_be_disabled()
        browser.close()


@pytest.mark.parametrize(
    ("name", "body"),
    [
        (
            "loop.py",
            'for p in [load_prompt("prompts/discover.md"),load_prompt("prompts/assess.md")]:\n  agent.run(p)',
        ),
        (
            "loop.ts",
            'for(const p of [loadPrompt("prompts/discover.md"),loadPrompt("prompts/assess.md")]) {await agent.run(p)}',
        ),
    ],
)
def test_literal_sequences(workspace, name, body):
    f = workspace
    runner = project(f)
    runner.write_text("")
    (f.project / name).write_text(body)
    assert names(routes(f, "discover.md")) == [["Discover", "Assess"]]


def test_reordered_harness_shows_draft_and_requires_confirmation(workspace):
    f = workspace
    runner = project(f)
    item = asset(f.app, "run.py")
    proposal = 'agent.run(load_prompt("prompts/assess.md"))\nagent.run(A_PROMPT)\n'
    draft = RUNNER.split("def pipeline")[0] + proposal
    check = configuration.checked_edit(f.app, runner, configuration.HARNESS, RUNNER, draft, None)
    assert names(check.report["routes"]) == [["Assess", "Discover"]]
    assert "call order" in check.report["warnings"][0]
    with pytest.raises(Problem, match="warnings"):
        check.confirm("")
    with pytest.raises(Problem, match="step editor"):
        f.app.preview_configuration(item["id"], item["sha256"], draft)
    assert runner.read_text() == RUNNER

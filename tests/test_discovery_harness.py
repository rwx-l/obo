import json

import pytest

from obo import discovery, guidance
from obo import discovery_harness as harness
from obo.app import App
from obo.common import MeteredReply, Problem
from obo.desktop import Bridge

from .support import CONNECTION, PACKAGE_ASSESSMENT, project
from .test_benchmark import perfect
from .test_configuration import configuration_page


def proposal(app, **changes):
    current = app.discovery_harness()["current"]
    return app.preview_harness(current["version"], {**current["settings"], **changes})


def synthetic(settings, data):
    prompt, evidence = [m["content"] for m in data["messages"]]
    ctx = json.loads(evidence)
    assert ctx["current_obo"].keys() == {"navigation"}
    assert "current_assets" not in ctx and "expected" not in ctx
    if "exchanges" in ctx:
        return perfect(settings, data)
    examples = ctx["examples"]
    refs = [e["id"] for e in examples]
    positive = "evidence rule" in examples[0]["request"]
    if prompt == discovery.ASSESS_PROMPT:
        result = {"assessment": PACKAGE_ASSESSMENT if positive else None, "citations": refs}
    elif prompt == discovery.PROMPT:
        result = {"finding": None, "citations": refs}
        if positive:
            result.update(
                classification="Instruction improvement",
                finding="Cite every source",
                explanation="First source only",
                uncertainty="Check",
                next_step="Review the rule",
            )
    else:
        assert prompt == guidance.text(guidance.DISCUSS)
        reply = "CHANGE" if positive else "KEEP"
        code = "R42" if positive else "R17"
        result = {"reply": reply + (" " + code if code in str(ctx["previous"]) else "")}
    return MeteredReply(result, 10, 5)


def test_all_operations_link_to_code_and_prompts(workspace):
    app = workspace.app
    items = {i["id"]: i for i in app.agent_configuration()["items"]}
    asset = next(i for i in items.values() if i.get("discoveryHarness"))
    detail = app.configuration_detail(asset["id"])
    diagrams = [detail["diagram"], *detail["otherDiagrams"]]
    assert [d["title"].lower() for d in diagrams] == list(harness.OPERATIONS)
    for job, d in zip(harness.OPERATIONS, diagrams, strict=True):
        for node in d["nodes"]:
            assert "missingAsset" not in node
            assert "code" not in node
            if "linked" in node:
                assert node["linked"] and app.harness_step(node["step"], [])["behavior"]["rows"], (
                    node
                )
        item = next(i for i in items.values() if i["absolute"].endswith(harness.PROMPTS[job]))
        assert item["id"] in asset["includes"]
        assert asset["id"] in item["workflows"]
        assert any(node.get("assetId") == item["id"] for node in d["nodes"])
    assert harness.parse(guidance.read(harness.DOCUMENT)) == (harness.DEFAULTS, harness.PROMPTS)
    with pytest.raises(Problem, match="corresponding"):
        harness.parse(guidance.read(harness.DOCUMENT).replace(guidance.SCAN, guidance.DISCUSS))
    assert not workspace.calls


@pytest.mark.parametrize(
    "changes",
    [
        {"scan_batch": True},
        {"previous_pattern_limit": -1},
        {"discussion_turns": 33},
        {"assessment_min_examples": 5, "assessment_max_examples": 3},
        {"diagnosis_max_examples": 9},
        {"scan_output_tokens": 0},
        {"skip_approval": 1},
    ],
)
def test_reject_invalid_settings(workspace, changes):
    with pytest.raises(Problem):
        proposal(workspace.app, **changes)
    assert not workspace.calls


def test_compare_isolated_then_adopt_and_restore(workspace):
    f = workspace
    app = f.app
    initial = app.discovery_harness()

    def send(settings, data):
        f.calls.append(data)
        assert harness.effective(app.config) == harness.DEFAULTS
        return synthetic(settings, data)

    app.sender = send
    preview = proposal(
        app,
        scan_batch=6,
        discussion_turns=0,
        scan_output_tokens=4900,
        diagnosis_max_examples=1,
        assessment_max_examples=4,
    )
    assert not f.calls and preview["requests"] == 37
    result = app.compare_harness(preview["token"])
    assert len(f.calls) == preview["requests"]
    assert result["regressions"] == [["discussion", "memory"]]
    for side in ("current", "proposed"):
        run = result[side]
        assert run["requests"] == run["metered"]
        assert run["inputs"] == run["outputs"] * 2
        assert run["version"] == preview[side]["version"]
        assert set(run["operations"]) == set(harness.OPERATIONS)
        for op in run["operations"].values():
            assert op["scores"]["classification"] == op["scores"]["repeatability"] == 1
            assert not op["false_positives"]
    assert result["proposed"]["operations"]["assessment"]["details"][0]["examples"] == 4
    assert result["proposed"]["operations"]["diagnosis"]["details"][0]["examples"] == 1
    assert result["proposed"]["operations"]["scan"]["requests"] == 8
    assert not app.scan_batch()["runs"] and not app.discoveries()
    assert not app.metrics()["benchmarks"]
    assert app.discovery_harness()["current"] == initial["current"]
    assert app.discovery_harness()["history"] == [result]
    app.adopt_harness(preview["adoption"])
    with pytest.raises(Problem, match="expired"):
        app.adopt_harness(preview["adoption"])
    assert app.discovery_harness()["current"] == preview["proposed"]
    assert app.scan_batch()["size"] == 6
    assert app.preview_scan(app.scan_batch()["refs"])["data"]["max_completion_tokens"] == 4900
    assert app.preview_benchmark()["requests"] == 8
    project(f, "second")
    assert app.discovery_harness()["current"] == initial["current"]
    assert not app.discovery_harness()["history"]
    app.switch(str(f.project))
    assert app.discovery_harness()["current"] == preview["proposed"]
    reset = proposal(app, **harness.DEFAULTS)
    app.adopt_harness(reset["adoption"])
    assert "discovery" not in app.config
    assert len(app.discovery_harness()["versions"]) == 3
    app.delete("DELETE")
    assert not app.discovery_harness()["history"]


def test_no_partial_scores_or_stale_adoption(workspace):
    app = workspace.app

    def stop(settings, data):
        app.stop_scan.set()
        return synthetic(settings, data)

    app.sender = stop
    preview = proposal(app, scan_batch=10)
    with pytest.raises(Problem, match="stopped"):
        app.compare_harness(preview["token"])
    assert not app.active_scan
    with pytest.raises(Problem, match="expired"):
        app.adopt_harness(preview["adoption"])
    app.sender = lambda *_: {"bad": True}
    with pytest.raises(Problem, match="Invalid discovery"):
        app.compare_harness(proposal(app, scan_batch=10)["token"])
    assert not app.discovery_harness()["history"]
    preview = proposal(app, scan_batch=10)
    app.config["connection"]["model"] = "changed"
    with pytest.raises(Problem, match="expired"):
        app.compare_harness(preview["token"])


def test_approved_limits_and_hints(workspace):
    app = workspace.app
    preview = proposal(
        app,
        previous_pattern_limit=0,
        scan_batch=1,
        assessment_min_examples=3,
        diagnosis_max_examples=1,
    )
    app.adopt_harness(preview["adoption"])
    batch = app.scan_batch()
    scan = app.preview_scan(batch["refs"])
    assert batch["previous_limit"] == 0
    assert batch["size"] == 1 and len(scan["additional"]) == len(batch["refs"]) - 1
    _, ctx, _ = discovery.request(app.config, [], {"id": ("Prior title", None)})
    assert ctx["previous"] == {}
    for assess in (True, False):
        with pytest.raises(Problem, match="Select"):
            app.preview_discovery("pattern", ["a", "b"], assess)
    assert not workspace.calls


def test_harness_comparison_in_window(workspace):
    pw = pytest.importorskip("playwright.sync_api")
    app = workspace.app
    app.sender = synthetic
    bridge = Bridge(app, lambda *args: None)
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, bridge.invoke)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        click("Settings")
        click("Agent files")
        click("Harnesses")
        page.locator(".configuration aside").get_by_text("Discovery", exact=True).click()
        for operation in ("Assessment", "Diagnosis", "Discussion", "Scan"):
            click(operation)
            flow = page.get_by_role("region", name="Harness flow")
            active = flow.get_by_role("button", name=operation, exact=True)
            pw.expect(active).to_be_focused()
            pw.expect(active).to_have_attribute("aria-pressed", "true")
            pw.expect(flow.locator(".flowInfo strong")).to_have_text(
                "Discovery " + operation.lower()
            )
        click("Settings and evaluation")
        page.get_by_label("Discussion turns kept").fill("0")
        click("Review changes")
        dialog = page.get_by_role("dialog")
        pw.expect(dialog).to_contain_text("34 manual requests")
        pw.expect(page.get_by_role("button", name="Run evaluation")).to_be_disabled()
        page.get_by_role(
            "checkbox", name="I checked the synthetic cases and expected answers."
        ).check()
        click("Run evaluation")
        pw.expect(dialog).to_contain_text("discussion memory")
        for width in (800, 940, 1280):
            page.set_viewport_size({"width": width, "height": 660})
            assert dialog.locator(".scroll").evaluate("el=>el.scrollWidth<=el.clientWidth")
        click("Adopt configuration")
        click("Confirm adoption")
        pw.expect(page.get_by_role("status")).to_contain_text("Project settings adopted.")
        assert app.config["discovery"]["discussion_turns"] == 0
        click("Settings and evaluation")
        pw.expect(dialog).to_contain_text("Past comparisons · 1")
        browser.close()


def test_offline_limits_survive_restart_and_apply_to_scheduled_scan(workspace):

    f = workspace
    f.app.settings()
    f.app.configure({"endpoint": "", "model": "", "secret": ""})
    preview = proposal(f.app, scan_batch=1, scan_output_tokens=4200, previous_pattern_limit=0)
    assert not preview["model"]
    f.app.adopt_harness(preview["adoption"])
    f.app.close()
    sent = []

    def send(_, data):
        sent.append(data)
        return {"patterns": []}

    f.app = App(f.home, send)
    assert f.app.discovery_harness()["current"] == preview["proposed"]
    f.app.settings()

    f.app.configure(CONNECTION, {"mode": "automatic", "exchanges": 1, "daily": 1})
    f.app.check_discovery(f.app.schedule_scope(), send)
    assert len(sent) == 1
    assert sent[0]["max_completion_tokens"] == 4200
    context = json.loads(sent[0]["messages"][1]["content"])
    assert len(context["exchanges"]) == 1 and not context["previous"]
    assert "current_assets" not in context
    assert f.app.info()["schedule_status"]["remaining"] == 0


def test_preview_warns_about_unexercised_settings_and_keeps_unmetered_usage_unknown(workspace):
    app = workspace.app
    app.sender = lambda *args: dict(synthetic(*args))
    plan = proposal(app, scan_batch=16, discussion_turns=12, previous_pattern_limit=48)
    assert len(plan["limitations"]) == 2
    assert not any("discussion" in note for note in plan["limitations"])
    result = app.compare_harness(plan["token"])
    assert not result["regressions"]
    assert result["limitations"] == plan["limitations"]
    assert result["current"]["metered"] == result["proposed"]["metered"] == 0
    assert result["current"]["requests"] == 17
    with pytest.raises(Problem, match="expired"):
        app.compare_harness(plan["token"])


def test_discussion_recall_covers_the_default_and_a_longer_history(workspace):
    from obo import comparison

    app = workspace.app
    for limit, recall in ((1, 0), (2, 0.5), (8, 0.5), (12, 1)):
        cfg = {**app.config, "discovery": {**harness.DEFAULTS, "discussion_turns": limit}}
        run = comparison.evaluate(cfg, synthetic, lambda: None, jobs=("discussion",))
        scores = run["operations"]["discussion"]["scores"]
        assert scores["memory"] == recall
        assert scores["classification"] == scores["repeatability"] == 1

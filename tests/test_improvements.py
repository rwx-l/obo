import json
import os
from datetime import UTC, datetime, timedelta

import pytest

from obo import discovery_harness as harness
from obo import improvements
from obo.common import Problem
from obo.desktop import Bridge, document

from .support import CONNECTION
from .test_batches import baseline
from .test_discovery_harness import proposal


def review(f):
    return f.app.check_improvements(str(f.project), str(f.source))["review"]


def test_manual_offline_checks_prepare_settings_without_adopting(workspace):
    f = workspace
    f.app.configure({"model": "", "endpoint": "", "secret": ""})
    assert not f.app.schedule_scope() and not review(f)["suggestions"]
    change = proposal(f.app, discussion_turns=0, previous_pattern_limit=1)
    f.app.adopt_harness(change["adoption"])
    current = f.app.discovery_harness()["current"]
    first = review(f)
    assert first["version"] == current["version"]
    discussion, scan = first["suggestions"]
    assert "0 of 2 earlier turns" in discussion["evidence"]
    assert discussion["settings"] == {**current["settings"], "discussion_turns": 2}
    assert "1 of 5 matching hints" in scan["evidence"]
    assert scan["settings"] == {**current["settings"], "previous_pattern_limit": 5}
    assert review(f)["suggestions"] == first["suggestions"]
    assert f.app.discovery_harness()["current"] == current
    assert not f.calls
    with pytest.raises(Problem, match="Refresh"):
        f.app.check_improvements("other", str(f.source))


def test_periodic_review_refreshes_outcomes_even_without_asset_changes(workspace):
    f = workspace
    baseline(f)
    app = f.app
    app.configure(CONNECTION, {"experiments": "off"})
    assert app.schedule_scope() is None
    (batch,) = review(f)["suggestions"]
    assert "12 and 24" in batch["action"]
    keys = [r["id"] for r in app.overview()["executions"]]
    for key in keys:
        app.rate_execution(key, "missed")
    first = review(f)["suggestions"]
    assert len(first) == 2 and first[0]["title"] == "Scan · 2 missed goals"
    assert all(f"#{key}" in first[0]["evidence"] for key in keys)
    app.rate_execution(keys[0], "met")
    assert review(f)["suggestions"] == [batch]
    future = (datetime.now(UTC) + timedelta(days=31)).isoformat()
    assert not improvements.review(app.db, app.config, future)["suggestions"]
    app.configure({**CONNECTION, "model": "changed"})
    assert not review(f)["suggestions"]


def test_repeated_request_failures_expire_on_delete(workspace):
    f = workspace
    f.app.sender = lambda *_: {"bad": True}
    for _ in range(2):
        plan = f.app.preview_scan(f.app.scan_batch()["refs"])
        with pytest.raises(Problem):
            f.app.analyse_scan(plan["token"])
    (suggestion,) = review(f)["suggestions"]
    assert "2 failed requests" in suggestion["title"]
    assert "settings" not in suggestion
    assert "Install pytest" not in json.dumps(suggestion)
    f.app.delete("DELETE")
    assert not review(f)["suggestions"]


def test_default_timer_runs_across_tabs_and_prepares_review(workspace):
    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    # With experiments off, the review proposes more turns before any long discussion.
    f.app.configure(CONNECTION, {"experiments": "off"})
    f.app.adopt_harness(proposal(f.app, discussion_turns=0)["adoption"])
    bridge = Bridge(f.app, None)
    with pw.sync_playwright() as runtime:
        browser = runtime.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = browser.new_page(viewport={"width": 940, "height": 660})
        page.set_default_timeout(5000)
        page.clock.install()
        page.expose_function("invoke", bridge.invoke)
        page.set_content(document())
        page.evaluate("""() => {
            window.checks=0;
            window.pywebview={api:{invoke:async(action,args)=>{
              const result=await window.invoke(action,args);
              if(action==='check_improvements' && result.value) window.checks++;
              return result;
            }}};
            dispatchEvent(new Event("pywebviewready"))
        }""")

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        page.wait_for_function("window.checks===1")
        click("Codex")
        page.clock.fast_forward(301000)
        page.wait_for_function("window.checks===2")
        click("Evolution")
        page.wait_for_function("window.checks===3")
        page.get_by_text("0 of 2 earlier turns", exact=False).first.wait_for()
        click("Review proposed settings")
        assert page.get_by_label("Discussion turns kept").input_value() == "2"
        page.clock.fast_forward(301000)
        assert page.evaluate("window.checks") == 3
        assert harness.effective(f.app.config)["discussion_turns"] == 0
        assert not f.calls
        browser.close()

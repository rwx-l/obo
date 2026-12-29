import json
import os
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from obo import subscription
from obo.common import MeteredReply, Problem
from obo.desktop import Bridge, document

from .support import Fixture, conversation, project


@pytest.fixture
def f(tmp_path):
    fixture = Fixture(tmp_path)
    fixture.setup()
    fixture.app.configure({"provider": "codex"})
    try:
        yield fixture
    finally:
        fixture.app.close()


def sample(remaining=87):
    stamp = int(time.time())
    today = datetime.now(UTC).date()
    return subscription.snapshot(
        {
            "rateLimits": {
                "primary": {
                    "usedPercent": 100 - remaining,
                    "windowDurationMins": 10080,
                    "resetsAt": stamp + 6 * 86400,
                },
                "planType": "prolite",
                "credits": {"balance": "0"},
            },
            "rateLimitResetCredits": {"availableCount": 0},
        },
        {
            "dailyUsageBuckets": [
                {"startDate": (today - timedelta(days=i)).isoformat(), "tokens": (1 + i) * 1000}
                for i in range(28)
            ],
            "summary": {"lifetimeTokens": 4100056789, "peakDailyTokens": 3500000},
        },
        stamp,
    )


def test_protocol_receives_only_account_reads(tmp_path, monkeypatch):
    cli = tmp_path / "codex"
    cli.write_text("""#!/usr/bin/env python3
import json,os,sys
assert sys.argv[1:]==['app-server','--stdio','--forced-login-method','chatgpt']
assert os.getcwd()=='/' and 'OPENAI_API_KEY' not in os.environ
def receive(name):
    req=json.loads(input())
    assert req['method']==name
    return req
def reply(id,data):
    print(json.dumps({'id':id,'result':data}),flush=True)
init=receive('initialize')
reply(init['id'],{})
receive('initialized')
limits=receive('account/rateLimits/read')
usage=receive('account/usage/read')
reply(usage['id'],{'dailyUsageBuckets':[{'startDate':'2026-12-22','tokens':12}], 'private':'secret'})
reply(limits['id'],{'rateLimitsByLimitId':{'codex':{'primary':{'usedPercent':10,'windowDurationMins':300},'secondary':{'usedPercent':45,'windowDurationMins':10080}}}})
""")
    cli.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("OPENAI_API_KEY", "unused")
    result = subscription.read()
    assert [w["remaining"] for w in result["windows"]] == [90, 55]
    assert result["days"] == {"2026-12-22": 12}
    assert "secret" not in json.dumps(result)
    assert result["credits"] is None and result["lifetime"] is None
    cli.write_text("#!/bin/sh\nsleep 60\n")
    monkeypatch.setattr(subscription, "TIMEOUT", 0.1)
    with pytest.raises(Problem, match="unavailable"):
        subscription.read()


def test_invalid_expired_and_missing_windows():
    data = subscription.snapshot(
        {
            "rateLimits": {
                "primary": {"usedPercent": 10, "resetsAt": 100},
                "secondary": {"usedPercent": False},
            }
        },
        None,
        101,
    )
    assert data["windows"] == [] and data["days"] == {} and data["resets"] is None


def test_guard_before_each_automatic_request_and_manual_unaffected(f, monkeypatch):
    conversation(f, "many", repeat=12)
    f.app.configure({"provider": "codex"}, {"mode": "automatic", "exchanges": 1})
    bridge = Bridge(f.app, None)
    project_id = str(f.project)
    for n in (True, -1, 100, 2.5):
        assert "error" in bridge.invoke("set_codex_reserve", [project_id, n])
    assert bridge.invoke("set_codex_reserve", [project_id, 20]) == {"value": 20}
    calls = iter([sample(21), sample(20)])

    def read(limits_only):
        assert limits_only
        return next(calls)

    monkeypatch.setattr(subscription, "read", read)

    def send(_, data):
        f.calls.append(data)
        return MeteredReply({"patterns": []}, 23, 7)

    f.app.sender = send
    info = bridge.invoke("check_discovery", [f.app.schedule_scope()])["value"]
    status = info["schedule_status"]
    assert len(f.calls) == 1 and status["remaining"] == 9 and status["pending"] == 1
    assert "20%" in status["paused"]
    monkeypatch.setattr(subscription, "read", lambda **kwargs: subscription.snapshot({}, None, 1))
    info = bridge.invoke("resume_discovery", [f.app.schedule_scope()])["value"]
    assert len(f.calls) == 1 and "unavailable" in info["schedule_status"]["paused"]
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    stats = bridge.invoke("codex_usage", [project_id])["value"]
    assert stats["reserve"] == 20
    assert sum(r["tokens"] for r in stats["project"].values()) == 60
    project(f, "elsewhere")
    assert "error" in bridge.invoke("codex_usage", [project_id])
    assert f.app.codex_reserve() == 0
    f.app.switch(project_id)
    assert f.app.codex_reserve() == 20
    f.app.delete("DELETE")
    assert not subscription.project_usage(f.app.db, project_id)


def test_bottom_bar_and_codex_overlay(f, monkeypatch):
    playwright = pytest.importorskip("playwright.sync_api")
    bridge = Bridge(f.app, None)
    from unittest.mock import Mock

    terminal = Mock()
    bridge.terminal = terminal
    terminal.select.return_value = None
    account = sample()
    monkeypatch.setattr(subscription, "read", lambda: account)
    subscription.record(
        f.app.db, str(f.project), datetime.now(UTC).isoformat(), MeteredReply({}, 200, 80)
    )
    with playwright.sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = browser.new_page(viewport={"width": 940, "height": 660})
        page.set_default_timeout(4000)
        page.expose_function("invoke", bridge.invoke)
        page.set_content(document())
        page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                        dispatchEvent(new Event("pywebviewready"))}""")

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        page.locator(".status").get_by_text("Weekly · 87% left", exact=False).wait_for()
        assert page.locator(".status").evaluate("el=>el.scrollWidth<=el.clientWidth")
        click("Codex")
        page.locator(".codexBar").wait_for()
        assert not page.locator(".codexBar select").count()
        assert page.locator(".codexBar").evaluate("el=>el.scrollWidth<=el.clientWidth")
        click("Codex usage")
        dialog = page.get_by_role("dialog", name="Codex usage")
        dialog.get_by_text("280 · ≈1%").wait_for()
        assert dialog.evaluate("el=>el.scrollWidth<=el.clientWidth")
        if folder := os.getenv("OBO_TEST_CAPTURE", ""):
            page.screenshot(path=Path(folder) / "quota.png")
        click("Weekly")
        assert page.locator(".usageChart strong").count() == 4
        page.get_by_label("Codex reserve percent").fill("15")
        click("Save reserve")
        page.get_by_text("Quota protection · 15% reserve").wait_for()
        assert terminal.select.call_args.args == (None,)
        page.expose_function(
            "terminal_visible", lambda: terminal.select.call_args.args == (str(f.project),)
        )

        def unavailable():
            raise Problem("private error")

        monkeypatch.setattr(subscription, "read", unavailable)
        click("Refresh usage")
        page.get_by_text("Codex usage unavailable", exact=False).wait_for()
        assert not page.get_by_text("Weekly · 87% left", exact=False).count()
        page.keyboard.press("Escape")
        dialog.wait_for(state="hidden")
        page.wait_for_function("() => window.terminal_visible()")
        assert terminal.select.call_args.args == (str(f.project),)
        assert not f.calls
        browser.close()

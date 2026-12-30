import shutil
import threading
from importlib import import_module
from pathlib import Path
from unittest.mock import Mock

import pytest

from dev import ROOT, Development, sources
from obo import guidance
from obo.app import App
from obo.common import Problem
from obo.desktop import Bridge


@pytest.fixture
def dev(tmp_path):
    root = tmp_path / "checkout"
    shutil.copytree(ROOT / "obo", root / "obo")
    assets = root / "obo/assets"
    assets.mkdir(exist_ok=True)
    for name, content in (("app.js", ""), ("style.css", ""), ("navigation.json", "{}")):
        (assets / name).write_text(content)
    window = Mock()
    window.title = "Obo"
    window.events.loaded.wait.return_value = False  # Drive reloads directly.
    window.evaluate_js.return_value = "obo"
    bridge = Bridge(App(tmp_path / "state"), lambda: None)
    bridge.terminal = Mock()
    runtime = Development(window, bridge, root)
    try:
        yield runtime
    finally:
        runtime.close()


def test_only_the_trusted_checkout_is_added_to_terminal_targets(dev):
    target = [str(dev.root)]
    assert "error" in dev.bridge.invoke("codex_tab", target)
    assert "error" in dev.invoke("codex_tab", [str(dev.root.parent)])
    dev.invoke("codex_tab", target)
    dev.bridge.terminal.select.assert_called_once_with(str(dev.root))


def test_bad_edit_preserves_running_backend_and_retry_keeps_lock(dev):
    old = dev.bridge
    home = old._app.home
    changed = {Path("obo/app.py")}
    path = dev.root / "obo/app.py"
    original = path.read_text()
    path.write_text("def incomplete(")
    with pytest.raises(SyntaxError):
        dev.reload(changed, sources(dev.root))
    dev.window.load_html.assert_not_called()
    assert "value" in dev.invoke("info", [])
    path.write_text(original)
    assert dev.reload(changed, sources(dev.root))
    assert dev.bridge is not old
    assert dev.bridge.terminal is old.terminal
    assert old._app.guard.closed
    with pytest.raises(Problem, match="already open"):
        App(home)
    assert "value" in dev.invoke("info", [])


def test_reload_waits_for_running_call_and_dialog(dev):
    started = threading.Event()
    release = threading.Event()
    pending = threading.Event()
    dev.window.set_title.side_effect = lambda title: pending.set()

    def busy():
        started.set()
        release.wait(5)

    dev.bridge._app.info = busy
    worker = threading.Thread(target=dev.invoke, args=("info", []))
    worker.start()
    assert started.wait(2)
    reload = threading.Thread(target=dev.reload, args=({Path("obo/app.py")}, sources(dev.root)))
    reload.start()
    try:
        assert pending.wait(3)
        dev.window.load_html.assert_not_called()
        dev.window.evaluate_js.return_value = None
        release.set()
        worker.join(2)
        pending.clear()
        assert pending.wait(2)
        dev.window.load_html.assert_not_called()
        dev.window.evaluate_js.return_value = "Evolution"
        reload.join(3)
        dev.window.load_html.assert_called_once()
        assert 'data-resume="Evolution"' in dev.window.load_html.call_args.args[0]
    finally:
        release.set()


def test_markdown_change_reloads_the_backend(dev):
    path = Path("obo/agent/instructions/discovery-scope.md")
    source = dev.root / path
    before = sources(dev.root)
    source.write_text("Updated scope.\n" + source.read_text())
    latest = sources(dev.root)
    assert latest[path] != before[path]
    assert dev.reload({path}, latest)
    app = import_module(type(dev.bridge._app).__module__)
    discovery = app.discovery
    assert discovery.ASSESS_PROMPT.startswith("Updated scope.\n")
    assert discovery.SCAN_PROMPT.startswith("Updated scope.\n")


def test_checkout_rejects_extra_launch_arguments(dev):
    target = str(dev.root)
    for args in (
        [target, "--search"],
        [target, "read-only"],
        [target, "workspace-write"],
        [target, None],
        [target, "read-only", "more"],
        [str(dev.root.parent), "workspace-write"],
        [None, "workspace-write"],
    ):
        assert "error" in dev.invoke("codex_tab", args)
    dev.bridge.terminal.select.assert_not_called()


def test_dataset_reload_changes_the_suite_without_changing_discovery(dev):
    path = Path("obo/evaluation/discovery.json")
    source = dev.root / path
    app = import_module(type(dev.bridge._app).__module__)
    before = sources(dev.root)
    source.write_text(source.read_text().replace("Define invoice export", "Define export"))
    latest = sources(dev.root)
    assert latest[path] != before[path]
    assert dev.reload({path}, latest)
    changed = import_module(type(dev.bridge._app).__module__)
    assert changed.benchmark.CASES[0][0] == "Define export"
    assert changed.benchmark.SUITE != app.benchmark.SUITE
    assert changed.harness.snapshot({}, {}) == app.harness.snapshot({}, {})


def test_model_limits_reload_without_a_harness(dev):
    path = Path("obo/agent/model-requests.toml")
    source = dev.root / path
    app = import_module(type(dev.bridge._app).__module__)
    before = app.harness.snapshot({}, {})
    previous = sources(dev.root)
    source.write_text(
        "review_output_tokens = 2400\napi_timeout_seconds = 50\ncodex_timeout_seconds = 80\n"
    )
    latest = sources(dev.root)
    assert latest[path] != previous[path]
    assert dev.reload({path}, latest)
    changed = import_module(type(dev.bridge._app).__module__)
    assert changed.model.TIMEOUT == 50 and changed.codex.TIMEOUT == 80
    assert changed.model.request({"model": "test"}, {})["max_completion_tokens"] == 2400
    assert changed.harness.snapshot({}, {})["dependencies"] != before["dependencies"]
    assert app.harness.snapshot({}, {}) == before


@pytest.mark.parametrize("value", ["true", "0", "100001", "1.5", "invalid"])
def test_invalid_provider_limits_are_rejected(value):
    source = (
        f"review_output_tokens = {value}\napi_timeout_seconds = 45\ncodex_timeout_seconds = 120"
    )
    with pytest.raises(Problem, match="model-requests.toml"):
        guidance.request_settings(source)


def test_provider_limits_require_exactly_the_supported_keys():
    source = guidance.read("model-requests.toml")
    for invalid in ("", source + "\nprovider = 'other'"):
        with pytest.raises(Problem, match="model-requests.toml"):
            guidance.request_settings(invalid)

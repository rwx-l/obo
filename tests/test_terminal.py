"""The interactive CLI receives fixed launch arguments, never a shell command."""

import pytest

from obo import terminal


def test_launch_binds_project_and_permissions(tmp_path, monkeypatch):
    project = tmp_path / "project with $spaces"
    project.mkdir()
    cli = tmp_path / "codex"
    cli.touch(mode=0o700)
    monkeypatch.setenv("PATH", str(tmp_path))
    assert terminal.launch_args(str(project)) == [
        str(cli),
        "--cd",
        str(project),
        "--sandbox",
        "workspace-write",
        "--ask-for-approval",
        "on-request",
        "-c",
        'approvals_reviewer="user"',
        "--no-daemon",
        "--no-alt-screen",
    ]


@pytest.fixture
def tabs(tmp_path, monkeypatch):
    import sys
    from unittest.mock import MagicMock, Mock

    gtk = Mock()
    gtk.glib.idle_add.side_effect = lambda fn, *args: fn(*args)
    gtk.BrowserView.instances = {"test": Mock()}
    gi = Mock()
    vte = gi.repository.Vte
    vte.Terminal.side_effect = Mock
    gtk.gtk.Box.side_effect = Mock
    gtk.gtk.Button.side_effect = lambda **kwargs: Mock(**kwargs)
    monkeypatch.setitem(sys.modules, "webview.platforms.gtk", gtk)
    monkeypatch.setitem(sys.modules, "gi", gi)
    monkeypatch.setitem(sys.modules, "gi.repository", gi.repository)
    window = Mock(uid="test")
    window.events.closing = MagicMock()
    cli = tmp_path / "codex"
    cli.touch(mode=0o700)
    monkeypatch.setenv("PATH", str(tmp_path))
    return terminal.CodexTabs(window)


def test_one_workspace_terminal_per_folder(tmp_path, tabs):
    project = str(tmp_path)
    second = tmp_path / "second"
    second.mkdir()
    tabs.select(project)
    first = tabs.visible
    tabs.select(None)
    assert tabs.visible is None
    tabs.select(str(second))
    other = tabs.visible
    assert other is not first
    tabs.select(project)
    assert tabs.visible is first
    for session, folder in [(first, project), (other, str(second))]:
        session.terminal.set_scrollback_lines.assert_called_once_with(10_000)
        session.terminal.spawn_async.assert_called_once()
        args = session.terminal.spawn_async.call_args.args
        assert args[1:3] == (folder, terminal.launch_args(folder))
        assert args[7] == 10_000


def test_exit_is_final_until_explicit_restart_and_late_callbacks_are_ignored(tmp_path, tabs):
    project = str(tmp_path)
    tabs.select(project)
    session = tabs.visible
    term = session.terminal
    spawned = term.spawn_async.call_args.args[-2]
    exited = next(c.args[1] for c in term.connect.call_args_list if c.args[0] == "child-exited")
    assert session.state == "starting"
    spawned(term, 23, None, None)
    assert session.state == "running"
    exited(term, 0)
    spawned(term, -1, "late error", None)
    exited(term, 1)
    session.panel.pack_end.assert_called_once()
    term.set_input_enabled.assert_called_once_with(False)
    assert session.state == "ended"
    restart = session.panel.pack_end.call_args.args[0]
    retry = restart.connect.call_args.args[1]
    tabs.select(None)
    retry(restart)
    assert tabs.visible is None
    tabs.select(project)
    assert tabs.visible is session
    retry(restart)
    replacement = tabs.visible
    assert replacement is not session
    assert replacement.terminal.spawn_async.call_args.args[2] == terminal.launch_args(project)
    retry(restart)
    exited(term, 0)
    assert tabs.visible is replacement and replacement.state == "starting"


def test_spawn_failure_rechecks_cli_on_restart(tmp_path, tabs, monkeypatch):
    tabs.select(str(tmp_path))
    first = tabs.visible
    spawned = first.terminal.spawn_async.call_args.args[-2]
    spawned(first.terminal, -1, "failed", None)
    assert first.state == "ended"
    assert tabs._confirm_close(None)
    restart = first.panel.pack_end.call_args.args[0]
    monkeypatch.setenv("PATH", str(tmp_path / "missing"))
    restart.connect.call_args.args[1](restart)
    assert tabs.visible.state == "ended"
    tabs.visible.terminal.spawn_async.assert_not_called()
    assert "Install Codex" in tabs.visible.panel.pack_end.call_args.args[0].label

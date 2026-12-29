"""Native interactive Codex sessions. No terminal data crosses the WebKit bridge."""

import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from .common import Problem, require

SCROLLBACK_LINES = 10_000
SPAWN_TIMEOUT_MS = 10_000


def launch_args(project):
    folder = Path(project)
    require(
        folder.is_dir() and folder.resolve() == folder,
        "Project unavailable. Check the folder in Settings.",
    )
    cli = shutil.which("codex")
    if cli is None:
        raise Problem("Install Codex CLI and make codex available on PATH.")
    return [
        os.path.abspath(cli),
        "--cd",
        project,
        "--sandbox",
        "workspace-write",
        "--ask-for-approval",
        "on-request",
        "-c",
        'approvals_reviewer="user"',
        "--no-daemon",
        "--no-alt-screen",
    ]


@dataclass
class Session:
    panel: Any
    terminal: Any
    state: Literal["starting", "running", "ended"] = "starting"


class CodexTabs:
    def __init__(self, window):
        from webview.platforms.gtk import BrowserView, gtk

        view = BrowserView.instances[window.uid]
        self.webview = view.webview
        self.overlay = gtk.Overlay()
        content = view.window.get_child()
        view.window.remove(content)
        self.overlay.add(content)
        view.window.add(self.overlay)
        self.sessions: dict[str, Session] = {}
        self.visible: Session | None = None
        window.events.closing += self._confirm_close

    def _confirm_close(self, window):
        from webview.platforms.gtk import gtk

        if all(session.state == "ended" for session in self.sessions.values()):
            return True
        dialog = gtk.MessageDialog(
            transient_for=window.native,
            modal=True,
            message_type=gtk.MessageType.QUESTION,
            text="Close Obo and end running Codex sessions?",
        )
        dialog.format_secondary_text(
            "This closes all Codex terminals opened inside Obo, including other projects."
        )
        dialog.add_button("Cancel", gtk.ResponseType.CANCEL)
        dialog.add_button("Close Obo", gtk.ResponseType.OK)
        dialog.set_default_response(gtk.ResponseType.CANCEL)
        response = dialog.run()
        dialog.destroy()
        return response == gtk.ResponseType.OK

    def select(self, project):
        from webview.platforms.gtk import glib

        if project is None:
            glib.idle_add(self._hide)
            return
        try:
            import gi

            gi.require_version("Vte", "2.91")
            from gi.repository import Vte  # ty: ignore[missing-module-member]
        except (ImportError, ValueError) as exc:
            raise Problem("Install gir1.2-vte-2.91 and restart Obo to use the Codex tab.") from exc
        glib.idle_add(self._show, project, Vte)

    def _hide(self):
        if self.visible:
            self.visible.panel.hide()
            self.visible = None
            self.webview.grab_focus()

    def _show(self, project, vte):
        from webview.platforms.gtk import Gdk, glib, gtk

        self._hide()
        if project in self.sessions:
            self.visible = self.sessions[project]
            self.visible.panel.show()
            self.visible.terminal.grab_focus()
            return

        panel = gtk.Box(orientation=gtk.Orientation.VERTICAL)
        # Leave the webview's navigation and single-line project bar accessible.
        panel.set_margin_top(62)
        panel.set_margin_bottom(36)
        terminal = vte.Terminal()
        style = gtk.CssProvider()
        style.load_from_data(b"* {padding: 10px 16px;}")
        terminal.get_style_context().add_provider(style, gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        terminal.set_scrollback_lines(SCROLLBACK_LINES)
        terminal.set_color_background(Gdk.RGBA(0.09, 0.13, 0.2, 1))
        terminal.set_color_foreground(Gdk.RGBA(0.91, 0.94, 0.99, 1))
        panel.pack_start(terminal, True, True, 0)
        self.overlay.add_overlay(panel)
        session = Session(panel, terminal)
        self.visible = self.sessions[project] = session
        panel.show_all()
        terminal.grab_focus()

        def exited(message):
            if session.state == "ended":
                return
            session.state = "ended"
            terminal.set_input_enabled(False)
            restart = gtk.Button(label=message + "  ·  Start Codex again")
            restart.connect("clicked", retry)
            panel.pack_end(restart, False, False, 0)
            restart.show()

        def retry(_button):
            if self.visible is not session or session.state != "ended":
                return
            del self.sessions[project]
            self.visible = None
            panel.destroy()
            self._show(project, vte)

        def spawned(_terminal, _pid, error, _data):
            if session.state != "starting":
                return
            if error or _pid <= 0:
                exited("Could not start Codex. Check the CLI and project folder.")
            else:
                session.state = "running"

        def keypress(_terminal, event):
            keys = Gdk.ModifierType
            if event.state & keys.CONTROL_MASK and event.state & keys.SHIFT_MASK:
                key = Gdk.keyval_to_lower(event.keyval)
                if key == Gdk.KEY_c:
                    terminal.copy_clipboard_format(vte.Format.TEXT)
                    return True
                if key == Gdk.KEY_v:
                    terminal.paste_clipboard()
                    return True
            return False

        terminal.connect("key-press-event", keypress)
        terminal.connect(
            "child-exited",
            lambda _, status: exited(
                "Codex exited with an error" if status else "Codex session ended"
            ),
        )
        try:
            args = launch_args(project)
        except Problem as exc:
            exited(str(exc))
            return
        terminal.spawn_async(
            vte.PtyFlags.DEFAULT,
            project,
            args,
            [f"PWD={project}", "TERM=xterm-256color"],
            glib.SpawnFlags.DEFAULT,
            None,
            None,  # child_setup_data
            SPAWN_TIMEOUT_MS,
            None,
            spawned,
            None,
        )

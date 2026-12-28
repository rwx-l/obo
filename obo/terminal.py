"""Native interactive Codex sessions. No terminal data crosses the WebKit bridge."""

import os
import shutil
from pathlib import Path

from .common import Problem, require
from .guidance import TERMINAL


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
        self.sessions = {}
        self.visible = None
        self.running = set()
        window.events.closing += self._confirm_close

    def _confirm_close(self, window):
        from webview.platforms.gtk import gtk

        if not self.running:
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

        if not project:
            glib.idle_add(self._hide)
            return
        try:
            import gi

            gi.require_version("Vte", "2.91")
            from gi.repository import Vte  # ty: ignore[missing-module-member]
        except (ImportError, ValueError) as exc:
            raise Problem("Install gir1.2-vte-2.91 and restart Obo to use the Codex tab.") from exc
        require(Path(project).is_dir(), "Project unavailable. Check the folder in Settings.")
        cli = shutil.which("codex")
        if cli is None:
            raise Problem("Install Codex CLI and make codex available on PATH.")
        glib.idle_add(self._show, project, os.path.abspath(cli), Vte)

    def _hide(self):
        if self.visible:
            self.visible.hide()
            self.visible = None
            self.webview.grab_focus()

    def _show(self, project, cli, vte):
        from webview.platforms.gtk import Gdk, glib, gtk

        self._hide()
        if project in self.sessions:
            panel, terminal = self.sessions[project]
            self.visible = panel
            panel.show()
            terminal.grab_focus()
            return

        panel = gtk.Box(orientation=gtk.Orientation.VERTICAL)
        # Leave the webview's navigation and single-line project bar accessible.
        panel.set_margin_top(62)
        panel.set_margin_bottom(36)
        terminal = vte.Terminal()
        style = gtk.CssProvider()
        style.load_from_data(b"* {padding: 10px 16px;}")
        terminal.get_style_context().add_provider(style, gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        terminal.set_scrollback_lines(TERMINAL["scrollback_lines"])
        terminal.set_color_background(Gdk.RGBA(0.09, 0.13, 0.2, 1))
        terminal.set_color_foreground(Gdk.RGBA(0.91, 0.94, 0.99, 1))
        panel.pack_start(terminal, True, True, 0)
        self.overlay.add_overlay(panel)
        self.visible = panel
        self.sessions[project] = (panel, terminal)
        self.running.add(project)
        panel.show_all()
        terminal.grab_focus()

        def exited(message):
            self.running.discard(project)
            terminal.set_input_enabled(False)
            restart = gtk.Button(label=message + "  ·  Start Codex again")
            restart.connect("clicked", retry)
            panel.pack_end(restart, False, False, 0)
            restart.show()

        def retry(_button):
            del self.sessions[project]
            self.visible = None
            panel.destroy()
            self._show(project, cli, vte)

        def spawned(_terminal, _pid, error, _data):
            if error and _terminal:
                exited("Could not start Codex. Check the CLI and project folder.")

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
        terminal.spawn_async(
            vte.PtyFlags.DEFAULT,
            project,
            [cli],
            [f"PWD={project}", "TERM=xterm-256color"],
            glib.SpawnFlags.DEFAULT,
            None,
            None,  # child_setup_data
            TERMINAL["spawn_timeout_ms"],
            None,
            spawned,
            None,
        )

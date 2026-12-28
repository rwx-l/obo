"""Packaged, offline GTK WebView. Folder paths come from native picks or local discovery."""

import os
import secrets
import sqlite3
import subprocess
import threading
from pathlib import Path

import webview

from . import composition, discovery, drafts, subscription, verification
from .app import App
from .common import Problem, require
from .terminal import CodexTabs

ACTIONS = frozenset(
    [
        "info",
        "settings",
        "codex_status",
        "set_codex_reserve",
        "configure",
        "switch",
        "refresh",
        "metrics",
        "selection_experiment",
        "preview_benchmark",
        "run_benchmark",
        "discoveries",
        "scan_batch",
        "preview_scan",
        "analyse_scan",
        "discovery",
        "discovery_citation",
        "preview_skill_draft",
        "generate_skill_draft",
        "preview_skill_install",
        "install_skill_draft",
        "git_workspace",
        "preview_git_change",
        "preview_skill_commit",
        "revise_skill_merge",
        "commit_skill_draft",
        "dismiss_discovery",
        "detach_file",
        "agent_configuration",
        "configuration_detail",
        "preview_configuration",
        "preview_workflow",
        "analyse_workflow",
        "save_configuration",
        "attach_configuration",
        "harness_library",
        "harness_text",
        "attach_harness",
        "save_harness",
        "unregister_harness",
        "confirm_discovery",
        "resolve_discovery",
        "verification_queue",
        "verify_discovery_fix",
        "preview_discovery",
        "analyse_discovery",
        "discussion",
        "preview_discussion",
        "send_discussion",
        "clear_discussion",
        "search",
        "context",
        "evidence",
        "catalog",
        "deployments",
        "library_sources",
        "apply_clone",
        "cancel_clone",
        "unregister_library",
        "library_text",
        "check_update",
        "cancel_update",
        "apply_update",
        "preview_link",
        "apply_link",
        "cancel_link",
        "restore_folder",
        "read_source",
        "assess",
        "skill",
        "preview",
        "discard",
        "analyse",
        "reviews",
        "inspect",
        "decide",
        "change",
        "follow",
        "delete",
    ]
)


def copy_draft(text):
    """WebKit's inline document may have no browser clipboard API."""
    from webview.platforms.gtk import Gdk, glib, gtk

    copied = threading.Event()

    def write():
        clipboard = gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text(text, -1)
        clipboard.store()
        copied.set()

    glib.idle_add(write)
    require(copied.wait(3), "Clipboard unavailable. Copy the selected text manually.")


def open_uri(uri):
    from webview.platforms.gtk import Gio, glib

    try:
        Gio.AppInfo.launch_default_for_uri(uri, None)
    except glib.Error as exc:
        raise Problem("Could not open the location with the desktop default app.") from exc


class Bridge:
    def __init__(self, app, pick):
        self._lock = threading.Condition()
        self._closing = False
        self._app = app
        self._pick = pick
        self.terminal: CodexTabs | None = None

    def _send_automatic(self, connection, data):
        # The provider may take minutes. Keep browsing available while it works.
        self._lock.release()
        try:
            return self._app.sender(connection, data)
        finally:
            self._lock.acquire()
            self._lock.notify_all()

    def close(self):
        with self._lock:
            self._closing = True
            self._app.stop_scan.set()
            self._lock.wait_for(lambda: not self._app.automatic_total)
            self._app.close()

    def invoke(self, action, args):
        # pywebview runs JS API calls in worker threads. Serialize DB/checkout operations
        # while keeping cancellation and progress independent of a slow search.
        try:
            if action in ("scan_progress", "stop_scan"):
                scan = self._app.active_scan
                if not scan or args != [scan[0]]:
                    return {"value": None}
                if action == "stop_scan":
                    self._app.stop_scan.set()
                progress = {"phase": scan[1], "completed": scan[2]}
                if scan[0] == "automatic":
                    progress["total"] = self._app.automatic_total
                return {"value": progress}
            if action == "progress":
                return {"value": self._app.progress.copy()}
            if action == "cancel":
                self._app.cancel.set()
                return {"value": None}
            if action == "codex_usage":
                with self._lock:
                    project = self._app.config.get("project")
                    require(
                        not self._closing and project and args == [project],
                        "Choose the active project.",
                    )
                    local = subscription.project_usage(self._app.db, project)
                    reserve = self._app.codex_reserve()
                # CLI startup and the two read-only network calls must not block navigation.
                try:
                    account = subscription.read()
                except Problem:
                    account = None
                return {"value": {"account": account, "project": local, "reserve": reserve}}
            with self._lock:
                require(not self._closing, "Obo is closing.")
                require(isinstance(args, list), "Invalid arguments.")
                if self._app.automatic_total and action in (
                    "configure",
                    "set_codex_reserve",
                    "switch",
                    "delete",
                    "preview_scan",
                    "preview_benchmark",
                    "run_benchmark",
                    "analyse_scan",
                    "analyse_discovery",
                    "generate_skill_draft",
                    "send_discussion",
                    "analyse",
                    "check_discovery",
                    "resume_discovery",
                ):
                    raise Problem(
                        "Wait for automatic discovery to finish or stop it after this request."
                    )
                if action in ("check_discovery", "resume_discovery"):
                    require(len(args) == 1, "Choose the active discovery schedule.")
                    return {
                        "value": self._app.check_discovery(
                            args[0], self._send_automatic, resume=action == "resume_discovery"
                        )
                    }
                if action == "codex_tab":
                    if self.terminal is None:
                        raise Problem("Open the desktop app to use the Codex terminal.")
                    project = self._app.config.get("project")
                    require(
                        args == [None] or (project and args == [project]),
                        "Choose the active project.",
                    )
                    result = self.terminal.select(args[0])
                elif action == "copy_skill_draft":
                    require(len(args) == 2 and self.terminal is not None, "Clipboard unavailable.")
                    report = discovery.assessment(self._app.db, self._app.config, args[0])
                    draft = drafts.saved(self._app.db, self._app.config, args[0], report)
                    require(
                        draft and draft["skill_draft"] == args[1],
                        "Draft changed. Refresh Discoveries.",
                    )
                    result = copy_draft(draft["skill_draft"])
                elif action == "register_harness":
                    require(not args, "Choose a harness with the native file picker.")
                    path = self._pick(file=True)
                    result = self._app.register_harness(Path(path)) if path else None
                elif action == "attach_file":
                    require(len(args) == 2, "Choose a discovery and a local file.")
                    path = self._pick(file=True)
                    result = self._app.attach_file(*args, Path(path)) if path else None
                elif action in ("preview_clone", "preview_clone_at"):
                    require(len(args) == 1, "Enter a repository URL.")
                    pick = self._pick if action == "preview_clone_at" else None
                    result = self._app.preview_clone(args[0], pick)
                elif action == "open_fix_commit":
                    require(len(args) == 2, "Choose a published commit.")
                    result = open_uri(verification.commit_uri(self._app, *args))
                elif action == "open_library":
                    require(len(args) == 2, "Choose a registered source.")
                    result = open_uri(self._app.library_uri(*args))
                elif action == "register_observed":
                    require(len(args) == 3, "Choose a skill and its source folder.")
                    result = self._app.register_observed(*args, pick=self._pick)
                elif action == "register_directories":
                    require(not args, "Choose folders using the native dialog.")
                    paths = self._pick(multiple=True)
                    result = (
                        self._app.register_directories(list(map(Path, paths))) if paths else None
                    )
                elif action == "register_library":
                    require(not args, "Choose a checkout using the native dialog.")
                    folder = self._pick()
                    result = self._app.register_library(Path(folder)) if folder else None
                elif action == "choose":
                    require(len(args) == 1, "Choose a folder using the native dialog.")
                    folder = self._pick()
                    result = self._app.choose(args[0], Path(folder)) if folder else None
                else:
                    require(action in ACTIONS, "Unknown action.")
                    result = getattr(self._app, action)(*args)
                if action.startswith("preview") and isinstance(result, dict):
                    data = result.get("data")
                    if isinstance(data, dict) and data.get("messages"):
                        prompt = data["messages"][0]["content"]
                        result = {**result, "composition": composition.preview(prompt)}
                return {"value": result}
        except Problem as exc:
            return {"error": str(exc)}
        except (OSError, UnicodeError, subprocess.SubprocessError):
            return {"error": "File or Git operation failed. Check paths, encoding and permissions."}
        except (KeyError, TypeError, ValueError, AttributeError, sqlite3.Error, RecursionError):
            return {
                "error": "Could not complete this action. Refresh and check the selected inputs."
            }


def document(assets=None):
    if assets is None:
        assets = Path(__file__).parent / "assets"
    require(
        all((assets / name).is_file() for name in ("app.js", "style.css")),
        "Missing Obo interface. Run npm ci, npm run build, then reinstall the Python package.",
    )
    js = (assets / "app.js").read_text().replace("</script", "<\\/script")
    css = (assets / "style.css").read_text()
    nonce = secrets.token_hex(16)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none';
    script-src 'nonce-{nonce}' 'unsafe-eval'; style-src 'nonce-{nonce}'; base-uri 'none';
    form-action 'none'; frame-src 'none'; connect-src 'none'">
    <style nonce="{nonce}">{css}</style></head>
    <body><div id="root"></div><script nonce="{nonce}">{js}</script></body></html>"""


def guard_navigation(window, html):
    # Pinned GTK backend. Install before loading the inline document. No browser fallback.
    from webview.platforms.gtk import BrowserView, webkit

    view = BrowserView.instances[window.uid]

    def policy(_view, decision, kind):
        if kind == webkit.PolicyDecisionType.NEW_WINDOW_ACTION:
            decision.ignore()
            return True
        if kind == webkit.PolicyDecisionType.NAVIGATION_ACTION:
            uri = decision.get_navigation_action().get_request().get_uri()
            if uri not in ("about:blank", "", None):
                decision.ignore()
                return True
        return False

    view.webview.disconnect_by_func(view.on_navigation)
    view.webview.connect("decide-policy", policy)
    view.webview.connect("create", lambda *_: None)
    window.html = html


def launch(app, on_ready=None, *, development=None):
    def select(*, multiple=False, file=False):
        if window is None:
            raise Problem("Window unavailable.")
        kind = webview.FileDialog.OPEN if file else webview.FileDialog.FOLDER
        paths = window.create_file_dialog(kind, allow_multiple=multiple)
        if multiple:
            return paths
        return paths[0] if paths is not None and len(paths) else None

    window = webview.create_window(
        "Obo",
        html="<p>Loading Obo…</p>",
        width=1280,
        height=840,
        min_size=(940, 660),
        text_select=True,
    )
    if window is None:
        raise Problem("Unable to open the desktop window.")

    bridge = Bridge(app, select)
    if development:
        runtime = development(window, bridge)
        html = runtime.document()
    else:
        runtime = bridge
        html = document()

    # Expose just a function. The Python object graph never becomes the JS API.
    def invoke(action, args):
        return runtime.invoke(action, args)

    window.expose(invoke)

    def prepare(window):
        guard_navigation(window, html)
        bridge.terminal = CodexTabs(window)

    window.events.before_show += prepare
    webview.start(on_ready, args=(window,), gui="gtk", private_mode=True, debug=False)
    runtime.close()


def run(start):
    os.umask(0o077)
    root = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state"))
    try:
        start(App(root / "obo"))
    except Problem as exc:
        raise SystemExit(str(exc)) from exc


def main():
    run(launch)

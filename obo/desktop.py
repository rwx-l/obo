"""Packaged, offline GTK WebView. Folder paths come from native picks or local discovery."""

import os
import secrets
import sqlite3
import subprocess
import threading
from pathlib import Path

import webview

from .app import App
from .common import Problem, require

ACTIONS = frozenset(
    [
        "info",
        "settings",
        "codex_status",
        "configure",
        "switch",
        "refresh",
        "discoveries",
        "scan_batch",
        "preview_scan",
        "analyse_scan",
        "discovery",
        "discovery_citation",
        "dismiss_discovery",
        "resolve_discovery",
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


def open_uri(uri):
    from webview.platforms.gtk import Gio, glib

    try:
        Gio.AppInfo.launch_default_for_uri(uri, None)
    except glib.Error as exc:
        raise Problem("Could not open the location with the desktop default app.") from exc


class Bridge:
    def __init__(self, app, pick):
        self._lock = threading.Lock()
        self._app = app
        self._pick = pick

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
                return {"value": {"phase": scan[1], "completed": scan[2]}}
            if action == "progress":
                return {"value": self._app.progress.copy()}
            if action == "cancel":
                self._app.cancel.set()
                return {"value": None}
            with self._lock:
                require(isinstance(args, list), "Invalid arguments.")
                if action in ("preview_clone", "preview_clone_at"):
                    require(len(args) == 1, "Enter a repository URL.")
                    pick = self._pick if action == "preview_clone_at" else None
                    result = self._app.preview_clone(args[0], pick)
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
                return {"value": result}
        except Problem as exc:
            return {"error": str(exc)}
        except (OSError, UnicodeError, subprocess.SubprocessError):
            return {"error": "File or Git operation failed. Check paths, encoding and permissions."}
        except (KeyError, TypeError, ValueError, AttributeError, sqlite3.Error, RecursionError):
            return {
                "error": "Could not complete this action. Refresh and check the selected inputs."
            }


def document():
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


def launch(app, on_ready=None):
    def select(*, multiple=False):
        if window is None:
            raise Problem("Window unavailable.")
        paths = window.create_file_dialog(webview.FileDialog.FOLDER, allow_multiple=multiple)
        if multiple:
            return paths
        return paths[0] if paths is not None and len(paths) else None

    bridge = Bridge(app, select)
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

    # Expose just a function. The Python object graph never becomes the JS API.
    def invoke(action, args):
        return bridge.invoke(action, args)

    window.expose(invoke)
    html = document()

    def prepare(window):
        guard_navigation(window, html)

    window.events.before_show += prepare
    webview.start(on_ready, args=(window,), gui="gtk", private_mode=True, debug=False)
    with bridge._lock:
        app.close()


def main():
    os.umask(0o077)
    root = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state"))
    try:
        launch(App(root / "obo"))
    except Problem as exc:
        raise SystemExit(str(exc)) from exc

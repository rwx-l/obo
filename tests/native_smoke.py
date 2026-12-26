"""Test the native first launch on a dedicated GTK display with synthetic data."""

import time
from pathlib import Path
from tempfile import TemporaryDirectory

from obo.desktop import launch

from .support import Fixture


def wait_for(window, expression, expected, description):
    for _ in range(100):
        if window.evaluate_js(expression) == expected:
            return
        time.sleep(0.1)
    raise RuntimeError(f"Timed out waiting for {description}.")


def choose(window, index, folder):
    # Drive the actual folder chooser on GTK's main thread.
    from webview.platforms.gtk import glib, gtk

    selected = False
    deadline = time.monotonic() + 8

    def select():
        nonlocal selected
        for dialog in gtk.Window.list_toplevels():
            if not isinstance(dialog, gtk.FileChooserDialog) or not dialog.get_visible():
                continue
            if time.monotonic() > deadline:
                dialog.response(gtk.ResponseType.CANCEL)
                return False
            if not selected:
                dialog.set_filename(str(folder))
                selected = True
            elif dialog.get_filename() == str(folder):
                dialog.response(gtk.ResponseType.OK)
                return False
        return time.monotonic() < deadline

    glib.timeout_add(100, select)
    window.run_js(f'document.querySelectorAll(".path [data-picker]")[{index}].click()')
    wait_for(
        window,
        f'document.querySelectorAll(".path code")[{index}].textContent',
        str(folder),
        f"folder selection {index + 1}",
    )


def main():
    failures = []
    finished = []

    def verify(window):
        try:
            if not window.events.shown.wait(40) or not window.events.loaded.wait(25):
                raise RuntimeError("GTK or WebKit failed to start.")
            wait_for(
                window,
                'document.querySelector(".dialog h2")?.textContent',
                "Set up Obo",
                "first launch",
            )
            for index, folder in enumerate((fixture.project, fixture.source)):
                choose(window, index, folder)
            wait_for(
                window,
                'document.querySelector(".dialog footer button").disabled',
                False,
                "valid project settings",
            )
            window.run_js('document.querySelector(".dialog footer button").click()')
            wait_for(window, 'document.querySelector(".dialog") === null', True, "indexed project")
            window.run_js('document.querySelector("nav [aria-expanded]").click()')
            wait_for(
                window,
                'document.querySelector("nav [aria-expanded]").getAttribute("aria-expanded")',
                "true",
                "more menu",
            )
            window.run_js("""Array.from(document.querySelectorAll("nav button")).find(
                b => b.textContent === "Conversations").click()""")
            count = 'document.querySelectorAll(".turn").length'
            wait_for(window, count, 3, "fixture transcript")
            window.run_js("window.location.href='data:text/html,untrusted'")
            time.sleep(0.5)
            if window.evaluate_js(count) != 3:
                raise RuntimeError("Navigation escaped the local document.")
            finished.append(True)
        except RuntimeError as exc:
            failures.append(exc)
        finally:
            window.destroy()

    with TemporaryDirectory() as root:
        fixture = Fixture(Path(root))
        launch(fixture.app, verify)
    if failures:
        raise failures[0]
    if not finished or fixture.calls:
        raise SystemExit("The offline desktop check did not finish cleanly.")


if __name__ == "__main__":
    main()

"""Test the native first launch on a dedicated GTK display with synthetic data."""

import os
import threading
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


def check_prompt_labels(window):
    window.run_js('document.querySelector("nav [aria-label=Settings]").click()')
    wait_for(window, "!!document.querySelector('.dialog')", True, "settings")
    window.run_js("""Array.from(document.querySelectorAll(".dialog button")).find(
        b => b.textContent.includes("Start tutorial")).click()""")
    visible = """Array.from(document.querySelectorAll('[role="dialog"]'))
        .filter(d => d.getClientRects().length && getComputedStyle(d).visibility === "visible")
        .map(d => d.getAttribute("aria-label"))"""
    wait_for(window, visible, ["Using Obo"], "tutorial without stacked settings")
    window.run_js('document.querySelector("dialog.tutorial header .link").click()')
    wait_for(window, visible, ["User manual"], "manual without stacked tutorial")
    wait_for(
        window,
        'document.querySelector(".manualText h3")?.textContent',
        "Weekly briefing",
        "manual topic",
    )
    window.run_js('document.querySelector("dialog.tutorial header .icon").click()')
    wait_for(window, visible, ["Project settings"], "restored settings")
    window.run_js("""Array.from(document.querySelectorAll(".dialog button")).find(
        b => b.textContent === "Agent files").click()""")
    wait_for(window, "!!document.querySelector('.configuration .result')", True, "prompt list")
    window.run_js("""Array.from(document.querySelectorAll(".configuration .result")).find(
        b => b.textContent.includes("Discovery assessment")).click()""")
    # Native WebKit can force horizontal writing on buttons even when Chromium does not.
    wait_for(
        window,
        """(() => {
            const label = document.querySelector('.promptSection [data-name="Discovery assessment"]')
            if (!label) return false
            const text = getComputedStyle(label, '::after')
            return text.writingMode === 'vertical-rl' && text.display !== 'none'
        })()""",
        True,
        "vertical prompt label",
    )


def check_terminal(window, project):
    from webview.platforms.gtk import glib, gtk

    sent = threading.Event()
    deadline = time.monotonic() + 6

    def send_line():
        terminal = window.native.get_focus()
        if (
            getattr(terminal, "feed_child", None)
            and terminal.get_mapped()
            # The window allocation can include GTK decorations outside the overlay.
            and terminal.get_allocated_width() == window.native.get_child().get_allocated_width()
        ):
            terminal.feed_child(b"resume\n")
            sent.set()
            return False
        return time.monotonic() < deadline

    glib.timeout_add(100, send_line)
    if not sent.wait(7):
        raise RuntimeError("Codex did not regain focus at full width.")
    answer = project / "reply"
    for _ in range(60):
        if answer.exists() and answer.read_text().strip() == "resume":
            break
        time.sleep(0.1)
    else:
        raise RuntimeError("Codex did not receive terminal input.")
    if len((project / "started").read_text().splitlines()) != 1:
        raise RuntimeError("Changing tabs started a second Codex session.")

    def restart():
        for panel in window.native.get_child().get_children():
            for widget in panel.get_children():
                if isinstance(widget, gtk.Button) and "Start Codex again" in widget.get_label():
                    widget.clicked()
                    return False
        return time.monotonic() < deadline

    deadline = time.monotonic() + 6
    glib.timeout_add(100, restart)
    while time.monotonic() < deadline:
        if len((project / "started").read_text().splitlines()) == 2:
            return
        time.sleep(0.1)
    raise RuntimeError("Could not restart the exited session.")


def main():
    failures = []
    finished = []
    confirmed = []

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
            codex = 'document.querySelector("nav button[aria-label=Codex]")'
            wait_for(window, "!!document.querySelector('.evBrief')", True, "Evolution on startup")
            assert not (fixture.project / "started").exists()
            window.run_js(f"{codex}.click()")
            for _ in range(60):
                if (fixture.project / "started").exists():
                    break
                time.sleep(0.1)
            if not (fixture.project / "started").exists():
                raise RuntimeError("Codex did not get an interactive terminal in the project.")
            window.run_js('document.querySelector("nav [aria-label=Evolution]").click()')
            wait_for(window, "!!document.querySelector('.evHeading .link')", True, "evidence")
            window.run_js("""Array.from(document.querySelectorAll(".evHeading button")).find(
                b => b.textContent.includes("Find evidence")).click()""")
            count = 'document.querySelectorAll(".turn").length'
            wait_for(window, count, 3, "fixture transcript")
            window.run_js("window.location.href='data:text/html,untrusted'")
            time.sleep(0.5)
            if window.evaluate_js(count) != 3:
                raise RuntimeError("Navigation escaped the local document.")
            window.resize(940, 660)
            check_prompt_labels(window)
            window.run_js(f"{codex}.click()")
            wait_for(window, "!!document.querySelector('.codexBar')", True, "terminal status")
            assert not window.evaluate_js("!!document.querySelector('.codexBar select')")
            window.run_js('document.querySelector("nav [aria-label=Docs]").click()')
            tour = 'document.querySelector("dialog.tutorial[open]")'
            wait_for(
                window, f"{tour}?.getAttribute('aria-label')", "User manual", "docs over Codex"
            )
            window.run_js(f"{tour}.querySelector('header .link').click()")
            wait_for(window, f"{tour}?.getAttribute('aria-label')", "Using Obo", "tutorial")
            window.run_js(f"{tour}.querySelector('header .icon').click()")
            wait_for(window, f"!!{tour}", False, "return to Codex")
            check_terminal(window, fixture.project)
            finished.append(True)
        except RuntimeError as exc:
            failures.append(exc)
        finally:
            from webview.platforms.gtk import glib, gtk

            def confirm():
                for dialog in gtk.Window.list_toplevels():
                    if isinstance(dialog, gtk.MessageDialog) and dialog.get_visible():
                        confirmed.append(True)
                        dialog.response(gtk.ResponseType.OK)
                        return False
                return True

            glib.timeout_add(100, confirm)
            window.destroy()

    with TemporaryDirectory() as root:
        fixture = Fixture(Path(root))
        cli = Path(root) / "codex"
        cli.write_text("""#!/bin/sh
set -e
test -t 0 && test -t 1 || exit 1
test "$#" = 10
test "$1" = --cd
test "$2" = "$(pwd)"
test "$3" = --sandbox
test "$5 $6" = "--ask-for-approval on-request"
test "$7 $8" = '-c approvals_reviewer="user"'
test "$9 ${10}" = "--no-daemon --no-alt-screen"
test "$4" = workspace-write
echo 'Interactive Codex'
echo $$ >> started
read -r message && echo "$message" > reply
""")
        cli.chmod(0o700)
        os.environ["PATH"] = root + os.pathsep + os.environ["PATH"]
        launch(fixture.app, verify)
    if failures:
        raise failures[0]
    if not finished or not confirmed or fixture.calls:
        raise SystemExit("The offline desktop check did not finish cleanly.")


if __name__ == "__main__":
    main()

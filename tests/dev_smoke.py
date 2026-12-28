"""Exercise live edits in a disposable checkout on a dedicated GTK display."""

import os
import shutil
import time
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from dev import ROOT, TITLE, Development
from obo.desktop import launch

from .native_smoke import check_terminal, wait_for
from .support import Fixture


def checkout(root):
    for name in ("ui", "obo"):
        shutil.copytree(ROOT / name, root / name)
    for name in ("package.json", "tsconfig.json", "vite.config.ts"):
        shutil.copyfile(ROOT / name, root / name)
    (root / "node_modules").symlink_to(ROOT / "node_modules")


def main():
    finished = []

    def verify(window):
        from webview.platforms.gtk import glib, gtk

        def changed(path, change):
            source = root / path
            source.write_text(change(source.read_text()))
            for _ in range(200):
                if window.title != TITLE:
                    break
                time.sleep(0.05)
            else:
                raise RuntimeError(f"No reload for {path}")
            for _ in range(600):
                if window.title == TITLE:
                    return
                if "failed" in window.title:
                    break
                time.sleep(0.05)
            raise RuntimeError(window.title)

        def confirm():
            for dialog in gtk.Window.list_toplevels():
                if isinstance(dialog, gtk.MessageDialog) and dialog.get_visible():
                    dialog.response(gtk.ResponseType.OK)
                    return False
            return True

        try:
            assert window.events.loaded.wait(30)
            wait_for(
                window,
                "!!document.querySelector('nav [aria-label=Codex]:enabled')",
                True,
                "project",
            )
            window.run_js('document.querySelector("nav [aria-expanded]").click()')
            wait_for(window, "!!document.querySelector('.tools')", True, "More menu")
            assert "Edit Obo" not in window.evaluate_js(
                "document.querySelector('.tools').textContent"
            )
            window.run_js('document.querySelector("nav [aria-expanded]").click()')
            window.run_js('document.querySelector("nav [aria-label=Codex]").click()')
            switch = 'document.querySelector(".codexBar button")'
            wait_for(window, f"{switch}?.textContent", "Edit Obo", "checkout switch")
            window.run_js(f"{switch}.click()")
            wait_for(window, f"{switch}?.textContent", "Project Codex", "checkout session")
            window.run_js(f"{switch}.click()")
            wait_for(window, f"{switch}?.textContent", "Edit Obo", "checkout switch")
            window.run_js(f"{switch}.click()")
            wait_for(window, f"{switch}?.textContent", "Project Codex", "checkout session")
            window.run_js("window.marker = true")
            changed("ui/style.css", lambda css: css + "\n:root { --probe: live; }")
            assert window.evaluate_js("window.marker")
            assert (
                window.evaluate_js(
                    "getComputedStyle(document.body).getPropertyValue('--probe').trim()"
                )
                == "live"
            )
            changed("ui/main.tsx", lambda ts: ts.replace("Project Codex", "Return to project"))
            wait_for(window, f"{switch}?.textContent", "Return to project", "rebuilt tab")
            changed(
                "obo/app.py",
                lambda py: py.replace('"profiles": list', '"probe": 42, "profiles": list'),
            )
            wait_for(window, f"{switch}?.textContent", "Return to project", "Python reload")
            window.run_js(
                "void pywebview.api.invoke('info', []).then(r => window.probe = r.value.probe)"
            )
            wait_for(window, "window.probe", 42, "new Python action")
            check_terminal(window, root)
            assert len((fixture.project / "started").read_text().splitlines()) == 1
            finished.append(True)
        finally:
            glib.timeout_add(100, confirm)
            window.destroy()

    with TemporaryDirectory() as temp:
        root = Path(temp)
        checkout(root)
        fixture = Fixture(root)
        fixture.setup()
        cli = root / "codex"
        cli.write_text('#!/bin/sh\necho $$ >> started\nread -r line && echo "$line" > reply\n')
        cli.chmod(0o700)
        os.environ["PATH"] = temp + os.pathsep + os.environ["PATH"]
        launch(fixture.app, verify, development=partial(Development, root=root))
        assert finished and not fixture.calls


if __name__ == "__main__":
    main()

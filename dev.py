"""Run the trusted checkout in the desktop shell. Never shipped in the wheel."""

import html
import importlib
import importlib.util
import json
import shutil
import subprocess
import sys
import threading
import traceback
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from obo import desktop

ROOT = Path(__file__).resolve().parent
TITLE = "Obo · Development"
# Leave forms, drafts and native pickers alone. The next safe tab restores itself.
READY = """(() => {
  if (document.querySelector('[role="dialog"], textarea, input:focus, nav [aria-expanded="true"]'))
    return null;
  return document.querySelector('.app')?.dataset.resume || document.body.dataset.resume || 'Evolution';
})()"""


def sources(root):
    paths = [
        *root.joinpath("ui").rglob("*"),
        root / "docs/user-manual.md",
        *root.joinpath("obo/agent").rglob("*.md"),
        root / "obo/agent/model-requests.toml",
        *root.joinpath("obo/evaluation").glob("*.json"),
        *(path for path in root.joinpath("obo").glob("*.py") if path.name != "terminal.py"),
        root / "vite.config.ts",
        root / "tsconfig.json",
    ]
    result = {}
    for path in paths:
        try:
            if path.is_file():
                result[path.relative_to(root)] = path.stat().st_mtime_ns
        except FileNotFoundError:
            pass  # An editor replaced a file during this pass.
    return result


@contextmanager
def backend(root):
    # Import as a distinct package so even "from .x import y" sees fresh code.
    # A private copy avoids stale bytecode and leaves the working version intact.
    with TemporaryDirectory(prefix="obo_") as temp:
        package = Path(temp)
        name = package.name
        for path in (root / "obo").glob("*.py"):
            shutil.copyfile(path, package / path.name)
        shutil.copytree(root / "obo/agent", package / "agent")
        shutil.copytree(root / "obo/evaluation", package / "evaluation")
        (package / "assets").mkdir()
        shutil.copyfile(root / "obo/assets/navigation.json", package / "assets/navigation.json")
        spec = importlib.util.spec_from_file_location(name, package / "__init__.py")
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        try:
            spec.loader.exec_module(module)
            yield importlib.import_module(f"{name}.desktop")
        finally:
            for key in list(sys.modules):
                if key == name or key.startswith(name + "."):
                    del sys.modules[key]


class Development:
    def __init__(self, window, bridge, root=ROOT):
        self.window = window
        self.bridge = bridge
        self.root = root
        self.code = ExitStack()
        self.lock = threading.Lock()
        self.active = 0
        self.closed = threading.Event()
        self.current = sources(root)
        threading.Thread(target=self.watch, daemon=True).start()

    def document(self, resume=""):
        attrs = f'data-checkout="{html.escape(str(self.root))}" data-resume="{html.escape(resume)}"'
        page = desktop.document(self.root / "obo/assets")
        return page.replace("<body>", f"<body {attrs}>", 1)

    def invoke(self, action, args):
        # Count calls even while the provider temporarily releases the DB lock.
        # Progress, cancellation and terminal input stay available during a scan.
        with self.lock:
            self.active += 1
            bridge = self.bridge
        try:
            if action == "codex_tab" and args == [str(self.root)]:
                return {"value": bridge.terminal.select(str(self.root))}
            return bridge.invoke(action, args)
        except desktop.Problem as exc:  # Native terminal belongs to the original shell.
            return {"error": str(exc)}
        finally:
            with self.lock:
                self.active -= 1

    def close(self):
        self.closed.set()
        with self.lock:
            self.bridge.close()
            self.code.close()

    def reload(self, changed, latest):
        if any(path.parts[0] != "obo" for path in changed):
            subprocess.run(["npm", "run", "build"], cwd=self.root, check=True)
        if self.closed.is_set() or latest != sources(self.root):
            return False
        if all(path.suffix == ".css" for path in changed):
            css = (self.root / "obo/assets/style.css").read_text()
            self.window.evaluate_js(
                f"document.querySelector('style').textContent = {json.dumps(css)}; true"
            )
            return True

        with ExitStack() as stack:
            fresh = None
            if any(
                path.suffix in (".py", ".md", ".toml", ".json")
                or path.name in ("navigation.ts", "vite.config.ts")
                for path in changed
            ):
                fresh = stack.enter_context(backend(self.root))
            while not self.closed.wait(0.25):
                if latest != sources(self.root):
                    return False
                resume = self.window.evaluate_js(READY)
                with self.lock:
                    if self.closed.is_set():
                        return False
                    if self.active or not resume:
                        if not self.window.title.endswith("Reload pending"):
                            self.window.set_title(TITLE + " · Reload pending")
                        continue
                    page = self.document(resume)
                    if fresh:
                        old = self.bridge
                        app = fresh.App(old._app.home, guard=old._app.guard)
                        app.report = old._app.report
                        self.bridge = fresh.Bridge(app, old._pick)
                        self.bridge.terminal = old.terminal
                        old.close()
                        self.code.close()
                        self.code = stack.pop_all()
                    self.window.load_html(page, base_uri="")
                    return True
        return False

    def watch(self):
        if not self.window.events.loaded.wait(30):
            return
        self.window.set_title(TITLE)
        seen = self.current
        while not self.closed.wait(0.4):
            try:
                latest = sources(self.root)
                if latest == seen or self.closed.wait(0.3) or latest != sources(self.root):
                    continue
                seen = latest
                changed = {path for path, _ in self.current.items() ^ latest.items()}
                if changed:
                    self.window.set_title(TITLE + " · Reloading…")
                    if self.reload(changed, latest):
                        self.current = latest
                self.window.set_title(TITLE)
            except Exception:  # noqa: BLE001 - arbitrary checkout code may fail during import.
                traceback.print_exc()
                self.window.set_title(TITLE + " · Reload failed · See console")


if __name__ == "__main__":
    desktop.run(lambda app: desktop.launch(app, development=Development))

"""Local inventory of agent configuration in the active project and registered sources."""

import json
import os
import re
import secrets
from pathlib import Path

from . import (
    composition,
    discovery,
    folders,
    guidance,
    harness_detection,
    harnesses,
    inventory,
    libraries,
    links,
    prompts,
    review_files,
    routes,
    skills,
    workflow,
)
from .common import Problem, digest, directory, require

SPEC, INSTRUCTION, SKILL, HARNESS, PROMPT = discovery.CLASSES
PURPOSE = {
    SPEC: "Requirements, constraints or acceptance criteria for a task.",
    INSTRUCTION: "Standing instructions for agents working in this directory.",
    SKILL: "Reusable agent workflow.",
    HARNESS: "Selected manually. Obo found no recognized agent controls in this file.",
    PROMPT: "Instructions or templates supplied to a model.",
}
EXCLUDE = {
    "node_modules",
    "dist",
    "build",
    "vendor",
    "venv",
    "__pycache__",
    "target",
    "coverage",
    "out",
    "site-packages",
    "bower_components",
    "secrets",
    "credentials",
}
HIDDEN = {".agents", ".codex", ".claude", ".github", ".cursor", ".windsurf"}
CODE = {".py", ".js", ".ts", ".tsx", ".jsx", ".mjs", ".cjs"}
DOCS = {
    ".md",
    ".mdx",
    ".mdc",
    ".rst",
    ".txt",
    ".yaml",
    ".yml",
    ".json",
    ".toml",
    ".prompt",
    ".jinja",
    ".j2",
}
RUNNERS = CODE | {
    ".sh",
    ".bash",
    ".ps1",
    ".rb",
    ".go",
    ".rs",
    ".java",
    ".yaml",
    ".yml",
    ".json",
    ".toml",
    ".ini",
    ".jsonc",
    ".mts",
    ".cts",
}
LIMIT = 24_000_000
SCHEMA = """
CREATE TABLE IF NOT EXISTS configuration_versions(
 id INTEGER PRIMARY KEY, project TEXT, source TEXT, asset TEXT, observed TEXT,
 sha TEXT, version TEXT, workflows TEXT);
CREATE INDEX IF NOT EXISTS configuration_version_history
 ON configuration_versions(project,source,asset,id);

CREATE TABLE IF NOT EXISTS configuration_edits(
 project TEXT, source TEXT, path TEXT, sha TEXT, identity TEXT, mode INTEGER,
 asset TEXT, classification TEXT, original TEXT,
 PRIMARY KEY(project, source, path, sha));
"""


def replacement(item, before, draft):
    require(isinstance(draft, str) and "\0" not in draft, "Enter valid text.")
    draft = draft.replace("\r\n", "\n")
    plain = before.replace("\r\n", "")
    crlf = "\r\n" in before
    require(
        "\r" not in plain and "\r" not in draft and not (crlf and "\n" in plain),
        "Resolve mixed or unsupported line endings before editing this file.",
    )
    if crlf:
        draft = draft.replace("\n", "\r\n")
    if item["classification"] == SKILL:
        head = skills.split(before)[0]
        draft = head + draft
        require(skills.split(draft)[0] == head, "Preserve the skill frontmatter.")
    elif item["lines"]:
        start, end = item["lines"]
        lines = before.splitlines(keepends=True)
        # The editor shows the declaration without its final line separator.
        separator = ("\r\n" if crlf else "\n") if lines[end - 1].endswith("\n") else ""
        draft = "".join(lines[: start - 1]) + draft + separator + "".join(lines[end:])
    require(draft != before, "No changes to save.")
    require(len(draft.encode()) <= 2_000_000, "File exceeds 2 MB.")
    return draft


def classify(relative):
    path = Path(str(relative).lower())
    name, suffix, stem = path.name, path.suffix, path.stem
    parents = set(path.parts[:-1])
    if name == "skill.md":
        return SKILL
    if (
        name
        in {
            "agents.md",
            "agents.override.md",
            "claude.md",
            "gemini.md",
            ".cursorrules",
            "copilot-instructions.md",
            "instructions.md",
        }
        or name.endswith(".instructions.md")
        or (suffix in DOCS and parents & {"rules", "instructions"})
    ):
        return INSTRUCTION
    if suffix == ".md" and parents & {"harness", "harnesses"}:
        return HARNESS
    if suffix in DOCS:
        if (
            parents & {"spec", "specs", "specifications", "requirements"}
            or re.search(
                r"(^|[_.-])(spec|specification|requirements|acceptance[-_]criteria|prd)([_.-]|$)",
                stem,
            )
            and name != "requirements.txt"
        ):
            return SPEC
        if (
            parents & {"prompts", "system-prompts", "system_prompts"}
            or "prompt" in stem
            or suffix == ".prompt"
        ):
            return PROMPT
    return None


def walk(root, excluded, warnings):
    # Pin directories, skip links, and bound work even for a large monorepo.
    pending = [root]
    remaining = 20_000
    while pending:
        parent = pending.pop()
        if any(parent.is_relative_to(folder) for folder in excluded):
            continue
        try:
            with directory(parent) as fd, os.scandir(fd) as entries:
                for entry in entries:
                    remaining -= 1
                    if remaining < 0:
                        warnings.add("Reached the project scan limit of 20,000 entries per root.")
                        return
                    name = entry.name
                    if (
                        not name.isprintable()
                        or name.lower() in EXCLUDE
                        or (name.startswith(".") and name not in HIDDEN | {".cursorrules"})
                    ):
                        continue
                    path = parent / name
                    if entry.is_dir(follow_symlinks=False):
                        if len(path.relative_to(root).parts) <= 16:
                            pending.append(path)
                        else:
                            warnings.add("Skipped directories deeper than 16 levels.")
                    elif entry.is_file(follow_symlinks=False):
                        yield path
        except folders.UNAVAILABLE:
            warnings.add("Some project directories could not be read.")


def read(path, identity):
    with directory(path.parent) as fd:
        return skills.contents(fd, path.name, identity=identity)[0]


def description(kind, path, text):
    if kind == SKILL:
        try:
            meta = skills.split(text)[2]
            return meta["name"][:120], meta["description"][:600]
        except Problem:
            return path.parent.name, "Skill file with missing or invalid metadata."
    heading = re.search(r"^# +([^\n]{1,180})$", text[:1500], re.MULTILINE)
    return path.name, heading[1] if heading and (
        kind != HARNESS or path.suffix == ".md"
    ) else PURPOSE[kind]


def route_view(app, path, kind, bounds, draft=None):
    if kind not in (PROMPT, HARNESS) or workflow.document(app.config, path):
        return None
    roots = [Path(p) for p in (app.config["project"], *app.config["worktrees"])]
    root = max(
        (r for r in roots if path.is_relative_to(r)), key=lambda r: len(r.parts), default=None
    )
    if not root:
        return None
    # Rebuild from current, safely opened project files. This also detects new
    # callers between the diff preview, model request, approval and application.
    excluded = (
        app.home,
        Path(app.config["source"]),
        *(r for r in roots if r != root and r.is_relative_to(root)),
    )
    files, documents, warnings = {}, {}, set()
    budget = LIMIT
    for other in walk(root, excluded, warnings):
        code = other.suffix in CODE and not other.name.endswith((".min.js", "-lock.json"))
        if not code and classify(other.relative_to(root)) != PROMPT:
            continue
        if budget <= 0:
            warnings.add("Scan limit")
            break
        try:
            source = read(other, libraries.directory_identity(other.parent))
        except folders.UNAVAILABLE:
            warnings.add("Skipped source")
            continue
        budget -= len(source.encode())
        if len(source) > harness_detection.MAX_CHARS:
            warnings.add("Skipped large source")
            continue
        if code:
            files[other] = source
        else:
            documents[other] = source
    current = routes.discover(root, files, documents, path, bounds, kind == HARNESS, warnings)
    if kind != HARNESS or draft is None or path not in files:
        return current
    if len(draft) > harness_detection.MAX_CHARS:
        return routes.View(limited=True, changed=bool(current.ordering()))
    files[path] = draft
    proposed = routes.discover(root, files, documents, path, bounds, True, warnings)
    proposed.changed = proposed.ordering() != current.ordering()
    return proposed


def checked_edit(app, path, kind, before, after, bounds):
    return workflow.check(
        app, path, before, after, bounds, route_view(app, path, kind, bounds, after)
    )


class Configuration:
    def __init__(self, app):
        self.scope = dict(app.config)
        self.plan = None
        self.context = (app.config["project"], app.config["source"])
        self.edits = {
            (row["path"], row["sha"]): row
            for row in app.db.execute(
                """SELECT path, sha, identity, mode, asset, classification
                   FROM configuration_edits WHERE project=? AND source=?""",
                self.context,
            )
        }
        self.items = {}
        self.identities = {}
        self.parts = {}
        self.warnings = set()
        self.roots = [Path(p) for p in (app.config["project"], *app.config["worktrees"])]
        self.excluded = (app.home, Path(app.config["source"]))
        self.scan(app)
        self.track_versions(app.db)

    def track_versions(self, db):
        # Track identity and impact only. A shared rule can change even if the
        # parent template and its default (condition-off) rendering stay identical.
        contextual = {}
        for folder in self.bundles:
            registration = self.prompt_keys.get((folder / composition.REGISTRATION, ""))
            if registration:
                for job in self.items[registration]["workflows"]:
                    contextual[job] = registration
        with db:
            for key, item in self.items.items():
                if item["classification"] not in (INSTRUCTION, SPEC, PROMPT):
                    continue
                pending = item["includes"].copy()
                if key in contextual:
                    pending.append(contextual[key])
                dependencies = {}
                while pending:
                    child = pending.pop()
                    if child not in dependencies:
                        dependencies[child] = self.items[child]["sha256"]
                        pending.extend(self.items[child]["includes"])
                part = self.parts.get(key)
                version = digest([item["sha256"], part.text if part else None, dependencies])
                workflows = json.dumps(sorted(self.items[w]["name"] for w in item["workflows"]))
                args = (*self.context, key)
                last = db.execute(
                    """SELECT version,workflows FROM configuration_versions
                       WHERE project=? AND source=? AND asset=? ORDER BY id DESC LIMIT 1""",
                    args,
                ).fetchone()
                if last and tuple(last) == (version, workflows):
                    continue
                db.execute(
                    """INSERT INTO configuration_versions
                       (project,source,asset,observed,sha,version,workflows)
                       VALUES(?,?,?,strftime('%Y-%m-%dT%H:%M:%fZ','now'),?,?,?)""",
                    (*args, item["sha256"], version, workflows),
                )
                db.execute(
                    """DELETE FROM configuration_versions WHERE id IN (
                       SELECT id FROM configuration_versions WHERE project=? AND source=?
                       AND asset=? ORDER BY id DESC LIMIT -1 OFFSET 20)""",
                    args,
                )

    def versions(self, db, key):
        return [
            {
                "observed": stamp,
                "source": sha,
                "version": version,
                "workflows": json.loads(workflows),
            }
            for stamp, sha, version, workflows in db.execute(
                """SELECT observed,sha,version,workflows FROM configuration_versions
                   WHERE project=? AND source=? AND asset=? ORDER BY id DESC""",
                (*self.context, key),
            )
        ]

    def add(self, path, kind, text, identity, origin, symbol="", definition=None, **extra):
        key = digest([str(path), kind, symbol])
        name, purpose = (
            description(kind, path, text)
            if definition is None
            else (definition.name, definition.purpose)
        )
        if kind == HARNESS:
            findings = extra.pop("findings", None)
            if findings is None:
                findings = (
                    [] if path.suffix.lower() == ".md" else harness_detection.detect(path, text)
                )
            extra["controls"] = [vars(item) for item in findings]
            if findings:
                purpose = " · ".join(item.role for item in findings)
        if origin == "Obo built-in":
            document = path.relative_to(guidance.ROOT).as_posix()
        else:
            document = workflow.document(self.scope, path)
        if role := workflow.role(document):
            extra["role"] = role
        # Keep customized assessment formats visible as expanded project text.
        if (
            document == "specs/assessment.md"
            and definition
            and definition.text == guidance.text(document)
        ):
            extra["assessmentChoices"] = guidance.CHOICES
        self.identities[key] = identity
        self.items[key] = {
            "id": key,
            "absolute": str(path),
            "classification": kind,
            "name": name,
            "origin": origin,
            "purpose": purpose,
            "sha256": digest(text.encode()),
            "symbol": symbol,
            "lines": definition.lines if definition else None,
            "includes": [],
            "workflows": [],
            **extra,
        }
        return key

    def scan(self, app):
        files = {}
        identities = {}
        bundles = self.bundles = {}
        edited = []
        edited_paths = {path for path, _ in self.edits}
        budget = LIMIT
        for root in self.roots:
            for path in walk(root, self.excluded, self.warnings):
                kind = classify(path.relative_to(root))
                candidate = (
                    path.suffix.lower() in RUNNERS
                    or path.name.lower() in ("makefile", "justfile", "dockerfile")
                ) and not path.name.endswith((".min.js", "-lock.json", ".lock", "lock.yaml"))
                if not kind and not candidate:
                    continue
                if budget <= 0:
                    self.warnings.add("Reached the 24 MB project scan limit.")
                    break
                try:
                    identity = libraries.directory_identity(path.parent)
                    text = read(path, identity)
                    budget -= len(text.encode())
                except folders.UNAVAILABLE:
                    self.warnings.add("Skipped unreadable, unsafe or oversized project files.")
                    continue
                if kind:
                    folder = root / "obo/agent"
                    name = (
                        path.relative_to(folder).as_posix() if path.is_relative_to(folder) else ""
                    )
                    if name in guidance.FILES:
                        bundles.setdefault(folder, {})[name] = text
                        identities[path] = identity
                    if name not in guidance.LABELS:
                        self.add(path, kind, text, identity, "Project")
                if (
                    str(path) in edited_paths
                    and (edit := self.edits.get((str(path), digest(text.encode()))))
                    and edit["identity"] == identity
                ):
                    edited.append((path, identity, text, edit))
                if candidate and len(text) > harness_detection.MAX_CHARS:
                    self.warnings.add("Skipped harness detection in files over 512,000 characters.")
                if candidate and not kind:
                    findings = harness_detection.detect(path, text)
                    if findings:
                        self.add(path, HARNESS, text, identity, "Project", findings=findings)
                if path.suffix in CODE and re.search(
                    "prompt|system_message|system_instructions|guidance|scope", text, re.IGNORECASE
                ):
                    if len(text) > 512_000:
                        self.warnings.add(
                            "Skipped embedded prompts in source files over 512,000 characters."
                        )
                        continue
                    files[path] = text
                    identities[path] = identity

        definitions = prompts.definitions(files)
        embedded = {str(path) for path, _ in definitions}
        definitions.update(self.markdown(bundles, identities))
        keys = self.prompt_keys = {}
        for ref, definition in definitions.items():
            path, symbol = ref
            key = self.add(
                path,
                PROMPT if symbol else classify(Path(path.parent.name) / path.name),
                files[path] if symbol else definition.source,
                identities.get(path),
                "Project" if path in identities else "Obo built-in",
                symbol,
                definition,
            )
            keys[ref] = key
            self.parts[key] = definition
        for key, part in self.parts.items():
            self.items[key]["includes"] = [keys[ref] for ref in part.includes]
            self.items[key]["workflows"] = [keys[ref] for ref in part.workflows]

        # Removing the last agent call or renaming a prompt can stop detection.
        # Keep the freshly scanned file reachable for undo while its bytes match.
        for path, identity, text, edit in edited:
            if edit["asset"] not in self.items and edit["classification"] in (PROMPT, HARNESS):
                self.add(path, edit["classification"], text, identity, "Manual edit")

        _, registered = libraries.index(app.db, app.home)
        for absolute, source in registered.items():
            path = Path(absolute)
            if any(path.is_relative_to(folder) for folder in self.excluded):
                continue
            try:
                identity = libraries.directory_identity(path.parent)
                self.add(
                    path, SKILL, read(path, identity), identity, "Registered", skill=source.key
                )
            except folders.UNAVAILABLE:
                self.warnings.add("Some registered skills could not be read.")
        self.compare_skills(app, registered)
        for row in app.db.execute("SELECT id FROM harnesses"):
            try:
                source = harnesses.resolve(app, row["id"])
                text = review_files.read(source)["text"]
                self.add(
                    source.folder / source.path,
                    HARNESS,
                    text,
                    source.identity,
                    "Registered",
                    harness=row["id"],
                )
            except folders.UNAVAILABLE:
                self.warnings.add(
                    "Some registered harnesses are unavailable. Check Manage registrations."
                )
        for row in app.db.execute(
            "SELECT * FROM review_files WHERE project=? AND source=?",
            (app.config["project"], app.config["source"]),
        ):
            path = Path(row["path"])
            kind = row["classification"]
            if (kind == PROMPT and str(path) in embedded) or digest(
                [str(path), kind, ""]
            ) in self.items:
                continue
            try:
                source = review_files.resolve(
                    app.db, app.home, app.config, row["id"], row["pattern"], kind
                )
                self.add(
                    path,
                    kind,
                    review_files.read(source)["text"],
                    source.identity,
                    "Attached",
                    attachment=row["id"],
                    pattern=row["pattern"],
                )
            except folders.UNAVAILABLE:
                self.warnings.add("Some attached files are unavailable.")

    def markdown(self, bundles, identities):
        # Use only documents already scanned in each checkout. Never follow
        # includes from a project into the installation or another worktree.
        installed = {}
        for name in guidance.FILES:
            try:
                installed[name] = inventory.read_text(guidance.ROOT / name)
            except folders.UNAVAILABLE:
                self.warnings.add("Some installed Obo guidance is unavailable.")
        if guidance.ROOT not in bundles and installed not in bundles.values():
            bundles[guidance.ROOT] = installed
        definitions = {}
        for folder, sources in bundles.items():
            for name, text in sources.items():
                path = folder / name
                if name not in guidance.LABELS and path not in identities:
                    self.add(path, classify(name), text, None, "Obo built-in")
                # The Markdown harness is the review target in Obo checkouts.
                # Explicit registrations and attachments still expose code.
                if path in identities:
                    for module in guidance.HARNESSES.get(name, ()):
                        key = digest([str(folder.parent / module), HARNESS, ""])
                        self.items.pop(key, None)
            sections = {}
            try:
                rendered, includes = guidance.render(sources, sections=sections)
                self.warnings.update(composition.validate(sources))
            except Problem as exc:
                self.warnings.add(f"{exc} Showing Markdown source only.")
                rendered, includes = {}, {}
            roots = []
            for name in sources.keys() & guidance.LABELS.keys():
                path = folder / name
                ref = (path, "")
                definitions[ref] = prompts.Definition(
                    *guidance.LABELS[name][:2],
                    None,
                    sources[name],
                    rendered.get(name),
                    [(folder / part, "") for part in includes.get(name, [])],
                )
                if name.startswith("system-prompts/"):
                    roots.append(ref)
                    if name in rendered:
                        definitions[ref].sections = [
                            ((folder / owner, ""), text) for owner, text in sections[name]
                        ]
                        if name in guidance.KEEP_NEWLINE:
                            definitions[ref].sections.append((ref, "\n"))
            prompts.link_workflows(definitions, sorted(roots))
            # Registration is evidence in the JSON context, never a system instruction.
            registration = (folder / composition.REGISTRATION, "")
            if registration in definitions:
                for name in composition.DISCOVERY:
                    job = (folder / name, "")
                    if job in definitions and job not in definitions[registration].workflows:
                        definitions[registration].workflows.append(job)
        return definitions

    def compare_skills(self, app, registered):
        managed = {
            str(Path(c["source"]) / "SKILL.md"): c["destination"]
            for c in links.options(app.db, app.config, [])
        }
        groups = {}
        for item in self.items.values():
            if item["classification"] != SKILL or item["origin"] == "Obo built-in":
                continue
            if item["absolute"] in managed:
                item["linked"] = managed[item["absolute"]]
            groups.setdefault((item["name"], item["sha256"]), []).append(item)

        # Only read companion files when two SKILL.md files already match.
        for (name, sha), candidates in groups.items():
            if len(candidates) < 2:
                continue
            trees = {}
            for item in candidates:
                try:
                    _, tree = links.fingerprint(Path(item["absolute"]).parent, sha)
                    trees.setdefault(tree, []).append(item)
                except folders.UNAVAILABLE:
                    continue
            for tree, copies in trees.items():
                if len(copies) < 2:
                    continue
                for item in copies:
                    item["duplicate"] = tree
                destination = self.roots[0] / ".agents/skills" / name
                if not any(
                    i["absolute"] == str(destination / "SKILL.md") and not i.get("skill")
                    for i in copies
                ):
                    continue
                for item in copies:
                    if item.get("skill"):
                        try:
                            target = links.check_copy(
                                app.config,
                                app.home,
                                registered,
                                Path(item["absolute"]).parent,
                            )
                        except folders.UNAVAILABLE:
                            continue
                        item["consolidatable"] = target == destination

    def listing(self):
        return {
            "items": sorted(
                self.items.values(),
                key=lambda i: (
                    i["origin"] == "Obo built-in",
                    bool(i["workflows"]),
                    i["name"].casefold(),
                    i["absolute"],
                ),
            ),
            "warnings": sorted(self.warnings),
        }

    def read_item(self, app, key):
        require(self.scope == app.config and key in self.items, "Refresh Agent Configuration.")
        item = self.items[key]
        path = Path(item["absolute"])
        if item.get("harness"):
            harnesses.resolve(app, item["harness"])
        if item.get("skill"):
            libraries.resolve(app.db, app.home, item["skill"])
        if item.get("attachment"):
            review_files.resolve(
                app.db,
                app.home,
                app.config,
                item["attachment"],
                item["pattern"],
                item["classification"],
            )
        if item["origin"] == "Obo built-in":
            text, mode = inventory.read_text(path), None
        else:
            with directory(path.parent) as fd:
                text, mode = skills.contents(fd, path.name, identity=self.identities[key])
        require(
            digest(text.encode()) == item["sha256"], "Source changed. Refresh Agent Configuration."
        )
        return text, mode

    def current(self, app, key):
        text, mode = self.read_item(app, key)
        item = self.items[key]
        part = self.parts.get(key)
        if part:
            checked = {item["absolute"]}
            visited = set()
            pending = item["includes"].copy()
            while pending:
                ref = pending.pop()
                if ref in visited:
                    continue
                visited.add(ref)
                name = self.items[ref]["absolute"]
                if name not in checked:
                    self.read_item(app, ref)
                    checked.add(name)
                pending.extend(self.items[ref]["includes"])
        return text, mode

    def undoable(self, item, mode):
        edit = self.edits.get((item["absolute"], item["sha256"]))
        return bool(
            edit
            and edit["identity"] == self.identities[item["id"]]
            and edit["mode"] == mode
            and (edit["asset"] == item["id"] or item["origin"] == "Manual edit")
        )

    def preview(self, app, key, sha, draft):
        self.plan = None
        before, mode = self.current(app, key)
        item = self.items[key]
        require(mode is not None, "Installed Obo files are read-only.")
        require(mode & 0o200, "This file is read-only.")
        require(item["sha256"] == sha, "Source changed. Refresh Agent Configuration.")
        if item["classification"] == SKILL:
            require(item.get("skill"), "Register the skill source before editing.")
        else:
            review_files.validate(Path(item["absolute"]), app.home, app.config)
        undo = draft is None
        if undo:
            require(
                self.undoable(item, mode), "No matching edit to undo. Refresh Agent Configuration."
            )
            row = app.db.execute(
                """SELECT original FROM configuration_edits
                   WHERE project=? AND source=? AND path=? AND sha=?""",
                (*self.context, item["absolute"], sha),
            ).fetchone()
            require(row, "No saved edit to undo.")
            after = row["original"]
        else:
            after = replacement(item, before, draft)
        token = secrets.token_hex(16)
        patch = skills.diff(before, after, Path(item["absolute"]).name)
        report = None
        if not undo or workflow.document(app.config, Path(item["absolute"])) in guidance.LABELS:
            report = checked_edit(
                app, Path(item["absolute"]), item["classification"], before, after, item["lines"]
            ).report
        self.plan = (token, key, mode, after, undo, report)
        return {"token": token, "diff": patch, "workflow": report}

    def draft_check(self, app, token):
        plan = self.plan
        if not plan or plan[0] != token or not plan[5]:
            raise Problem("Preview the changes again before checking.")
        _, key, mode, after, _, report = plan
        before, current_mode = self.current(app, key)
        item = self.items[key]
        check = checked_edit(
            app, Path(item["absolute"]), item["classification"], before, after, item["lines"]
        )
        require(
            mode == current_mode and check.report == report,
            "Workflow context changed. Preview the diff again.",
        )
        return check

    def save(self, app, token, acknowledgment=""):
        plan = self.plan
        if not plan or plan[0] != token:
            raise Problem("Preview the changes again before saving.")
        _, key, mode, after, undo, report = plan
        before, current_mode = self.current(app, key)
        require(mode == current_mode, "File permissions changed. Refresh Agent Configuration.")
        item = self.items[key]
        path = Path(item["absolute"])
        if report is not None:
            check = checked_edit(app, path, item["classification"], before, after, item["lines"])
            require(check.report == report, "Workflow context changed. Preview the diff again.")
            check.confirm(acknowledgment)
        self.plan = None
        identity = self.identities[key]
        source = libraries.Source(key, identity, path.parent, path.name, "file")
        scope = (*self.context, str(path))
        sha = digest(after.encode())
        if not undo:
            # Record the original before replacement. Only a matching result enables Undo.
            with app.db:
                app.db.execute(
                    "INSERT OR REPLACE INTO configuration_edits VALUES(?,?,?,?,?,?,?,?,?)",
                    (*scope, sha, identity, mode, key, item["classification"], before),
                )
        skills.write(source, before, after, mode)
        with app.db:
            app.db.execute(
                """DELETE FROM configuration_edits
                   WHERE project=? AND source=? AND path=? AND (sha<>? OR ?)""",
                (*scope, sha, undo),
            )

    def prompt_sections(self, key, part):
        if not part or not part.text or not part.sections:
            return []
        sections = composition.blocks(
            [(self.prompt_keys[owner], text) for owner, text in part.sections]
        )
        if len(sections) == 1 and sections[0]["id"] == key:
            return []
        return sections

    def detail(self, app, key):
        text, mode = self.current(app, key)
        item = self.items[key]
        part = self.parts.get(key)
        variants = []
        available = []
        path = Path(item["absolute"])
        if part and part.text and not item["symbol"] and path.parent.name == "system-prompts":
            folder = path.parents[1]
            name = path.relative_to(folder).as_posix()
            variants = list(composition.variants(self.bundles[folder], name))
            restricted = {ref for ref, _, _ in guidance.CONDITIONS.values()}
            for ref, label in guidance.LABELS.items():
                if (
                    ref.startswith(("specs/", "instructions/"))
                    and ref in self.bundles[folder]
                    and ref not in restricted
                    and ref != composition.REGISTRATION
                ):
                    available.append({"name": label[0], "reference": "{{" + ref + "}}"})
            for variant in variants:
                for section in variant["sections"]:
                    section["id"] = self.prompt_keys[folder / section["id"], ""]
        body = None
        if item.get("skill"):
            try:
                body = skills.split(text)[1]
            except Problem:
                # Keep malformed registered skills visible for inspection.
                pass
        view = (
            None
            if item["origin"] == "Obo built-in"
            else route_view(app, Path(item["absolute"]), item["classification"], item["lines"])
        )
        return {
            "routes": view.paths if view else None,
            "partialRoutes": bool(view and view.limited),
            "source": part.source if part else text,
            "writable": bool(mode and mode & 0o200),
            "skillBody": body,
            "undo": self.undoable(item, mode),
            "rendered": part.text if part else None,
            "sections": self.prompt_sections(key, part),
            "variants": variants,
            "available": available,
            "versions": self.versions(app.db, key),
        }

    def attach(self, app, key, version, asset):
        self.current(app, asset)
        item = self.items[asset]
        detail = app.discovery(key)
        kind = item["classification"]
        require(
            item["origin"] != "Obo built-in"
            and kind != SKILL
            and detail["version"] == version
            and (detail["assessment"] or {}).get("classification") == kind,
            "Choose a matching project discovery.",
        )
        app.discard()
        return review_files.register(
            app.db,
            app.home,
            app.config,
            key,
            kind,
            Path(item["absolute"]),
            expected=(self.identities[asset], item["sha256"]),
        )

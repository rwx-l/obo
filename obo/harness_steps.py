"""Inspect a step and apply bounded edits to its declarations and settings."""

import re
from pathlib import Path

from . import (
    architecture,
    configuration,
    guidance,
    inventory,
    model,
    review_files,
    semantics,
    skills,
    workflow,
)
from . import discovery_harness as harness
from .common import Problem, digest, directory, require

REFRESH = "Harness changed. Refresh the Library."
INVALID = "Invalid harness proposal. No changes were saved."


def settings(name, text):
    return harness.parse(text)[0] if name == harness.DOCUMENT else {}


def update_document(text, name, position, node, changes):
    # Work backwards so offsets stay valid when both blocks change.
    fences = list(guidance.markdown_fences(text))
    selected = [start for kind, start, _, _ in fences if kind == "mermaid"][position]
    for kind, start, end, body in reversed(fences):
        if not body:
            continue
        updated = body
        if kind == "toml" and "settings" in changes:
            for key, value in changes["settings"].items():
                pattern = rf"(?m)^([ \t]*{re.escape(key)}[ \t]*=[ \t]*)[0-9_]+"
                updated, count = re.subn(pattern, lambda m, value=value: m[1] + str(value), updated)
                require(count == 1, "This setting cannot be changed here.")
        if start == selected:
            declarations = changes.get("declarations", {})
            fields = {view: declarations[view] for view in semantics.VIEWS if view in declarations}
            if "note" in changes:
                fields["note"] = changes["note"]
            for field, value in fields.items():
                require(
                    isinstance(value, str) and len(value) <= 500 and value.isprintable(),
                    "Use a single line of up to 500 characters.",
                )
                pattern = rf"(?m)^([ \t]*)%%[ \t]+{field}[ \t]+{node['id']}[ \t]+[^\n]*(?:\n|$)"
                line = f"%% {field} {node['id']} {value.strip()}\n" if value.strip() else ""
                updated, count = re.subn(
                    pattern, lambda m, line=line: m[1] + line if line else "", updated
                )
                if not count and line:
                    updated += "    " + line
            actual = next(n for n in architecture.parse(updated)["nodes"] if n["id"] == node["id"])
            expected = {**actual["declarations"], "note": actual.get("note", "")}
            require(
                all(expected.get(k, "") == v.strip() for k, v in fields.items()),
                "Check the step description.",
            )
        if updated != body:
            offset = text.index("\n", start, end) + 1
            text = text[:offset] + updated + text[offset + len(body) :]
    if "settings" in changes:
        result = settings(name, text)
        require(
            all(result[k] == v for k, v in changes["settings"].items()),
            "Check the edited defaults.",
        )
    return text


def difference(before, after):
    return {k: v for k, v in after.items() if before.get(k, "") != v}


class Step:
    def __init__(self, app, step, trail):
        config = app.configuration
        require(config and step in config.steps, "Reopen the harness in the Library.")
        require(
            isinstance(trail, list)
            and len(trail) <= 12
            and all(type(i) is int and 0 <= i < semantics.LIMIT for i in trail),
            INVALID,
        )
        key, self.position, self.node, link = config.steps[step]
        self.app, self.config, self.trail = app, config, trail
        self.installed = config.items[key]["origin"] == "Obo built-in"
        self.doc = self.read(key)
        self.name = workflow.document(app.config, self.doc.path)
        self.defaults = {}
        try:
            self.defaults = settings(self.name, self.doc.before)
        except (Problem, ValueError):
            pass
        self.limits = {k: harness.LIMITS[k] for k in self.defaults}
        self.module = self.read(link[0]) if link else None
        self.symbol = link[1] if link else None
        require(not trail or self.module, INVALID)
        self.version = digest(
            [
                step,
                self.doc.mode,
                trail,
                digest(self.module.before.encode()) if self.module else None,
            ]
        )
        self.comparison = []

    def read(self, target):
        config = self.config
        if isinstance(target, str):
            key = target
            path = Path(config.items[key]["absolute"])
            text, mode = config.read_item(self.app, key)
            identity = config.identities[key]
        else:
            path, expected = target
            key = digest([str(path), configuration.HARNESS, ""])
            identity = None if self.installed else config.module_identities.get(path)
            if identity:
                with directory(path.parent) as fd:
                    text, mode = skills.contents(fd, path.name, identity=identity)
            else:
                text, mode = inventory.read_text(path), None
            require(digest(text.encode()) == expected, REFRESH)
        return configuration.Edit(
            path, identity or "", key, configuration.HARNESS, mode or 0, text, ""
        )

    def detail(self):
        detail = {
            "version": self.version,
            "settings": self.defaults,
            "limits": self.limits,
            "writable": not self.trail and bool(self.doc.mode & 0o200),
            "undo": bool(self.undo_changes()) if not self.trail else False,
        }
        if self.module:
            detail["behavior"] = semantics.analyse(
                self.module.path, self.module.before, symbol=self.symbol, trail=self.trail
            )
        else:
            detail["behavior"] = {
                "rows": [],
                "gap": "No corresponding operation was found in the local inventory."
                if "linked" in self.node
                else "Only the authored description is available for this step.",
            }
        return detail

    def request(self, goal, note):
        require(not self.trail and self.doc.mode & 0o200, "This step is read-only.")
        require(
            isinstance(goal, str) and 0 < len(goal.strip()) <= 2000 and type(note) is bool,
            "Describe the intended change.",
        )
        context = {"goal": goal.strip()}
        if self.defaults:
            context["settings"] = self.defaults
        if note:
            context["note"] = self.node.get("note", "")
        require(len(context) > 1, "Select editable material.")
        return model.request(
            self.app.config["connection"],
            context,
            guidance.compose(guidance.HARNESS_CHANGE, context),
        ), context

    def proposal(self, result, context):
        require(
            isinstance(result, dict)
            and set(result) == {"reason", "changes"}
            and isinstance(result["reason"], str)
            and 0 < len(result["reason"].strip()) <= 2000,
            INVALID,
        )
        changes = result["changes"]
        require(isinstance(changes, dict) and changes.keys() <= context.keys() - {"goal"}, INVALID)
        return {"reason": result["reason"], "changes": changes}

    def undo_changes(self):
        # Prove that the last save touched only these fields on this step.
        doc = self.doc
        if not self.config.undoable(self.config.items[doc.key], doc.mode):
            return None
        row = self.app.db.execute(
            "SELECT original FROM configuration_edits WHERE project=? AND source=? AND path=? AND sha=?",
            (*self.config.context, str(doc.path), digest(doc.before.encode())),
        ).fetchone()
        if not row:
            return None
        original = row[0].replace("\r\n", "\n")
        try:
            diagrams = [b for k, b in guidance.harness_sections(original) if k == "mermaid"]
            prior = next(
                n
                for n in architecture.parse(diagrams[self.position])["nodes"]
                if n["id"] == self.node["id"]
            )
            prior_settings = settings(self.name, original)

            def changes_between(a, b, old, new):
                result = {}
                if a.get("note", "") != b.get("note", ""):
                    result["note"] = b.get("note", "")
                decl = {
                    v: b["declarations"].get(v, "")
                    for v in semantics.VIEWS
                    if a["declarations"].get(v) != b["declarations"].get(v)
                }
                if decl:
                    result["declarations"] = decl
                if changed := difference(old, new):
                    result["settings"] = changed
                return result

            forward = changes_between(prior, self.node, prior_settings, self.defaults)
            if forward and update_document(
                original, self.name, self.position, prior, forward
            ) == doc.before.replace("\r\n", "\n"):
                return changes_between(self.node, prior, self.defaults, prior_settings), row[0]
        except (Problem, ValueError, IndexError, StopIteration, TypeError):
            pass
        return None

    def edits(self, changes):
        file = self.doc
        require(not self.trail and file.mode & 0o200 and file.identity, "This step is read-only.")
        require(
            isinstance(changes, dict)
            and changes
            and changes.keys() <= {"settings", "note", "declarations", "undo"},
            INVALID,
        )
        original = None
        undo = "undo" in changes
        if undo:
            previous = self.undo_changes()
            if not previous or len(changes) != 1 or changes["undo"] is not True:
                raise Problem("No matching step edit to undo.")
            changes, original = previous
        if "settings" in changes:
            values = changes["settings"]
            require(
                isinstance(values, dict)
                and values
                and values.keys() <= self.defaults.keys()
                and all(
                    type(n) is int and self.limits[k][1] <= n <= self.limits[k][2]
                    for k, n in values.items()
                ),
                "Choose whole numbers within the setting limits.",
            )
        if "declarations" in changes:
            fields = changes["declarations"]
            require(
                isinstance(fields, dict) and fields and fields.keys() <= set(semantics.VIEWS),
                INVALID,
            )
        draft = update_document(
            file.before.replace("\r\n", "\n"), self.name, self.position, self.node, changes
        )
        file.after = configuration.replacement(self.config.items[file.key], file.before, draft)
        if original is not None:
            file.after = original
            file.undo = True
        self.comparison = []

        def compare(label, before, after):
            if before != after:
                self.comparison.append({"label": label, "before": str(before), "after": str(after)})

        for k, v in changes.get("settings", {}).items():
            compare(self.limits[k][0], self.defaults[k], v)
        if "note" in changes:
            compare("Step description", self.node.get("note", ""), changes["note"].strip())
        for k, v in changes.get("declarations", {}).items():
            compare(k + " description", self.node["declarations"].get(k, ""), v.strip())
        require(self.comparison, "No changes to save.")
        review_files.validate(file.path, self.app.home, self.app.config)
        check = configuration.checked_edit(
            self.app, file.path, file.kind, file.before, file.after, None
        )
        require(not check.report["errors"], "Resolve workflow errors first.")
        warnings = list(check.report["warnings"])
        if "settings" in changes:
            warnings.append(
                "These defaults apply across the harness. Project overrides take precedence."
            )
        return [file], warnings

"""Local files chosen with the native picker or attached from a registered harness."""

from pathlib import Path

from . import discovery, folders, guidance, libraries, skills
from .common import digest, directory, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS review_files(
 id TEXT PRIMARY KEY, project TEXT, source TEXT, pattern TEXT, classification TEXT,
 path TEXT, identity TEXT);
"""


def validate(path, state, config):
    require(
        path.is_absolute()
        and ".." not in path.parts
        and ".git" not in path.parts
        and not path.is_relative_to(state)
        and not path.is_relative_to(config["source"])
        and path.name.casefold() != "skill.md"
        and path.name.isprintable(),
        "Choose a local text file outside Git metadata, Obo state and history. Review skills in the Library.",
    )
    return libraries.directory_identity(path.parent)


def register(db, state, config, pattern, category, path, *, expected=None):
    require(
        category in discovery.CLASSES and category != "Skill improvement",
        "Choose a file discovery.",
    )
    identity = validate(path, state, config)
    if expected:
        require(identity == expected[0], "Harness folder changed. Register it again.")
    scope = (config["project"], config["source"], pattern, category, str(path))
    key = "file:" + digest(scope)
    with db:
        db.execute(
            "INSERT OR REPLACE INTO review_files VALUES(?,?,?,?,?,?,?)", (key, *scope, identity)
        )
        data = read(resolve(db, state, config, key, pattern, category))
        if expected:
            require(data["sha256"] == expected[1], "Harness changed. Refresh before attaching it.")
    return key


def resolve(db, state, config, key, pattern, category):
    row = db.execute(
        """SELECT * FROM review_files WHERE id=? AND project=? AND source=?
           AND pattern=? AND classification=?""",
        (key, config["project"], config["source"], pattern, category),
    ).fetchone()
    require(row, "Choose a file attached to this discovery.")
    path = Path(row["path"])
    require(
        validate(path, state, config) == row["identity"], "Folder changed. Choose the file again."
    )
    return libraries.Source(key, row["identity"], path.parent, path.name, "file")


def read(source):
    with directory(source.folder) as fd:
        text, mode = skills.contents(fd, source.path, identity=source.identity)
    return {
        "id": source.library,
        "name": source.path,
        "path": source.path,
        "text": text,
        "mode": mode,
        "sha256": digest(text.encode()),
    }


def listing(db, state, config, pattern, category, tokens):
    results = []
    for row in db.execute(
        """SELECT id,path FROM review_files WHERE project=? AND source=?
           AND pattern=? AND classification=? ORDER BY rowid DESC""",
        (config["project"], config["source"], pattern, category),
    ):
        key = row["id"]
        item = {"id": key, "absolute": row["path"], "name": Path(row["path"]).name}
        try:
            data = read(resolve(db, state, config, key, pattern, category))
            item["sha256"] = data["sha256"]
            item["lines"] = len(data["text"].splitlines())
            if category == "Harness improvement" and any(diagram_ranges(data["text"])):
                item["hasDiagram"] = True
            item.update(discovery.passage(data["text"], tokens))
        except folders.UNAVAILABLE:
            item["missing"] = True
        results.append(item)
    return results


def selection_span(text, bounds):
    lines = text.splitlines(keepends=True)
    require(
        isinstance(bounds, list)
        and len(bounds) == 2
        and all(type(n) is int for n in bounds)
        and 1 <= bounds[0] <= bounds[1] <= len(lines),
        "Choose a valid range of lines from this file.",
    )
    return sum(map(len, lines[: bounds[0] - 1])), sum(map(len, lines[: bounds[1]]))


def selection(text, bounds):
    start, end = selection_span(text, bounds)
    return text[start:end]


def diagram_ranges(text):
    # Parse the original file first. An excerpt may start inside a diagram.
    for language, start, end, _ in guidance.markdown_fences(text):
        if language.split()[:1] == ["mermaid"]:
            yield start, end


def review_parts(text, start=0, end=None):
    """Return alternating ordinary and diagram passages within the requested span."""
    if end is None:
        end = len(text)
    parts = []
    for left, right in diagram_ranges(text):
        if right <= start or left >= end:
            continue
        parts.extend((text[start:left], text[max(start, left) : min(end, right)]))
        start = right
    parts.append(text[start:end])
    return parts


def without_diagrams(parts):
    return "[Diagram omitted]\n".join(parts[::2])

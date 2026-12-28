"""Reusable local harness files. Conversation paths are matching hints only."""

import re
from pathlib import Path

from . import discovery, folders, libraries, review_files, skills
from .common import digest, require

CATEGORY = "Harness improvement"
SCHEMA = """
CREATE TABLE IF NOT EXISTS harnesses(
 id TEXT PRIMARY KEY, path TEXT UNIQUE NOT NULL, identity TEXT NOT NULL);
"""

# Only show a suggested filename when it occurs in the historical exchange.
FILE = re.compile(
    r"(?<![\w./-])(?:[\w./-]*/)?(?:Makefile|Dockerfile|[\w.-]+\.(?:py|[cm]?[jt]s|tsx|sh|bash|rb|go|rs|"
    r"md|ps1|toml|ya?ml|jsonc?|ini|cfg|conf|java|cs))\b",
    re.IGNORECASE,
)


def register(app, path, expected=None):
    identity = review_files.validate(path, app.home, app.config)
    require(expected is None or expected == identity, "Folder changed. Choose the file again.")
    key = "harness:" + digest([str(path), identity])
    review_files.read(libraries.Source(key, identity, path.parent, path.name, "file"))
    with app.db:
        app.db.execute("INSERT OR REPLACE INTO harnesses VALUES(?,?,?)", (key, str(path), identity))
    return key


def resolve(app, key):
    row = app.db.execute("SELECT * FROM harnesses WHERE id=?", (key,)).fetchone()
    require(row, "Harness no longer registered. Refresh the library.")
    path = Path(row["path"])
    require(
        review_files.validate(path, app.home, app.config) == row["identity"],
        "Harness folder changed. Register the file again.",
    )
    return libraries.Source(key, row["identity"], path.parent, path.name, "file")


def evidence(examples):
    texts = [
        example[role]["text"] for example in examples for role in ("request", "reply", "correction")
    ]
    tokens = set()
    hints = dict.fromkeys(
        name.removeprefix("./")
        for text in texts
        for name in FILE.findall(text)
        if len(name) <= 500 and ".." not in Path(name).parts
    )
    for text in texts:
        tokens.update(skills.terms(discovery.excerpt(text)))
    return texts, tokens, list(hints)


def match(path, text, hints, tokens):
    # A basename alone can refer to several files. Return all ties to the user.
    exact = any(
        str(path) == hint or ("/" in hint and str(path).endswith("/" + hint)) for hint in hints
    )
    named = exact or path.name in hints
    # Bound the amount of code scanned for a suggestion in a large library.
    snippet = discovery.passage(text[:128_000], tokens)
    words = sorted(tokens & skills.terms(snippet.get("passage", "")))
    if named:
        reason = (
            "The conversation mentions this path."
            if exact
            else "The conversation mentions this filename."
        )
    elif len(words) >= 2:
        reason = "Terms shared with the conversation · " + ", ".join(words[:4]) + "."
    else:
        return {}
    return {
        **snippet,
        "reason": reason,
        "score": (100 if named and exact else 50 if named else 0) + min(len(words), 10),
    }


def listing(app, examples=()):
    texts, tokens, hints = evidence(examples)
    items = []
    for row in app.db.execute(
        """SELECT h.*, (SELECT count(*) FROM review_files f
           WHERE f.classification=? AND f.path=h.path) AS uses
           FROM harnesses h ORDER BY h.path""",
        (CATEGORY,),
    ):
        key = row["id"]
        path = Path(row["path"])
        item = {"id": key, "name": path.name, "absolute": str(path), "uses": row["uses"]}
        try:
            data = review_files.read(resolve(app, key))
            item.update(sha256=data["sha256"], lines=len(data["text"].splitlines()))
            if texts:
                item.update(match(path, data["text"], hints, tokens))
        except folders.UNAVAILABLE:
            item["missing"] = True
        items.append(item)
    items.sort(key=lambda item: int(item.get("score", 0)), reverse=True)
    return {"items": items, "hints": hints[:3]}

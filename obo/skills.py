"""Read local files and derive a single, reviewable body edit."""

import difflib
import os
import re
import secrets
import stat
from pathlib import Path

import yaml

from .common import Problem, digest, directory, open_regular, require


def split(text):
    require("\x00" not in text, "Invalid Markdown.")
    head = re.match(r"\A---[ \t]*\r?\n(.*?)^---[ \t]*(?:\r?\n|$)", text, re.DOTALL | re.MULTILINE)
    if head is None:
        raise Problem("SKILL.md needs YAML frontmatter with name and description.")
    try:
        meta = yaml.safe_load(head[1])
    except (yaml.YAMLError, RecursionError, ValueError) as exc:
        raise Problem("Invalid skill frontmatter.") from exc
    require(
        isinstance(meta, dict)
        and all(isinstance(meta.get(k), str) and meta[k].strip() for k in ("name", "description")),
        "Missing skill name or description.",
    )
    return head[0], text[head.end() :], meta


def validate_file(info):
    require(
        stat.S_ISREG(info.st_mode)
        and info.st_uid == os.getuid()
        and info.st_nlink == 1
        and not stat.S_IMODE(info.st_mode) & 0o7000,
        "Choose a regular file you own without hard links or special mode bits.",
    )
    require(info.st_size <= 2_000_000, "File exceeds 2 MB.")


def contents(fd, name="SKILL.md", *, identity=None):
    if identity is not None:
        folder = os.fstat(fd)
        require(digest([folder.st_dev, folder.st_ino]) == identity, "File directory changed.")
    with open_regular(fd, name) as stream:
        info = os.fstat(stream.fileno())
        validate_file(info)
        raw = stream.read(2_000_001)
        require(len(raw) <= 2_000_000, "File exceeds 2 MB.")
        require(b"\x00" not in raw, "Choose a UTF-8 text file.")
        return raw.decode(), stat.S_IMODE(info.st_mode)


def skill(source):
    root, path = source.folder, source.path
    with directory(root / Path(path).parent) as fd:
        text, mode = contents(fd, identity=source.identity)
    _, _, meta = split(text)
    return {
        "id": digest([str(root), path]),
        "name": meta["name"],
        "description": meta["description"],
        "path": path,
        "text": text,
        "mode": mode,
        "sha256": digest(text.encode()),
    }


def terms(text):
    return set(re.findall(r"[^\W_][\w-]{2,}", text.casefold())) - {
        "the",
        "for",
        "and",
        "that",
        "this",
        "all",
        "use",
        "our",
        "you",
        "are",
        "with",
        "from",
        "keep",
        "will",
    }


def rank(name, description, body, tokens):
    if not tokens:
        return {"score": 0, "matched": [], "passage": ""}
    names = terms(name + " " + description)
    common = tokens & (terms(body) | names)
    score = len(common) + 2 * len(tokens & names)
    line = max(body.splitlines(), key=lambda s: len(terms(s) & tokens), default="")
    return {
        "score": score,
        "matched": sorted(common)[:8],
        "passage": line[:300] if terms(line) & tokens else "",
    }


def diff(before, after, path):
    # Keep a visible marker when a final newline is absent.
    lines = difflib.unified_diff(
        before.splitlines(True), after.splitlines(True), fromfile="a/" + path, tofile="b/" + path
    )
    return "".join(s if s.endswith("\n") else s + "\n\\ No newline at end of file\n" for s in lines)


def substitute(text, old, replacement, *, skill=True):
    head, body, _ = split(text) if skill else ("", text, None)
    require(
        isinstance(old, str) and old.strip() and isinstance(replacement, str),
        "Supply an existing passage and a replacement.",
    )
    old = old.replace("\r\n", "\n")
    replacement = replacement.replace("\r\n", "\n")
    require("\r" not in replacement and "\x00" not in replacement, "Invalid replacement.")
    normalized = body.replace("\r\n", "\n")
    pos = normalized.find(old)
    require(
        pos >= 0 and normalized.find(old, pos + 1) < 0,
        "The quoted passage must occur exactly once in the editable text. Include a neighbouring line.",
    )
    require(old != replacement, "The replacement would make no change.")
    lines = set(re.findall(r"\r?\n", body)) or set(re.findall(r"\r?\n", head))
    require(len(lines) <= 1, "Resolve mixed line endings before changing this file.")
    eol = next(iter(lines), "\n")
    result = head + body.replace(old.replace("\n", eol), replacement.replace("\n", eol), 1)
    if skill:
        split(result)
    require(len(result.encode()) <= 2_000_000, "File exceeds 2 MB.")
    return result


def write(source, expected, result, mode):
    root, path = source.folder, source.path
    name = Path(path).name
    identity = source.identity
    require(source.kind == "file" or name == "SKILL.md", "Invalid skill path.")
    parent = root / Path(path).parent
    with directory(parent) as fd:
        require(
            contents(fd, name, identity=identity) == (expected, mode),
            "File changed before replacement. Reopen the review.",
        )
        temp = ".obo-" + secrets.token_hex(16)
        out = os.open(temp, os.O_WRONLY | os.O_EXCL | os.O_CREAT | os.O_NOFOLLOW, 0o600, dir_fd=fd)
        try:
            with os.fdopen(out, "wb") as stream:
                stream.write(result.encode())
                stream.flush()
                os.fchmod(stream.fileno(), mode)
                os.fsync(stream.fileno())
            require(
                contents(fd, name, identity=identity) == (expected, mode),
                "File changed before replacement. Reopen the review.",
            )
            os.replace(temp, name, src_dir_fd=fd, dst_dir_fd=fd)
            os.fsync(fd)
            require(
                contents(fd, name, identity=identity) == (result, mode),
                "Could not verify the write. Check the working file.",
            )
        finally:
            try:
                os.unlink(temp, dir_fd=fd)
            except FileNotFoundError:
                pass

"""Read registered working files and derive a single, reviewable body edit."""

import difflib
import os
import re
import secrets
import stat
import subprocess
from pathlib import Path

import yaml

from .common import Problem, digest, directory, open_regular, require


def git(root, *args, optional=False, protocols=None, index=None, data=None, diagnose=False):
    # Avoid inherited repo selectors, external diff helpers, fsmonitor and hooks.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(
        GIT_OPTIONAL_LOCKS="0",
        GIT_LITERAL_PATHSPECS="1",
        GIT_TERMINAL_PROMPT="0",
        GIT_NO_LAZY_FETCH="1",
        GIT_NO_REPLACE_OBJECTS="1",
    )
    # check-ignore takes paths, rejects pathspec magic and returns 1 for no match.
    checking_ignore = args[0] == "check-ignore"
    if checking_ignore:
        del env["GIT_LITERAL_PATHSPECS"]
    if index is not None:
        env["GIT_INDEX_FILE"] = str(index)
    if protocols:
        env.update(GIT_ALLOW_PROTOCOL=protocols, GIT_ASKPASS="/bin/false")
    # A new clone uses its pinned directory even if an ancestor is moved.
    pinned = isinstance(root, int)
    run = subprocess.run(
        [
            "git",
            "-c",
            "core.fsmonitor=false",
            "-c",
            "core.hooksPath=/dev/null",
            "-C",
            f"/proc/self/fd/{root}" if pinned else str(root),
            *args,
        ],
        check=False,
        pass_fds=(root,) if pinned else (),
        env=env,
        stdin=subprocess.DEVNULL if data is None else None,
        input=data,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE if diagnose else subprocess.DEVNULL,
        timeout=60 if protocols else 10,
    )
    if run.returncode and not (checking_ignore and run.returncode == 1):
        if diagnose:
            # Remote errors can contain credentials or untrusted server messages.
            error = run.stderr.lower()
            if any(
                s in error
                for s in (
                    b"could not read username",
                    b"could not read password",
                    b"authentication failed",
                    b"terminal prompts disabled",
                )
            ):
                raise Problem(
                    "Git could not sign in. Configure a Git credential helper or use an SSH remote."
                )
            if b"permission denied (publickey)" in error:
                raise Problem("SSH authentication failed. Check your key and SSH agent.")
            if b"protected branch" in error or b"repository rule" in error:
                raise Problem(
                    "Branch rules rejected the push. Check the repository's pull request requirements."
                )
            if b"403" in error or b"permission denied" in error or b"write access" in error:
                raise Problem("The remote denied access. Check your repository permissions.")
            if b"non-fast-forward" in error or b"fetch first" in error:
                raise Problem("The remote branch changed. Fetch and review it before pushing.")
            if b"could not resolve" in error or b"failed to connect" in error:
                raise Problem("Git could not connect to the remote. Check your network.")
        if optional:
            return None
        raise Problem("Choose a readable Git checkout with tracked skills.")
    return run.stdout


def tracked(root):
    require(root.resolve() == root, "Skill directory moved or became a link.")
    files = git(root, "ls-files", "--stage", "-z", "--", ".").decode().split("\0")
    for entry in files:
        if not entry:
            continue
        status, path = entry.split("\t", 1)
        mode, _, stage = status.split()
        if stage == "0" and mode in ("100644", "100755") and Path(path).name == "SKILL.md":
            yield path


def worktree(project, path):
    def common(root):
        return git(root, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()

    require(
        common(project) == common(path)
        and Path(git(path, "rev-parse", "--show-toplevel").decode().rstrip("\n")) == path,
        "Choose a worktree root of the selected project.",
    )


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


def contents(fd, name="SKILL.md", *, identity=None):
    if identity is not None:
        folder = os.fstat(fd)
        require(digest([folder.st_dev, folder.st_ino]) == identity, "File directory changed.")
    with open_regular(fd, name) as stream:
        info = os.fstat(stream.fileno())
        require(info.st_size <= 2_000_000, "File exceeds 2 MB.")
        raw = stream.read(2_000_001)
        require(len(raw) <= 2_000_000, "File exceeds 2 MB.")
        if identity is not None:
            require(
                info.st_uid == os.getuid()
                and info.st_nlink == 1
                and not stat.S_IMODE(info.st_mode) & 0o7000,
                "Choose a regular file you own without hard links or special mode bits.",
            )
            require(b"\x00" not in raw, "Choose a UTF-8 text file.")
        return raw.decode(), stat.S_IMODE(info.st_mode)


def read(root, path):
    with directory(root / Path(path).parent) as fd:
        text, mode = contents(fd)
    _, _, meta = split(text)
    return {
        "id": digest([str(root), path]),
        "name": meta["name"],
        "description": meta["description"],
        "path": path,
        "text": text,
        "mode": mode,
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


def skill(source):
    root, path = source.folder, source.path
    result = read(root, path)
    if source.kind == "directory":
        return {
            **result,
            "sha256": digest(result["text"].encode()),
            "revision": "",
            "staged": False,
            "dirty": False,
            "local": "",
        }
    revision = git(root, "log", "-1", "--format=%h", "--", path, optional=True)
    # Git status can invoke user-configured clean filters. Compare blob bytes directly.
    prefix = git(root, "rev-parse", "--show-prefix").decode().rstrip("\n")
    base = git(root, "cat-file", "blob", "HEAD:" + prefix + path, optional=True)
    index = git(root, "cat-file", "blob", ":" + prefix + path)
    return {
        **result,
        "sha256": digest(result["text"].encode()),
        "revision": revision.decode().strip() if revision else "",
        "staged": index != base,
        "dirty": index != result["text"].encode(),
        "local": diff((base or b"").decode(errors="replace"), result["text"], path),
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
    if source.kind == "git":
        require(path in tracked(root), "Target is no longer tracked.")
    name = Path(path).name
    identity = source.identity if source.kind == "file" else None
    require(identity is not None or name == "SKILL.md", "Invalid skill path.")
    parent = root / Path(path).parent
    with directory(parent) as fd:
        if identity is not None:
            # Verify the pinned folder before creating a temporary copy of the file.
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

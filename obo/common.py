import hashlib
import json
import os
import stat
from contextlib import contextmanager
from pathlib import Path


class Problem(Exception):
    """Safe to display. Never include credentials or raw API errors."""


def digest(value):
    if not isinstance(value, bytes):
        value = json.dumps(value, ensure_ascii=False, sort_keys=True).encode()
    return hashlib.sha256(value).hexdigest()


def require(condition, message):
    if not condition:
        raise Problem(message)


@contextmanager
def directory(path: Path):
    """Walk from / via pinned directory descriptors, never following links."""
    require(path.is_absolute() and ".." not in path.parts, "Invalid directory.")
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
    fd = os.open("/", flags)
    try:
        for part in path.parts[1:]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def open_regular(parent, name):
    require(name not in ("", ".", "..") and "/" not in name, "Invalid file name.")
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise Problem("Expected a regular file.")
    return os.fdopen(fd, "rb")

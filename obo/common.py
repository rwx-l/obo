import hashlib
import json
import os
import stat
from contextlib import contextmanager
from pathlib import Path


class Problem(Exception):
    """Safe to display. Never include credentials or raw API errors."""


class MeteredReply(dict[str, object]):
    """Provider metadata stays outside the model-controlled JSON fields."""

    def __init__(self, data, inputs, outputs):
        super().__init__(data)
        self.inputs = inputs
        self.outputs = outputs


def metered(data, usage, input_key, output_key):
    if isinstance(data, dict) and isinstance(usage, dict):
        counts = usage.get(input_key), usage.get(output_key)
        if all(type(n) is int and 0 <= n <= 10**9 for n in counts):
            return MeteredReply(data, *counts)
    return data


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

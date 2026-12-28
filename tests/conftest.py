import pytest

from .support import CONNECTION, Fixture, conversation


@pytest.fixture
def workspace(tmp_path):
    f = Fixture(tmp_path)
    f.file.unlink()
    for name in ("first", "second"):
        conversation(f, name)
    f.app.choose("project", f.project)
    f.app.choose("source", f.source)
    f.app.configure(CONNECTION)
    try:
        yield f
    finally:
        f.app.close()

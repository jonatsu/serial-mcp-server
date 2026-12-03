from __future__ import annotations

import os
import stat
from collections.abc import Iterator

import pytest

from serial_mcp_server.private_files import make_private_dirs

POSIX_ONLY = pytest.mark.skipif(os.name == "nt", reason="needs POSIX file modes")
pytestmark = POSIX_ONLY


@pytest.fixture(autouse=True)
def permissive_umask() -> Iterator[None]:
    """A common umask that lets other users list new directories unless the code asks otherwise."""
    previous = os.umask(0o022)
    try:
        yield
    finally:
        os.umask(previous)


def mode(path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def test_every_missing_level_is_created_owner_only(tmp_path):
    target = tmp_path / "data" / "logs" / "nested"

    make_private_dirs(target)

    assert [mode(p) for p in (tmp_path / "data", tmp_path / "data" / "logs", target)] == [0o700] * 3


def test_an_existing_directory_keeps_its_mode(tmp_path):
    existing = tmp_path / "shared"
    existing.mkdir()
    existing.chmod(0o755)

    make_private_dirs(existing / "logs")

    assert mode(existing) == 0o755
    assert mode(existing / "logs") == 0o700


def test_an_existing_target_is_left_alone(tmp_path):
    tmp_path.chmod(0o755)

    make_private_dirs(tmp_path)

    assert mode(tmp_path) == 0o755


def test_a_file_in_the_path_raises(tmp_path):
    blocker = tmp_path / "logs"
    blocker.write_text("not a directory")

    with pytest.raises(OSError):
        make_private_dirs(blocker / "nested")

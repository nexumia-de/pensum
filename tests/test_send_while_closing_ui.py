"""Closing or quitting Day Planner while it writes to the sync folder (#188,
docs/closed-pages.md): the real application in a process of its own
(closing_app.py), without anything else that keeps it running, ends only
after the answer was stored. What this does not show: a real server, the
phone and the Flatpak's Background portal. Needs a display."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    pytest.skip("needs a display", allow_module_level=True)

from pensum import settings  # noqa: E402
from pensum.store.files import Files  # noqa: E402
from pensum.sync import base  # noqa: E402
from conftest import FIXTURES  # noqa: E402

SLOW_SECONDS = 1.5  # closing_app.py's


@pytest.fixture
def start(tmp_path):
    """`start(how, way)` runs the application to its end and returns what it
    said; it keeps the data of this test's XDG directories."""
    shutil.copytree(FIXTURES / "sync", tmp_path / "sync")

    def run(how, way="close", **extra):
        done = subprocess.run(
            [sys.executable, str(Path(__file__).with_name("closing_app.py")),
             str(tmp_path / "sync"), how, way],
            env={**os.environ, **extra}, capture_output=True, text=True, timeout=30)
        assert done.returncode == 0, done.stderr
        said = {"toasts": []}
        for line in done.stdout.splitlines():
            found = json.loads(line)
            if "toast" in found:
                said["toasts"].append(found["toast"])
            said.update(found)
        said["stderr"] = done.stderr
        return said
    return run


def stored(said):
    """The base, the settings and the changed task's title on the disk."""
    files = Files()
    return (base.load(files, said["key"]), settings.Store().load(),
            files.load().tasks[said["task"]]["title"])


@pytest.mark.parametrize("way", ["close", "quit", "quit-dialog"])
@pytest.mark.parametrize("how", ["send", "replace"])
def test_it_ends_only_after_the_answer_was_stored(start, how, way):
    said = start(how, way)
    new = said["version"] + 1 if how == "send" else 1   # a replacement counts from 1
    assert new != said["version"]
    found, kept, title = stored(said)
    assert found.sync_version == new
    assert found.data["task"]["entities"][said["task"]]["title"] == "Sent while closing"
    assert kept.sync_seen_version == new and kept.sync_sent_at
    assert title == "Sent while closing"
    assert said["ended"] - said["left"] < SLOW_SECONDS + 5


def test_quitting_does_not_wait_when_nothing_is_under_way(start):
    said = start("open")
    assert "task" not in said


def test_opened_again_while_a_quit_waits_it_stays_open(start):
    said = start("send", "reopen")
    assert said["windows"] == 1 and said["open_after_answer"]
    assert stored(said)[0].sync_version == said["version"] + 1


def test_a_conflict_is_told_at_the_next_start(start):
    """The own edit is no longer in the data, and the application ended
    before anybody could be told."""
    said = start("send", CLOSING_APP_CONFLICT="1")
    assert "1 conflict not sent" not in said["toasts"]
    assert "1 conflict not sent" in start("open")["toasts"]
    assert "1 conflict not sent" not in start("open")["toasts"]     # once


def test_a_send_that_fails_unexpectedly_ends_too(start):
    said = start("crash")
    assert "made up" in said["stderr"]
    assert said["ended"] - said["left"] < SLOW_SECONDS + 5


def test_a_folder_that_never_answers_does_not_keep_it_running(start):
    said = start("stuck", CLOSING_APP_LIMIT="2")
    assert said["ended"] - said["left"] < 5
    assert "no answer from the sync folder" in said["stderr"]
    assert stored(said)[0].sync_version == said["version"]

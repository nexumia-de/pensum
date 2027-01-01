"""Shared fixtures: private XDG directories and Super Productivity's own
test backups (tests/fixtures, from its e2e and validation fixtures)."""
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

# The shared package from the sibling checkout, last: scripts/check.sh sets
# PYTHONPATH to the commit the Flatpak manifest pins, and that one must win.
sys.path.append(str(Path(__file__).resolve().parents[2] / "phosh-toolkit" / "lib"))

FIXTURES = Path(__file__).resolve().parent / "fixtures"

# Run inside the built Flatpak (docs/dev-environment.md, "Tests in the
# shipped runtime"). The app ships QuestArc's engine, so a test that needs
# it fails there without it instead of being skipped.
IN_FLATPAK = Path("/.flatpak-info").exists()
if IN_FLATPAK:
    os.environ.setdefault("PENSUM_REQUIRE_ENGINE", "1")


@pytest.fixture
def needs_git():
    """For tests on a real Git repository. Git plays the desktop and GitHub
    there; the app never runs it, and the GNOME runtime has none. Anywhere
    else a missing git fails the test."""
    if IN_FLATPAK and not shutil.which("git"):
        pytest.skip("needs git, which the GNOME runtime does not have")


@pytest.fixture(autouse=True)
def xdg(tmp_path, monkeypatch):
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
    monkeypatch.delenv("PENSUM_DEMO", raising=False)
    # The token of "Report a Problem…" stays out of the real keyring.
    monkeypatch.setenv("PHOSH_TOOLKIT_TEST_KEYRING", "memory")
    # QuestArc's texts follow the locale (German through the engine); the
    # tests read English unless a test sets another.
    monkeypatch.setenv("LANG", "C.UTF-8")
    for name in ("LC_ALL", "LC_MESSAGES", "PENSUM_DEMO_JOURNEY"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def sp_backup():
    return FIXTURES / "test-backup-with-archives.json"


@pytest.fixture
def frozen_state(tmp_path):
    """Super Productivity 18.15's frozen state as a bare dataset file, the
    shape of its automatic desktop backups."""
    state = json.loads((FIXTURES / "frozen-state-v18.15.json").read_text())["state"]
    path = tmp_path / "2026-07-18_120000.json"
    path.write_text(json.dumps(state))
    return path


@pytest.fixture(scope="session")
def application(tmp_path_factory):
    """One application for all UI tests, in every test module: a second
    one with the same id can't register on the session bus. It keeps the
    data directory of its start (whats-new.json), so that one is private."""
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw
    from pensum.main import Application
    application = Application()
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("XDG_DATA_HOME", str(tmp_path_factory.mktemp("app-data")))
        application.register(None)
    Adw.init()
    yield application


@pytest.fixture
def app(application):
    """The application without a window: one a test left open is closed
    after it, or the next test's reminder watcher would work on that
    window's dataset instead of the file (#93)."""
    yield application
    import time
    from gi.repository import GLib
    context = GLib.MainContext.default()
    deadline = time.monotonic() + 5
    while application.get_windows() and time.monotonic() < deadline:
        for window in application.get_windows():
            # An open dialog takes the window's close request for itself.
            dialog = getattr(window, "get_visible_dialog", lambda: None)()
            if dialog is not None:
                dialog.force_close()
            window.close()
        while context.pending():
            context.iteration(False)
    # A window that refuses to close fails here, not in a later test.
    assert not application.get_windows(), "a window did not close"

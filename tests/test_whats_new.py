"""After an update: one toast on the first start and none on the second,
through the real application; the release notes in About; no toast in a
demo run. The toolkit tests which updates bring a toast. Needs a display."""
import json
import os
import tempfile

import pytest

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    pytest.skip("needs a display", allow_module_level=True)

from journey_support import iterate, labels  # noqa: E402
from pensum import APP_ID, VERSION, main, settings  # noqa: E402
from pensum.main import Adw  # noqa: E402
from pensum.store.files import Files  # noqa: E402
from phosh_toolkit import whats_new  # noqa: E402
from phosh_toolkit.settings import app_dir  # noqa: E402


@pytest.fixture
def start(app, monkeypatch):
    """Starts the app as a new process would: reads the kept version again
    and activates twice. Returns the titles of the toasts on screen."""
    def run():
        monkeypatch.setattr(app, "files", Files())
        monkeypatch.setattr(app, "settings_store", settings.Store())
        monkeypatch.setattr(app, "whats_new", whats_new.install(
            app, source=main.SOURCE_METAINFO))
        app.activate()
        iterate()
        app.activate()
        iterate()
        window = app.props.active_window
        toasts = [t for t in labels(window) if t.startswith("Updated to ")]
        window.close()
        iterate()
        return toasts
    return run


def test_one_toast_after_an_update_and_none_on_the_next_start(app, start):
    state = app_dir("data", APP_ID) / "whats-new.json"
    assert start() == []  # a fresh install
    kept = json.loads(state.read_text())
    newest = app.whats_new.releases[0]
    assert kept["account"]["version"] == newest.version
    kept["account"]["version"] = "0.0.1"
    state.write_text(json.dumps(kept))
    assert start() == [f"Updated to {newest.name}"]
    assert app.whats_new.shown()[-1].version == "0.1.0"  # every missed one
    assert start() == []


def test_the_action_works_and_about_has_the_newest_notes(app, monkeypatch):
    assert app.lookup_action("whats-new").get_enabled()
    shown = []
    monkeypatch.setattr(Adw.AboutDialog, "present", lambda self, *_: shown.append(self))
    app.activate_action("about", None)
    iterate()
    assert shown[0].get_release_notes_version() == VERSION
    assert shown[0].get_release_notes()


def test_a_demo_run_has_app_data_of_its_own(monkeypatch, tmp_path):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    before = app_dir("data", APP_ID)
    main.demo_files()
    assert app_dir("data", APP_ID) != before
    assert not (app_dir("data", APP_ID) / "whats-new.json").exists()

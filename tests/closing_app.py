"""Day Planner in a process of its own for tests/test_send_while_closing_ui.py:
it reads and imports the sync folder, changes a task, sends (or replaces the
folder's data) slowly and is closed or quit meanwhile, as a user would. The
process ends when the application does.

Usage: closing_app.py FOLDER send|replace|crash|stuck|open close|quit|quit-dialog|reopen"""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.append(str(Path(__file__).resolve().parents[2] / "phosh-toolkit" / "lib"))

from pensum.main import Application  # noqa: E402  (requires the GI versions)
from gi.repository import Adw, Gio, GLib  # noqa: E402

from pensum.store import tasks  # noqa: E402
from pensum.sync import replace, writer  # noqa: E402
from pensum.window import Window  # noqa: E402

SLOW_SECONDS = 1.5
folder, how, way = sys.argv[1:]
toast = Window.toast


def say(**what):
    print(json.dumps(what), flush=True)


def spy(self, message, button=None):
    say(toast=message)
    return toast(self, message, button)


Window.toast = spy


def slow(module, name):
    """The folder is written, but its answer takes a while."""
    call = getattr(module, name)

    def answer(*args, **kwargs):
        result = call(*args, **kwargs)
        if os.environ.get("CLOSING_APP_CONFLICT"):
            task_id = next(iter(result.data["task"]["entities"]))
            result.dropped = [(task_id, {"title": "Mine"})]
        time.sleep(SLOW_SECONDS)
        if how == "crash":
            raise RuntimeError("made up")
        if how == "stuck":
            time.sleep(60)
        return result
    setattr(module, name, answer)


def use(app):
    window = app.reminders.window()
    if how == "open":
        app.activate_action("quit", None)
        return
    window.settings.sync_kind = "local"
    window.settings.sync_local_path = folder
    window.settings.remind_when_closed = False
    window.save_settings()
    window.show_sync()
    page = window.nav.get_visible_page()
    page.read(wait=True)
    page.import_now()   # leads back to the start
    GLib.timeout_add(100, write, window, page)


def write(window, read_page):
    if read_page.get_parent() is not None:
        return GLib.SOURCE_CONTINUE     # still sliding out
    window.show_sync()
    page = window.nav.get_visible_page()
    task_id = next(t["id"] for t in window.ds.tasks.values() if not t.get("isDone"))
    tasks.update(window.ds, task_id, title="Sent while closing")
    say(task=task_id, version=window.settings.sync_seen_version,
        key=window.settings.sync_seen_source)
    if how == "replace":
        from pensum.ui import sync_replace
        slow(replace, "replace")
        sync_replace.run(page)
    else:
        slow(writer, "send")
        page.send()
    GLib.timeout_add(300, leave, window.get_application())
    return GLib.SOURCE_REMOVE


def leave(app):
    window = app.reminders.window()
    if way == "quit-dialog":
        Adw.AlertDialog(heading="Open").present(window)
    if way == "close":
        window.close()
    else:
        app.activate_action("quit", None)
    say(left=time.monotonic())
    if way == "reopen":
        GLib.timeout_add(300, reopen, app)
    return GLib.SOURCE_REMOVE


def reopen(app):
    """Opened again before the answer came: the quit no longer counts."""
    app.activate()
    say(windows=len(app.get_windows()))
    GLib.timeout_add(int(SLOW_SECONDS * 1000) + 700, still_open, app)
    return GLib.SOURCE_REMOVE


def still_open(app):
    say(open_after_answer=app.reminders.window() is not None)
    app.quit()
    return GLib.SOURCE_REMOVE


app = Application()
app.set_flags(Gio.ApplicationFlags.NON_UNIQUE)
if limit := os.environ.get("CLOSING_APP_LIMIT"):
    from pensum import under_way
    under_way.LIMIT_SECONDS = int(limit)
started = []


def failed(*error):
    """A mistake in a callback here would leave the application running."""
    sys.__excepthook__(*error)
    sys.stderr.flush()
    os._exit(3)


def on_window(app, _window):
    if not started:
        started.append(True)
        GLib.timeout_add(500, lambda: use(app))


sys.excepthook = failed
app.connect("window-added", on_window)
status = app.run([])
say(ended=time.monotonic())
sys.exit(status)

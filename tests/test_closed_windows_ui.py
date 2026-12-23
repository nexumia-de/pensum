"""Closed windows are freed while Day Planner runs on for its reminders
(#186, docs/closed-pages.md), and what is answered after the close reaches
the current data: the file, or the window opened since. Windows are opened
as the application does. What this does not show: the memory of a phone,
the GTK of the GNOME runtime and the portals' file choosers, which are
replaced here. Needs a display; the journey tests also need the engine."""
import os
import shutil
import threading

import pytest

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    pytest.skip("needs a display", allow_module_level=True)

from gi.repository import Gio, GLib, Gtk  # noqa: E402
from pensum import demo, settings  # noqa: E402
from pensum.store import tasks  # noqa: E402
from pensum.store.dataset import Context  # noqa: E402
from pensum.store.files import Files  # noqa: E402
from conftest import FIXTURES  # noqa: E402
from journey_support import needs_engine  # noqa: E402
from test_closed_pages_ui import (complaints, fill, left, parent, parts,  # noqa: E402
                                  run_until, wait)


@pytest.fixture
def run(app, tmp_path, monkeypatch):
    """The application on a demo dataset of its own; `run()` opens its
    window. It stays alive without one."""
    monkeypatch.setattr(app, "files", Files(tmp_path / "data"))
    monkeypatch.setattr(app, "settings_store", settings.Store(tmp_path / "settings.json"))
    monkeypatch.setattr(app.reminders, "_day", None)
    for name in ("send_notification", "withdraw_notification"):
        monkeypatch.setattr(type(app), name, lambda self, *_: None, raising=False)
    ds = demo.create()
    fill(ds)
    app.files.save(ds)

    def open_window():
        app.activate()
        window = app.reminders.window()
        if window.journeys.available:
            window.journeys.refresh_now()
        wait(0.4)
        return window
    yield open_window


def close(window):
    """As the user does; weak references to the window and what was in it,
    also to the list or the Valley when the other one is shown. The caller
    must not keep the window."""
    refs = [window.weak_ref()] + parts(window)
    for page in (window.list_page, window.journey_page):
        if page is not None:
            refs += parts(page)
    window.close()
    run_until(lambda: window.closed and not window.get_realized())
    return refs


# --- nothing stays --------------------------------------------------------

def today(window):
    window.show_list(Context.today())


def project(window):
    window.show_list(Context("project", "demo-garden"))


def valley(window):
    window.show_journey()


def list_over_valley(window):
    window.show_journey()
    window.show_list(Context.today())


def journey(window):
    window.show_run()


def task(window):
    window.show_task(parent(window.ds))


def sync_folder(window):
    window.show_sync()


def narrow(window):
    """The phone: the lists and the list are one above the other."""
    window.set_default_size(360, 720)
    wait(0.3)
    assert window.split.get_collapsed()
    window.show_lists()


def undo(window):
    window.show_list(Context.today())
    task_id = window.list_page.rows[0].task_id
    window.undoable("Deleted", lambda: tasks.delete(window.ds, task_id))


def focus_session(window):
    window.show_focus(parent(window.ds))
    window.nav.get_visible_page().button.emit("clicked")
    assert window.timer.task_id


USES = [today, project, pytest.param(valley, marks=needs_engine),
        pytest.param(list_over_valley, marks=needs_engine),
        pytest.param(journey, marks=needs_engine), task, sync_folder, narrow, undo,
        focus_session]


@pytest.mark.parametrize("use", USES, ids=lambda use: use.__name__)
def test_closed_windows_are_freed(run, use, capfd):
    refs = []
    for _ in range(2):
        window = run()
        use(window)
        wait(0.4)
        refs += close(window)
        del window
    assert not left(refs)
    assert not complaints(capfd)


def test_a_window_closed_at_once_is_freed(app, run, capfd):
    app.activate()
    refs = close(app.reminders.window())
    assert not left(refs)
    assert not complaints(capfd)


@pytest.mark.parametrize("to_lists", [True, False], ids=["to the lists", "to a list"])
def test_the_split_view_outlives_libadwaitas_callback(run, capfd, to_lists):
    """On the phone, closed right after switching between the lists and a
    list (#190): libadwaita's idle callback writes into the split view
    without a reference to it. An idle source added right after that one
    runs right after it. The write itself shows only in valgrind or as a
    crash later on."""
    window = run()
    narrow(window)
    if to_lists:
        today(window)
    wait(0.4)
    assert window.split.get_show_content() == to_lists
    events = []
    window.split.weak_ref(lambda: events.append("freed"))
    window.show_lists() if to_lists else today(window)
    GLib.idle_add(lambda: events.append("callback"), priority=GLib.PRIORITY_DEFAULT_IDLE)
    window.close()
    del window
    run_until(lambda: len(events) == 2)
    assert events == ["callback", "freed"]
    assert not complaints(capfd)


# --- what is saved --------------------------------------------------------

def test_notes_typed_right_before_closing_are_saved(app, run):
    window = run()
    task(window)
    wait(0.4)
    task_id, box = parent(window.ds), window.nav.get_visible_page().notes
    box.set_editing(True)
    box.text.get_buffer().set_text("Typed last")
    refs = close(window)
    del window, box
    assert app.files.load().tasks[task_id]["notes"] == "Typed last"
    assert not left(refs)


def test_a_change_of_a_closed_window(app, run):
    """What a click right before closing still had to do is saved; once the
    file is the reminder watcher's, the old data does not replace it."""
    window = run()
    window.close()
    first = tasks.add_task(window.ds, "Dropped while closing", Context.today())["id"]
    window.changed()
    assert first in app.files.load().tasks
    wait(0.3)
    app.reminders.change(lambda ds: tasks.set_done(ds, first, True))
    second = tasks.add_task(window.ds, "Too late", Context.today())["id"]
    window.changed()
    wait(1)
    stored = app.files.load()
    assert stored.tasks[first]["isDone"] and second not in stored.tasks


def test_take_a_break_after_closing_stops_the_stored_task(app, run, capfd):
    window = run()
    window.timer.toggle(parent(window.ds))
    refs = close(window)
    del window
    assert not left(refs)
    assert app.files.load().current_task_id()   # the next start goes on with it
    app.activate_action("snooze-break", None)
    app.activate_action("take-a-break", None)
    run_until(lambda: app.files.load().current_task_id() is None)
    assert not complaints(capfd)


@needs_engine
def test_a_pause_right_before_closing_is_recorded(app, run, capfd):
    """Seen only by comparing with the look before, so the next window
    would not notice it."""
    from pensum.game import records, stages
    window = run()
    rule = stages.bound_rule(window.ds, window.journeys.view)
    assert rule and not rule.get("isPaused")
    rule["isPaused"] = True
    window.changed()
    refs = close(window)
    del window, rule
    found = [r for key, r in records.load(app.files.load()).items()
             if key.startswith("pause:")]
    assert any(r.get("action") == "pause" for r in found)
    assert not left(refs)
    assert not complaints(capfd)


@needs_engine
def test_an_evaluation_that_ends_after_closing_is_dropped(run, monkeypatch, capfd):
    from pensum.game import engine
    window = run()
    answer, evaluate = threading.Event(), engine.evaluate_and_diff

    def slow(*args, **kwargs):
        assert answer.wait(20)
        return evaluate(*args, **kwargs)
    monkeypatch.setattr(engine, "evaluate_and_diff", slow)
    window.changed()
    run_until(lambda: window.journeys._running)
    refs = close(window)
    del window
    answer.set()
    assert not left(refs)
    assert not complaints(capfd)


# --- the sync folder ------------------------------------------------------

@pytest.fixture
def synced(run, tmp_path):
    """A window's sync page after it imported a folder on this device."""
    shutil.copytree(FIXTURES / "sync", tmp_path / "sync")
    window = run()
    window.settings.sync_kind = "local"
    window.settings.sync_local_path = str(tmp_path / "sync")
    window.show_sync()
    page = window.nav.get_visible_page()
    page.read(wait=True)
    page.import_now()
    run_until(lambda: page.get_parent() is None)
    window.show_sync()
    wait(0.4)
    return window


def slowly(monkeypatch, module, name):
    """`module.name` answers once the returned event is set."""
    answer, call = threading.Event(), getattr(module, name)

    def slow(*args, **kwargs):
        assert answer.wait(20)
        return call(*args, **kwargs)
    monkeypatch.setattr(module, name, slow)
    return answer


@pytest.mark.parametrize("opened_again", [False, True], ids=["no window", "another window"])
@pytest.mark.parametrize("how", ["send", "replace"])
def test_the_folder_answers_after_the_window_was_closed(
        app, run, synced, monkeypatch, capfd, how, opened_again):
    """The answer goes to the current data, which has changed since, and the
    base for the next send is what the folder holds now."""
    window = synced
    from pensum.sync import base, replace, writer
    from pensum.ui import sync_replace
    answer = slowly(monkeypatch, *((writer, "send") if how == "send" else (replace, "replace")))
    version, key = window.settings.sync_seen_version, window.settings.sync_seen_source
    new = version + 1 if how == "send" else 1   # a replacement counts from 1
    assert version != new
    sent = next(t["id"] for t in window.ds.tasks.values() if not t.get("isDone"))
    tasks.update(window.ds, sent, title="Sent while closing")
    page = window.nav.get_visible_page()
    page.send() if how == "send" else sync_replace.run(page)
    refs = close(window)
    del page    # the fixture keeps the window: only the page's end is checked
    wait(0.3)
    if opened_again:
        again = run()
        later = tasks.add_task(again.ds, "Added meanwhile", Context.today())["id"]
        again.changed()
    else:
        added = {}
        app.reminders.change(lambda ds: added.update(
            tasks.add_task(ds, "Added meanwhile", Context.today())))
        later = added["id"]
    answer.set()
    run_until(lambda: base.load(app.files, key).sync_version == new)
    wait(0.2)
    stored = app.files.load()
    assert stored.tasks[sent]["title"] == "Sent while closing"
    assert later in stored.tasks
    saved = app.settings_store.load()
    assert saved.sync_seen_version == new and saved.sync_sent_at
    if opened_again:
        assert later in again.ds.tasks
        assert again.settings.sync_seen_version == new
    run_until(lambda: not any(getattr(r(), "waiting", False) for r in refs))
    assert not complaints(capfd)


def test_a_send_that_was_blocked_after_closing_asks_nobody(app, synced, monkeypatch, capfd):
    from pensum.sync import writer

    def blocked(*_args, **_kwargs):
        raise writer.Blocked("Not one by one", ["a new tag"])
    monkeypatch.setattr(writer, "send", blocked)
    answer = slowly(monkeypatch, writer, "send")
    page = synced.nav.get_visible_page()
    page.send()
    close(synced)
    answer.set()
    run_until(lambda: not page.busy)
    assert page.replace_dialog is None and not page.waiting
    assert not complaints(capfd)


def test_a_conflict_found_after_closing_is_told_by_the_next_window(
        app, run, synced, monkeypatch, capfd):
    """The folder's version is taken, as always; without a window nobody
    would learn that the own edit is gone, nor could take it back."""
    from pensum.sync import base, writer
    window = synced
    sent = next(t["id"] for t in window.ds.tasks.values() if not t.get("isDone"))
    call, theirs = writer.send, window.ds.tasks[sent]["title"]

    def conflict(*args, **kwargs):
        result = call(*args, **kwargs)
        result.data["task"]["entities"][sent]["title"] = theirs
        result.dropped = [(sent, {"title": "Mine"})]
        return result
    monkeypatch.setattr(writer, "send", conflict)
    answer = slowly(monkeypatch, writer, "send")
    version, key = window.settings.sync_seen_version, window.settings.sync_seen_source
    tasks.update(window.ds, sent, title="Mine")
    window.nav.get_visible_page().send()
    close(window)
    wait(0.3)
    answer.set()
    run_until(lambda: base.load(app.files, key).sync_version == version + 1)
    assert app.files.load().tasks[sent]["title"] == theirs

    shown, toast = [], type(window).toast

    def spy(self, message, button=None):
        shown.append((message, button))
        return toast(self, message, button)
    monkeypatch.setattr(type(window), "toast", spy)
    again = run()
    message, button = shown[0]
    assert message == "1 conflict not sent"
    button[1]()     # Undo
    assert again.ds.tasks[sent]["title"] == "Mine"
    assert app.files.load().tasks[sent]["title"] == "Mine"
    app.activate()
    assert len(shown) == 1      # told once
    assert not complaints(capfd)


# --- file choosers --------------------------------------------------------

@pytest.fixture
def chooser(monkeypatch, tmp_path):
    """The file choosers of the portal: `chooser(path)` answers the last."""
    waiting = []

    class Dialog:
        def __init__(self, **_kwargs):
            pass

        def _ask(self, _window, _cancellable, chosen):
            waiting.append((self, chosen))
        open = save = select_folder = _ask

        def _finish(self, path):
            return Gio.File.new_for_path(str(path))
        open_finish = save_finish = select_folder_finish = _finish
    monkeypatch.setattr(Gtk, "FileDialog", Dialog)

    def answer(path):
        dialog, chosen = waiting.pop()
        chosen(dialog, path)
    return answer


def test_files_chosen_after_closing(app, run, chooser, tmp_path, sp_backup, capfd):
    """An export has the data of now, the sync folder is remembered, and an
    import, which has to ask first, does nothing."""
    from pensum.ui import backup_actions, sync_source
    from pensum.ui.sync_page import SyncPage
    window = run()
    window.nav.push(SyncPage(window))
    page = window.nav.get_visible_page()
    before = set(window.ds.tasks)

    def late(ask, path):
        ask()
        waiting.append(path)
    waiting = []
    late(lambda: backup_actions.import_backup(window), sp_backup)
    late(lambda: backup_actions.export_backup(window), tmp_path / "export.json")
    late(lambda: sync_source.choose_folder(page), tmp_path)
    refs = close(window)
    del window, page
    added = {}
    app.reminders.change(lambda ds: added.update(
        tasks.add_task(ds, "Added meanwhile", Context.today())))
    while waiting:
        chooser(waiting.pop())
    assert app.settings_store.load().sync_local_path == str(tmp_path)
    exported = Files().read_import(tmp_path / "export.json")
    assert added["id"] in exported.tasks
    assert before <= set(app.files.load().tasks)
    assert not left(refs)
    assert not complaints(capfd)


def test_reminders_go_on_after_closing(app, run):
    """The watcher works on the file, not on the freed window's data."""
    window = run()
    task_id = parent(window.ds)
    refs = close(window)
    del window
    assert not left(refs)
    assert app.reminders.window() is None
    app.activate_action("reminder-done", GLib.Variant("s", task_id))
    run_until(lambda: app.files.load().tasks[task_id].get("isDone"))

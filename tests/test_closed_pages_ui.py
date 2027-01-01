"""Closed pages and dialogs are freed (#176, docs/closed-pages.md): each
kind is opened over demo data, closed as the user does, and then nothing
may hold it; closing writes nothing into the dataset. What this does not
show: the memory of a phone. Needs a display; the journey pages also need
the engine."""
import copy
import gc
import importlib
import os
import shutil
import threading
import time
from collections import Counter

import pytest

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    pytest.skip("needs a display", allow_module_level=True)

from gi.repository import Adw, GLib, Gtk  # noqa: E402
from pensum import demo, settings  # noqa: E402
from pensum.game import content  # noqa: E402
from pensum.store import attachments, notes, planning, reminders, tasks  # noqa: E402
from pensum.store.dataset import Context  # noqa: E402
from pensum.store.files import Files  # noqa: E402
from conftest import FIXTURES  # noqa: E402
from journey_support import needs_engine  # noqa: E402

TIMES = 2  # the second time also shows what a first one left behind


def run_until(condition, seconds=5):
    """Run the main loop until `condition()`, which must come true."""
    end = time.monotonic() + seconds
    context = GLib.MainContext.default()
    while not condition():
        assert time.monotonic() < end, "waited in vain"
        if not context.iteration(False):
            time.sleep(0.002)


def wait(seconds):
    end = time.monotonic() + seconds
    run_until(lambda: time.monotonic() > end, seconds + 5)


def inside(widget):
    """`widget` and all widgets in it."""
    found = [widget]
    for parent in found:        # grows
        child = parent.get_first_child()
        while child is not None:
            found.append(child)
            child = child.get_next_sibling()
    return found


def parts(widget):
    """Weak references to `widget` and those in it that hold Python data
    (a task's row, the notes). To the widgets, not their Python objects:
    those may go while the widget is still there (#214)."""
    return [w.weak_ref() for w in inside(widget) if vars(w) or w is widget]


def left(refs):
    """The types of what is still there after a while."""
    end = time.monotonic() + 5
    while any(r() is not None for r in refs) and time.monotonic() < end:
        wait(0.05)
        gc.collect()
    return Counter(type(r()).__name__ for r in refs if r() is not None)


@pytest.fixture
def window(app, tmp_path, request, monkeypatch):
    """A window on the demo's tasks; a test's parameter names the state of
    the demo's journey (pensum.demo_journey)."""
    from pensum.window import Window
    if getattr(request, "param", None):
        monkeypatch.setenv("PENSUM_DEMO_JOURNEY", request.param)
    files = Files(tmp_path / "data")
    ds = demo.create()
    fill(ds)
    files.save(ds)
    window = Window(app, files, settings.Store(tmp_path / "settings.json"))
    window.present()
    if window.journeys.available:
        window.journeys.refresh_now()
    window.show_list(Context.today())
    wait(0.4)
    yield window
    window.close()


def fill(ds):
    """Give the task PARENT everything a task's page shows: planned with a
    time and a reminder, a priority, notes with a checkbox, a link,
    subtasks and a rule; and the project a note."""
    task_id = parent(ds)
    planning.schedule_time(ds, task_id, ds.today(), 23, 30)
    reminders.set_option(ds, task_id, reminders.OPTIONS[2][0])
    tasks.set_priority(ds, task_id, 2)
    tasks.update(ds, task_id, notes="# Plan\n- [ ] one\n- [x] two")
    attachments.add(ds, task_id, "https://example.org/")
    note = notes.add(ds, "demo-garden")
    notes.set_content(ds, note["id"], "Seeds\nsow in March")


def parent(ds):
    return next(t["id"] for t in ds.tasks.values() if t.get("subTaskIds"))


# --- the pages ------------------------------------------------------------

def push(module, name, *args):
    """A function that pushes the page `name` of pensum.ui.`module`."""
    def open_page(window):
        page = getattr(importlib.import_module(f"pensum.ui.{module}"), name)
        window.nav.push(page(window, *args))
    open_page.__name__ = name
    return open_page


def task(window):
    window.show_task(parent(window.ds))


def focus(window):
    window.show_focus(parent(window.ds))


def repeat(window):
    task(window)
    window.nav.get_visible_page()._on_repeat()


def note(window):
    push("notes_page", "NotePage", window.ds.data["note"]["ids"][0])(window)


def worklog(window):
    push("worklog_page", "WorklogPage", Context("project", "demo-garden"))(window)


PAGES = [task, focus, repeat, note, worklog, push("notes_page", "NotesPage", "demo-garden"),
         push("planner_page", "PlannerPage"), push("search_page", "SearchPage"),
         push("archived_page", "ArchivedPage"), push("summary_page", "SummaryPage"),
         push("sync_page", "SyncPage")]


def quick_preview(window):
    push("journey.quick_page", "QuickPage")(window)
    page = window.nav.get_visible_page()
    page.action.set_text("read two pages")
    page.anchor.set_text("brushing my teeth")
    page.name.set_text("Reading")
    page._preview()
    assert type(window.nav.get_visible_page()).__name__ == "QuickPreviewPage"


def start(window):
    journey = content.builtin()[0]["id"]
    push("journey.start_page", "StartPage", journey)(window)


def finished(window):
    journey = window.journeys.current()[1]
    push("journey.continue_page", "FinishedPage", journey)(window)


def moment(window):
    push("journey.moment_page", "MomentPage", print)(window)


def motivates(window):
    window.show_run()
    window.nav.get_visible_page().show_motivates()


def place(window):
    window.show_place("desk")


def change_moment(window):
    window.show_change_moment("desk")


JOURNEY_PAGES = [
    place, change_moment, start, quick_preview, finished, moment, motivates,
    push("journey.run_page", "RunPage"), push("journey.choose_page", "ChoosePage"),
    push("journey.setup_page", "SetupPage"), push("journey.station_page", "StationPage", 1),
    push("journey.stations_page", "StationsPage"), push("journey.build_page", "BuildPage"),
    push("journey.plan_check", "PlanCheckPage"), push("journey.checkin_page", "CheckinPage"),
    push("journey.shelf_page", "ShelfPage")]
# The pages of one state of the journey: (state, page).
STATES = [("met", push("journey.continue_page", "ContinuePage")),
          ("come-back", push("journey.smaller_page", "SmallerPage")),
          ("graduate", push("journey.graduate_page", "GraduatePage", "walk")),
          ("graduated", push("journey.still_page", "StillPage", "walk")),
          ("graduated", push("journey.shelf_page", "ShelfPage"))]


def data(window):
    return copy.deepcopy(window.ds.data)


def check_pages(window, open_page, capfd):
    """Open and close the page TIMES times: nothing of it is left, no
    handler failed and the dataset is as before."""
    refs, before = [], data(window)
    for _ in range(TIMES):
        open_page(window)
        wait(0.3)
        pages = list(window.nav.get_navigation_stack())
        assert len(pages) > 1
        for page in pages[1:]:
            refs += parts(page)
        top = pages[-1]
        window.nav.pop_to_page(window.main_page)
        # Its tag is taken until it has slid out.
        run_until(lambda: top.get_parent() is None)
        del page, pages, top
    assert len(refs) >= TIMES
    assert not left(refs)
    if window.journeys.available:
        window.journeys.refresh_now()   # what still listens would fail now
    assert data(window) == before
    assert not complaints(capfd)


def complaints(capfd):
    """What Python or GTK said about a failed handler."""
    return [line for line in capfd.readouterr().err.splitlines()
            if "Traceback" in line or "CRITICAL" in line]


def name_of(value):
    return value if isinstance(value, str) else value.__name__


@pytest.mark.parametrize("open_page", PAGES, ids=name_of)
def test_a_closed_page_is_freed(window, open_page, capfd):
    check_pages(window, open_page, capfd)


@needs_engine
@pytest.mark.parametrize("open_page", JOURNEY_PAGES, ids=name_of)
def test_a_closed_journey_page_is_freed(window, open_page, capfd):
    check_pages(window, open_page, capfd)


@needs_engine
@pytest.mark.parametrize("window, open_page", STATES, ids=name_of, indirect=["window"])
def test_a_closed_page_of_a_journeys_state_is_freed(window, open_page, capfd):
    check_pages(window, open_page, capfd)


# --- the dialogs ----------------------------------------------------------

def preferences(window):
    from pensum.preferences import PreferencesDialog
    return PreferencesDialog(window)


def time_spent(window):
    from pensum.ui.time_dialog import TimeDialog
    return TimeDialog(window, parent(window.ds))


def tags(window):
    from pensum.ui.tags_dialog import TagsDialog
    return TagsDialog(window, parent(window.ds))


def time_picker(window):
    from pensum.ui.time_picker import TimePicker
    return TimePicker(8, 30, print)


def name(window):
    from pensum.ui.dialogs import name_dialog
    return name_dialog(window, "Rename", "Old", "Rename", print)


def confirm(window):
    from pensum.ui.dialogs import confirm_dialog
    return confirm_dialog(window, "Delete?", "Gone", "Delete", print)


DIALOGS = [preferences, time_spent, tags, time_picker, name, confirm]


@pytest.mark.parametrize("make", DIALOGS, ids=name_of)
def test_a_closed_dialog_is_freed(window, make, capfd):
    refs, before = [], data(window)
    for _ in range(TIMES):
        dialog = make(window)
        if dialog.get_parent() is None:
            dialog.present(window)
        # libadwaita 1.5 forgets a close() that comes while it opens.
        wait(0.4)
        refs += parts(dialog)
        dialog.close()
        run_until(lambda: dialog.get_parent() is None)
        del dialog
    assert not left(refs)
    assert data(window) == before
    assert not complaints(capfd)


# --- what comes after a page was closed -----------------------------------

@pytest.mark.parametrize("open_page", [
    task, push("search_page", "SearchPage"), push("sync_page", "SyncPage"),
    push("planner_page", "PlannerPage")], ids=name_of)
def test_a_page_closed_while_it_opens_is_freed(window, open_page, capfd):
    refs = []
    for _ in range(TIMES):
        open_page(window)
        page = window.nav.get_visible_page()
        refs += parts(page)
        window.nav.pop_to_page(window.main_page)
        run_until(lambda: page.get_parent() is None)
        del page
    assert not left(refs)
    assert not complaints(capfd)


def test_notes_typed_right_before_going_back_are_kept(window):
    window.show_task(parent(window.ds))
    page = window.nav.get_visible_page()
    wait(0.4)
    page.notes.set_editing(True)
    page.notes.text.get_buffer().set_text("Typed last")
    refs = parts(page)
    del page
    window.nav.pop()
    assert not left(refs)
    assert window.ds.task(parent(window.ds))["notes"] == "Typed last"


def test_a_running_focus_session_ends_its_clock_with_the_page(window, capfd):
    focus(window)
    page = window.nav.get_visible_page()
    wait(0.4)
    page.button.emit("clicked")
    assert page.session is not None
    refs = parts(page)
    del page
    window.nav.pop()
    assert not left(refs)
    wait(1.2)
    assert not complaints(capfd)
    window.timer.stop()


@pytest.fixture
def sync(window, tmp_path):
    """The sync page after it imported a folder on this device."""
    shutil.copytree(FIXTURES / "sync", tmp_path / "sync")
    window.settings.sync_kind = "local"
    window.settings.sync_local_path = str(tmp_path / "sync")
    window.show_sync()
    page = window.nav.get_visible_page()
    page.read(wait=True)
    page.import_now()               # leads back to the start
    run_until(lambda: page.get_parent() is None)
    window.show_sync()
    wait(0.4)
    return window.nav.get_visible_page().weak_ref()


def test_a_send_answered_after_going_back_is_kept(window, sync, tmp_path, monkeypatch, capfd):
    """The answer replaces the data and notes what the folder holds now;
    without the page's part of it the next send would start from an old
    base. The page is kept until then and freed after it."""
    from pensum.sync import base, writer
    answer, send = threading.Event(), writer.send

    def slow(*args, **kwargs):
        assert answer.wait(20)
        return send(*args, **kwargs)
    monkeypatch.setattr(writer, "send", slow)
    version, key = window.settings.sync_seen_version, window.settings.sync_seen_source
    edited = next(t for t in window.ds.tasks.values() if not t.get("isDone"))
    tasks.update(window.ds, edited["id"], title="Sent while going back")
    sync().send()
    window.nav.pop()
    wait(1)
    assert sync() is not None and sync().waiting
    answer.set()
    run_until(lambda: window.settings.sync_seen_version == version + 1)
    assert base.load(window.files, key).sync_version == version + 1
    assert not left([sync])
    assert not complaints(capfd)


def test_a_question_of_the_sync_page_is_answered_after_the_page_went(window, sync, capfd):
    """A reminder's notification may take the page away under the dialog;
    Replace then still imports what was read."""
    sync().read(wait=True)
    sync()._on_import()
    wait(0.4)
    window.nav.pop_to_page(window.main_page)
    wait(1)
    assert sync() is not None and sync().waiting
    added = tasks.add_task(window.ds, "Not in the folder", Context.today())
    sync().import_dialog.emit("response", "delete")
    assert added["id"] not in window.ds.tasks
    sync().import_dialog.force_close()
    assert not left([sync])
    assert not complaints(capfd)


def test_repositories_found_after_going_back_are_dropped(window, capfd):
    from pensum.ui import sync_github_setup
    window.show_sync()
    page = window.nav.get_visible_page()
    wait(0.4)
    window.nav.pop()
    run_until(lambda: getattr(page, "_closed", False))
    sync_github_setup._found(page, [("me/sp-sync", True, True)])
    assert window.get_visible_dialog() is None
    assert not complaints(capfd)


# --- the rows of the lists -------------------------------------------------

def test_rows_shown_before_are_freed(window):
    """Every change builds the rows of the list anew, sections included."""
    from pensum.store import sections
    context = Context("project", "demo-garden")
    sections.add(window.ds, context, "Later")
    window.show_list(context)
    refs = []
    for _ in range(TIMES):
        page = window.list_page
        for row in page.rows + page.section_groups:
            refs += parts(row)
        del row, page
        window.changed()
    assert len(refs) > 2 * TIMES
    assert not left(refs)


def menu_entry(menu, text):
    return next(w for w in inside(menu) if w.find_property("text") is not None
                and w.get_property("text") == text)


def test_a_menu_may_take_its_own_row_away(window, capfd):
    """Move Down builds the list anew while its menu closes; a crash ends
    the test run."""
    window.show_list(Context("project", "demo-garden"))
    row = window.list_page.rows[0]
    moved, refs = row.task_id, parts(row)
    row.show_menu()
    wait(0.4)
    menu_entry(row.popover, "Move Down").emit("clicked")
    del row
    wait(0.4)
    assert window.list_page.rows[1].task_id == moved
    assert not left(refs)
    assert not complaints(capfd)


def test_a_row_may_go_while_its_menu_is_open(window, capfd):
    """A sync or the timer fills the list anew."""
    window.show_list(Context("project", "demo-garden"))
    row = window.list_page.rows[0]
    refs = parts(row)
    row.show_menu()
    wait(0.4)
    del row
    window.changed()
    assert not left(refs)
    assert not complaints(capfd)


def test_the_menu_opens_again_after_it_closed(window):
    window.show_list(Context("project", "demo-garden"))
    row = window.list_page.rows[0]
    for _ in range(2):
        row.show_menu()
        wait(0.4)
        assert row.popover.get_visible()
        row.popover.popdown()
        wait(0.4)
        assert row.popover.get_parent() is None

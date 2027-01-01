"""The add field (#122): a task that lands in another day or list says
where it went, one the list shows comes into view, and the short syntax
shows while the empty field has the focus. Needs a display."""
import os
import time

import pytest

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    pytest.skip("needs a display", allow_module_level=True)

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import GLib  # noqa: E402

from journey_support import wait_for  # noqa: E402
from pensum import demo, settings  # noqa: E402
from pensum.store import backup, dates, tasks, validate  # noqa: E402
from pensum.store.dataset import Context  # noqa: E402
from pensum.store.files import Files  # noqa: E402
from pensum.ui import quick_add  # noqa: E402


def frames(seconds=0.5):
    """Run the main loop with its frame clock (scrolling and focus wait
    for the next frame)."""
    end = time.monotonic() + seconds
    ctx = GLib.MainContext.default()
    while time.monotonic() < end:
        ctx.iteration(False)


@pytest.fixture
def window(app, tmp_path):
    from pensum.window import Window
    files = Files(tmp_path / "data")
    files.save(demo.create())
    shown = Window(app, files, settings.Store(tmp_path / "settings.json"))
    shown.present()
    frames(0.2)
    yield shown
    shown.close()


def add(window, text):
    page = window.list_page
    page.entry.set_text(text)
    page.add_bar._on_add(page.entry)
    frames(0.3)
    return page.add_bar.toast


def added(window, title):
    return next(t for t in window.ds.tasks.values() if t.get("title") == title)


def test_a_task_for_tomorrow_says_where_it_went(window):
    window.show_list(Context.today())
    toast = add(window, "Call mum 15m #calls @tomorrow")
    task = added(window, "Call mum")
    assert task["id"] not in [r.task_id for r in window.list_page.rows]
    assert toast.get_title() == "Added to Tomorrow"
    assert toast.get_button_label() == "Show"
    assert window.list_page.entry.get_text() == ""
    toast.emit("button-clicked")
    frames(0.3)
    assert window.nav.get_visible_page().task_id == task["id"]
    window.flush()
    assert validate.problems(backup.read(window.files.path)) == []


def test_a_new_add_replaces_the_last_toast(window):
    """Quick adds in a row must not queue a toast each, shown long after."""
    window.show_list(Context.today())
    first = add(window, "Call mum @tomorrow")
    dismissed = []
    first.connect("dismissed", lambda *_: dismissed.append(True))
    second = add(window, "Call dad @tomorrow")
    assert dismissed == [True]
    assert second is not first
    add(window, "Water the plants")
    assert window.list_page.add_bar.toast is None


def test_a_task_for_a_later_day_names_the_day(window):
    from pensum.ui.planner_page import day_title
    window.show_list(Context.today())
    today = window.ds.today()
    toast = add(window, "Water the roses @" + dates.parse_day(
        dates.shift_day(today, 3)).strftime("%a").lower())
    assert toast.get_title() == "Added to " + day_title(dates.shift_day(today, 3), today)


def test_a_task_for_another_list_names_the_list(window):
    window.show_list(Context("project", "demo-garden"))
    toast = add(window, "Fix the menu +Website")
    task = added(window, "Fix the menu")
    assert task["projectId"] == "demo-website"
    title = window.ds.project_entities["demo-website"]["title"]
    assert toast.get_title() == f"Added to {title}"


def test_a_task_the_list_shows_comes_into_view(window):
    context = Context("project", "demo-garden")
    for number in range(30):
        tasks.add_task(window.ds, f"Bed {number}", context, top=False)
    window.show_list(context)
    window.changed()
    frames()
    page = window.list_page
    adjustment = page.scroller.get_vadjustment()
    wait_for(lambda: adjustment.get_upper() > adjustment.get_page_size() > 0)
    adjustment.set_value(adjustment.get_upper())
    frames(0.2)
    assert adjustment.get_value() > 0
    # A task for today in the garden list stays in it, at the top.
    assert add(window, "Sow the beans @today") is None
    frames()
    row = page.row_of(added(window, "Sow the beans")["id"])
    assert row is not None

    def in_view():
        found, bounds = row.compute_bounds(page.scroller)
        return found and 0 <= bounds.get_y() < page.scroller.get_height()
    wait_for(in_view)
    assert window.get_focus() is page.entry.get_delegate()


def test_the_syntax_shows_while_the_empty_field_has_the_focus(window):
    window.show_list(Context.today())
    page = window.list_page
    hint = page.add_bar.hint
    assert not hint.get_visible()
    page.entry.grab_focus()
    wait_for(hint.get_visible)
    assert hint.get_label() == "+project  #tag  30m  p1  @tomorrow  @14:30"
    page.entry.set_text("Call")
    assert not hint.get_visible()
    page.entry.set_text("")
    assert hint.get_visible()
    window.list_page.rows[0].grab_focus()
    wait_for(lambda: not hint.get_visible())


def test_the_hint_names_only_the_syntax_switched_on(window):
    window.ds.config["shortSyntax"] = {"isEnableProject": False, "isEnableDue": False}
    assert quick_add.hint(window.ds) == "#tag  30m  p1"

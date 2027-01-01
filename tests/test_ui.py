"""The pages through the real widgets: lists, adding and finishing tasks,
the task page with subtasks and timer, list menus and preferences. Needs
a display (scripts/check.sh runs pytest under xvfb-run)."""
import json
import os
import re
import time

import pytest

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    pytest.skip("needs a display", allow_module_level=True)

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402

from journey_support import needs_engine  # noqa: E402
from pensum import demo, settings  # noqa: E402
from pensum.store import backup, validate  # noqa: E402
from pensum.store.dataset import Context  # noqa: E402
from pensum.store.files import Files  # noqa: E402


def iterate(times=20):
    ctx = GLib.MainContext.default()
    for _ in range(times):
        while ctx.pending():
            ctx.iteration(False)


def _widgets(widget):
    """A widget and everything below it."""
    found = [widget]
    child = widget.get_first_child()
    while child:
        found += _widgets(child)
        child = child.get_next_sibling()
    return found


def new_window(app, tmp_path, ds=None):
    from pensum.window import Window
    files = Files(tmp_path / "data")
    if ds is not None:
        files.save(ds)
    window = Window(app, files, settings.Store(tmp_path / "settings.json"))
    window.present()
    iterate()
    return window


def test_add_finish_and_open_task(app, tmp_path):
    window = new_window(app, tmp_path)
    page = window.list_page
    assert page.context == Context.today()
    page.entry.set_text("Water the plants")
    page.add_bar._on_add(page.entry)
    iterate()
    assert [r.task.get("title") for r in page.rows] == ["Water the plants"]
    row = page.rows[0]
    row.check.set_active(True)
    iterate()
    assert window.ds.task(row.task_id)["isDone"]
    assert page.done_title.get_visible()

    window.show_task(row.task_id)
    iterate()
    task_page = window.nav.get_visible_page()
    task_page.sub_entry.set_text("Fetch the can")
    task_page._on_add_sub(task_page.sub_entry)
    iterate()
    assert len(window.ds.task(row.task_id)["subTaskIds"]) == 1
    task_page.estimate_row.set_text("1h 30m")
    task_page._on_estimate(task_page.estimate_row)
    window.flush()
    saved = backup.read(window.files.path)
    assert validate.problems(saved) == []
    assert row.task_id in saved["task"]["entities"]
    window.close()


def test_timer_books_time(app, tmp_path):
    window = new_window(app, tmp_path)
    from pensum.store import tasks
    task = tasks.add_task(window.ds, "Focus", Context.today())
    window.changed()
    iterate()
    window.timer.toggle(task["id"])
    assert window.tracker_bar.get_revealed()
    window.timer._since -= 120_000  # two minutes ago
    window.timer.stop()
    iterate()
    assert window.ds.task(task["id"])["timeSpent"] >= 120_000
    assert not window.tracker_bar.get_revealed()
    window.close()


def test_demo_lists_menus_and_preferences(app, tmp_path):
    window = new_window(app, tmp_path, demo.create())
    for context in [Context.today()] + [Context("project", p["id"])
                                        for p in window.ds.projects()] \
            + [Context("tag", t["id"]) for t in window.ds.tags()]:
        window.show_list(context)
        iterate()
        assert window.list_page.get_title() == window.ds.context_title(context)
    window.show_list(Context("project", "demo-garden"))
    assert len(window.list_page.rows) == 3
    window.show_list(Context("project", "missing"))
    assert window.list_page.context == Context.today()
    current = window.ds.current_task_id()
    window.show_task(current)
    iterate()
    assert window.nav.get_visible_page().task_id == current
    from pensum.preferences import PreferencesDialog
    dialog = PreferencesDialog(window)
    dialog.hour_row.set_value(4)
    assert window.ds.config["misc"]["startOfNextDayTime"] == "04:00"
    from pensum.ui.tags_dialog import TagsDialog
    TagsDialog(window, current).present(window)
    iterate()
    window.close()


def test_reorder_menu_and_archived_projects(app, tmp_path):
    window = new_window(app, tmp_path, demo.create())
    window.show_list(Context("project", "demo-garden"))
    iterate()
    first, second = (r.task_id for r in window.list_page.rows[:2])
    window.list_page.rows[1].activate_action("row.top", None)
    iterate()
    assert [r.task_id for r in window.list_page.rows[:2]] == [second, first]
    window.list_page.activate_action("list.archive", None)
    iterate()
    assert window.ds.project_entities["demo-garden"]["isArchived"]
    assert "demo-garden" not in [p["id"] for p in window.ds.projects()]
    window.show_archived()
    iterate()
    archived = window.nav.get_visible_page()
    assert archived.stack.get_visible_child_name() == "list"
    archived._on_unarchive(None, "demo-garden")
    iterate()
    assert not window.ds.project_entities["demo-garden"]["isArchived"]
    window.close()


def test_drag_rows_to_reorder(app, tmp_path):
    """A row dropped on another row of its list takes its place, in the
    list's own id list; rows of other lists refuse it."""
    from pensum.ui import row_drag
    window = new_window(app, tmp_path, demo.create())
    ds = window.ds
    window.show_list(Context("project", "demo-garden"))
    iterate()
    page = window.list_page
    project = ds.project_entities["demo-garden"]
    rows = [r for r in page.rows if r.get_parent() is page.open_list]
    ids = [r.task_id for r in rows]
    assert len(ids) >= 3 and project["taskIds"][:len(ids)] == ids
    for row in rows:
        kinds = {type(c) for c in row.observe_controllers()}
        assert {Gtk.DragSource, Gtk.DropTarget} <= kinds
    tasks_before = json.dumps(ds.data["task"], sort_keys=True)
    today_before = list(ds.tag_entities["TODAY"]["taskIds"])
    assert row_drag.can_drop(rows[0], rows[2]) and not row_drag.can_drop(rows[0], rows[0])
    assert row_drag.drop(rows[0], rows[2])
    iterate()
    moved = [ids[1], ids[2], ids[0]] + ids[3:]
    assert project["taskIds"][:len(ids)] == moved
    assert [r.task_id for r in page.rows if r.get_parent() is page.open_list] == moved
    assert json.dumps(ds.data["task"], sort_keys=True) == tasks_before
    assert ds.tag_entities["TODAY"]["taskIds"] == today_before
    assert validate.problems(ds.data) == []

    # Subtasks reorder on the task page, in the parent's subTaskIds.
    parent = next(t for t in ds.tasks.values() if len(t.get("subTaskIds", ())) >= 2)
    subs = list(parent["subTaskIds"])
    window.show_task(parent["id"])
    iterate()
    sub_rows = window.nav.get_visible_page().sub_rows
    assert row_drag.drop(sub_rows[-1], sub_rows[0])
    iterate()
    assert parent["subTaskIds"] == [subs[-1]] + subs[:-1]
    # A subtask is not dropped into the list behind the page.
    assert not row_drag.can_drop(window.nav.get_visible_page().sub_rows[0],
                                 page.rows[0])
    assert validate.problems(ds.data) == []
    window.close()


def test_reordering_keeps_a_long_list_where_it_is(app, tmp_path):
    from pensum.store import tasks
    from pensum.ui import row_drag
    window = new_window(app, tmp_path, demo.create())
    context = Context("project", "demo-garden")
    for number in range(30):
        tasks.add_task(window.ds, f"Bed {number}", context, top=False)
    window.show_list(context)
    window.changed()
    iterate()
    page = window.list_page
    adjustment = page.scroller.get_vadjustment()
    adjustment.set_value(adjustment.get_upper())
    iterate()
    scrolled = adjustment.get_value()
    assert scrolled > 0
    last = page.rows[-1].task_id
    assert row_drag.drop(page.rows[-1], page.rows[-3])
    iterate()
    assert adjustment.get_value() == scrolled
    assert window.get_focus().task_id == last
    window.get_focus().move(1)
    iterate()
    assert adjustment.get_value() == scrolled
    assert window.get_focus().task_id == last
    window.close()


def test_long_press_opens_the_row_menu_on_release(app, tmp_path):
    """Holding a row makes it ready to drag; the menu with Move Up and
    Move Down opens when it is let go, and from the keyboard."""
    window = new_window(app, tmp_path, demo.create())
    window.show_list(Context("project", "demo-garden"))
    iterate()
    row = window.list_page.rows[0]
    row._on_held(None, 10, 10)
    assert row.held and row.has_css_class("pensum-held")
    assert not row.popover.get_visible()
    release = next(c for c in row.observe_controllers()
                   if isinstance(c, Gtk.GestureClick) and c.get_button() == 1)
    row._on_release(release, 1, 10, 10)
    iterate()
    assert row.popover.get_visible() and not row.held
    row.popover.popdown()
    row.show_menu()
    iterate()
    assert row.popover.get_visible()
    row.popover.popdown()
    first, second = (r.task_id for r in window.list_page.rows[:2])
    row.activate_action("row.down", None)
    iterate()
    assert [r.task_id for r in window.list_page.rows[:2]] == [second, first]
    window.close()


def test_time_picker_plans_a_task_at_a_time(app, tmp_path):
    """The Time row opens a picker that needs no keyboard; Today then lists
    the task by its time and the row says it."""
    from datetime import datetime
    from pensum.ui.time_picker import TimePicker
    from pensum.store import tasks
    window = new_window(app, tmp_path, demo.create())
    ds = window.ds
    tasks.add_task(ds, "Water the plants", Context.today(), top=False)
    window.show_list(Context.today())
    window.changed()
    iterate()
    shown = [r.task_id for r in window.list_page.rows
             if r.get_parent() is window.list_page.open_list]
    task_id = next(i for i in reversed(shown) if not ds.tasks[i].get("dueWithTime"))
    window.show_task(task_id)
    iterate()
    page = window.nav.get_visible_page()
    assert page.time_row.get_subtitle() == "No time"
    assert not page.clear_time.get_visible()
    page.time_row.emit("activated")
    iterate()
    picker = window.get_visible_dialog()
    assert isinstance(picker, TimePicker)
    # No number field is focused, so no on-screen keyboard comes up.
    assert picker.get_focus() is picker.apply
    for spin in (picker.hours, picker.minutes):
        assert spin.has_css_class("pensum-time-spin")
    assert picker.minutes.get_value_as_int() == 0
    picker.hours.set_value(0)
    picker.minutes.set_value(5)
    assert picker.minutes.get_text() == "05"
    picker.apply.emit("clicked")
    iterate()
    task = ds.tasks[task_id]
    moment = datetime.fromtimestamp(task["dueWithTime"] / 1000)
    assert (moment.hour, moment.minute) == (0, 5) and "dueDay" not in task
    assert ds.today(task["dueWithTime"]) == ds.today()
    assert page.time_row.get_subtitle() == "00:05" and page.clear_time.get_visible()
    assert validate.problems(ds.data) == []
    # Five past midnight is the day's first appointment.
    rows = [r for r in window.list_page.rows
            if r.get_parent() is window.list_page.open_list]
    assert rows[0].task_id == task_id and "At 00:05" in rows[0].get_subtitle()
    # It follows the clock: nothing to move it among.
    assert not rows[0].move_actions[0].get_enabled()
    assert rows[-1].move_actions[0].get_enabled()
    # The picker opens at the task's time; Remove Time keeps the day.
    page.time_row.emit("activated")
    iterate()
    picker = window.get_visible_dialog()
    assert (picker.hours.get_value_as_int(), picker.minutes.get_value_as_int()) == (0, 5)
    picker.close()
    page.clear_time.emit("clicked")
    iterate()
    assert "dueWithTime" not in task and task["dueDay"] == ds.today()
    assert page.time_row.get_subtitle() == "No time"
    assert validate.problems(ds.data) == []
    window.close()


def test_sections_in_a_list(app, tmp_path):
    """A project's list shows its sections below the tasks in no section;
    they collapse, are added, renamed and deleted with Undo, and tasks move
    into and out of them by the row menu and by dropping."""
    from pensum.store import sections
    from pensum.ui import row_drag
    window = new_window(app, tmp_path, demo.create())
    ds = window.ds
    context = Context("project", "demo-website")
    project = ds.project_entities["demo-website"]
    window.show_list(context)
    iterate()
    page = window.list_page
    assert [g.section_id for g in page.section_groups] == ["demo-launch"]
    launch = page.section_groups[0]
    loose = [r for r in page.rows if r.get_parent() is page.open_list and r.in_main_list]
    inside = [r for r in page.rows if r.get_parent() is launch.list and r.in_main_list]
    assert len(loose) == 1 and len(inside) == 1 and launch.list.get_visible()
    planned, review = inside[0].task_id, loose[0].task_id
    assert ds.data["section"]["entities"]["demo-launch"]["taskIds"] == [planned]
    order_before = list(project["taskIds"])

    # Collapse: stored in the section, the tasks hide.
    page.section_groups[0].toggle.emit("clicked")
    iterate()
    assert ds.data["section"]["entities"]["demo-launch"]["isExpanded"] is False
    assert not page.section_groups[0].list.get_visible()
    page.section_groups[0].toggle.emit("clicked")
    iterate()
    assert page.section_groups[0].list.get_visible()

    # Add a section from the list's menu; an empty one shows its header.
    page.activate_action("list.add-section", None)
    iterate()
    dialog = window.get_visible_dialog()
    dialog.get_extra_child().set_text("Later")
    dialog.emit("response", "ok")
    dialog.close()
    iterate()
    later_id = page.section_groups[1].section_id
    assert ds.data["section"]["entities"][later_id] == {
        "id": later_id, "contextId": "demo-website", "contextType": "PROJECT",
        "title": "Later", "isExpanded": True, "taskIds": []}
    assert validate.problems(ds.data) == []

    # The row menu moves a task into a section and out of it again.
    row = next(r for r in page.rows if r.task_id == review)
    assert row.in_main_list
    row.activate_action("row.section", GLib.Variant("s", later_id))
    iterate()
    assert ds.data["section"]["entities"][later_id]["taskIds"] == [review]
    assert project["taskIds"] == order_before
    assert not [r for r in page.rows if r.get_parent() is page.open_list]
    row = next(r for r in page.rows if r.task_id == review)
    row.activate_action("row.section", GLib.Variant("s", ""))
    iterate()
    assert ds.data["section"]["entities"][later_id]["taskIds"] == []
    assert project["taskIds"] == order_before

    # Dropping: on a section's header, on a row of another section, and
    # back on a row in no section.
    row = next(r for r in page.rows if r.task_id == review)
    assert row_drag.drop_on_section(row, page.section_groups[1])
    iterate()
    assert ds.data["section"]["entities"][later_id]["taskIds"] == [review]
    row = next(r for r in page.rows if r.task_id == review)
    target = next(r for r in page.rows if r.task_id == planned)
    assert row_drag.can_drop(row, target) and row_drag.drop(row, target)
    iterate()
    assert ds.data["section"]["entities"]["demo-launch"]["taskIds"] == [review, planned]
    assert ds.data["section"]["entities"][later_id]["taskIds"] == []
    row = next(r for r in page.rows if r.task_id == review)
    row.activate_action("row.section", GLib.Variant("s", ""))
    iterate()
    row = next(r for r in page.rows if r.task_id == planned)
    target = next(r for r in page.rows if r.task_id == review)
    assert row_drag.drop(row, target)
    iterate()
    assert ds.data["section"]["entities"]["demo-launch"]["taskIds"] == []
    assert project["taskIds"] == [planned, review]
    assert validate.problems(ds.data) == []

    # Delete with Undo: the tasks stay in the list.
    row = next(r for r in page.rows if r.task_id == planned)
    row.activate_action("row.section", GLib.Variant("s", "demo-launch"))
    iterate()
    page.section_groups[0].activate_action("section.delete", None)
    iterate()
    assert "demo-launch" not in ds.data["section"]["entities"]
    assert [g.section_id for g in page.section_groups] == [later_id]
    assert {r.task_id for r in page.rows
            if r.get_parent() is page.open_list and r.in_main_list} == {planned, review}
    assert validate.problems(ds.data) == []
    # A tag's list has no sections and no entry to add one.
    window.show_list(Context("tag", "demo-errands"))
    iterate()
    assert not sections.can_have(window.list_page.context)
    assert not window.list_page.section_groups
    window.close()


def _review(ds):
    return next(t for t in ds.tasks.values() if t.get("title") == "Review the new start page")


def test_note_is_shown_formatted_and_stays_as_typed(app, tmp_path):
    """Opening a task shows its note formatted; viewing, switching to the
    text field and back, and leaving the page write nothing: the stored
    note is the same string, byte for byte."""
    from pensum import markdown
    from pensum.ui.notes_view import NotesView
    ds = demo.create()
    odd = ("Line one  \r\n\r\n\t- [ ] tab item\r\n* [X] big x\n\n\n"
           "<b>html</b> &amp; trailing spaces   \n# Heading #\n```\ncode  \n```\n\n")
    _review(ds)["notes"] = odd
    window = new_window(app, tmp_path, ds)
    ds = window.ds
    task = _review(ds)
    assert task["notes"] == odd
    modified = task["modified"]
    window.show_task(task["id"])
    iterate()
    page = window.nav.get_visible_page()
    box = page.notes
    # Formatted, and no field has the focus when the page opens.
    assert not box.editing and box.stack.get_visible_child_name() == "view"
    assert isinstance(box.view, NotesView) and len(box.view.checks) == 2
    assert not isinstance(window.get_focus(), (Gtk.Text, Gtk.TextView))
    assert box.switch.get_label() == "Edit"
    # One tap to the text field, one back.
    box.switch.emit("clicked")
    iterate()
    assert box.editing and box.stack.get_visible_child_name() == "edit"
    assert window.get_focus() is box.text and box.switch.get_label() == "Done"
    box.switch.emit("clicked")
    iterate()
    assert not box.editing
    window.nav.pop()
    iterate(40)
    window.flush()
    assert task["notes"] == odd and task["modified"] == modified
    saved = backup.read(window.files.path)
    assert saved["task"]["entities"][task["id"]]["notes"] == odd
    assert [b.kind for b in markdown.parse(odd)] == [
        "paragraph", "task", "task", "paragraph", "heading", "code"]
    window.close()


def test_note_checkbox_and_editing(app, tmp_path):
    window = new_window(app, tmp_path, demo.create())
    ds = window.ds
    task = _review(ds)
    before = task["notes"]
    window.show_task(task["id"])
    iterate()
    box = window.nav.get_visible_page().notes
    assert [c.get_active() for c in box.view.checks] == [True, False, False]
    # Ticking changes that one character of the source.
    box.view.checks[1].set_active(True)
    iterate()
    assert task["notes"] == before.replace("- [ ] Menu", "- [x] Menu")
    assert [c.get_active() for c in box.view.checks] == [True, True, False]
    box.view.checks[0].set_active(False)
    iterate()
    assert task["notes"] == before.replace("- [ ] Menu", "- [x] Menu").replace(
        "- [x] Start page", "- [ ] Start page")
    # Links are labels' own links; only safe schemes are ever opened.
    labels = [w for w in _widgets(box.view) if isinstance(w, Gtk.Label)]
    assert any('href="https://example.org/style"' in label.get_label() for label in labels)
    assert not [w for w in _widgets(box) if type(w).__name__ in ("WebView", "Picture")]
    # Editing saves what was typed, as typed.
    box.switch.emit("clicked")
    iterate()
    typed = task["notes"] + "\n\n<i>raw</i>  \n"
    box.text.get_buffer().set_text(typed)
    box.switch.emit("clicked")
    iterate()
    assert task["notes"] == typed and not box.editing
    assert validate.problems(ds.data) == []
    # Without Markdown in Super Productivity's settings: the text field only.
    ds.config.setdefault("tasks", {})["isMarkdownFormattingInNotesEnabled"] = False
    box.load()
    assert box.editing and not box.switch.get_visible()
    # An empty note opens as the empty text field, without the focus.
    ds.config["tasks"]["isMarkdownFormattingInNotesEnabled"] = True
    empty = next(t for t in ds.tasks.values() if not t.get("notes") and not t.get("parentId"))
    window.show_task(empty["id"])
    iterate()
    box = window.nav.get_visible_page().notes
    assert box.editing and box.switch.get_visible()
    assert window.get_focus() is not box.text
    window.close()


def test_subtasks_show_under_their_task_and_tick_off_there(app, tmp_path):
    """#126: an open task's subtasks follow its row, indented, in the open
    list, a section and the overdue list; ticking one there marks it done.
    Done and backlog tasks stay one row each."""
    from pensum.store import dates, planning, sections, tasks
    from pensum.ui import row_drag
    window = new_window(app, tmp_path)
    ds = window.ds
    today = Context.today()
    parent = tasks.add_task(ds, "Clean the kitchen", today)
    first = tasks.add_subtask(ds, parent["id"], "Dishes")
    second = tasks.add_subtask(ds, parent["id"], "Floor")
    other = tasks.add_task(ds, "Call mum", today)
    window.changed()
    iterate()
    page = window.list_page
    shown = [r.task_id for r in page.rows if r.get_parent() is page.open_list]
    # New tasks go to the top.
    assert shown == [other["id"], parent["id"], first["id"], second["id"]]
    rows = {r.task_id: r for r in page.rows}
    assert rows[first["id"]].check.get_margin_start() > rows[parent["id"]].check.get_margin_start()
    assert not rows[first["id"]].in_main_list and rows[parent["id"]].in_main_list
    # Subtasks reorder among each other, never among the list's tasks.
    assert row_drag.can_drop(rows[second["id"]], rows[first["id"]])
    assert not row_drag.can_drop(rows[first["id"]], rows[other["id"]])
    assert not row_drag.can_drop(rows[other["id"]], rows[first["id"]])

    rows[first["id"]].check.set_active(True)
    iterate()
    assert ds.task(first["id"])["isDone"] and not ds.task(parent["id"]).get("isDone")
    rows = {r.task_id: r for r in page.rows}
    assert rows[first["id"]].check.get_active()
    assert "1 of 2 subtasks" in rows[parent["id"]].get_subtitle()
    assert validate.problems(ds.data) == []

    # In a section: the count names tasks, not rows.
    section = sections.add(ds, today, "Evening")
    sections.place(ds, section["id"], parent["id"], None, None)
    window.changed()
    iterate()
    group = page.section_groups[0]
    inside = [r.task_id for r in page.rows if r.get_parent() is group.list]
    assert inside == [parent["id"], first["id"], second["id"]]
    assert "1" in _labels(group.toggle)

    # Overdue: the subtasks come along.
    planning.schedule_day(ds, parent["id"], dates.shift_day(ds.today(), -2))
    window.changed()
    iterate()
    late = [r.task_id for r in page.rows if r.get_parent() is page.overdue_list]
    assert late == [parent["id"], first["id"], second["id"]]
    # A subtask planned for today is in Today by its day: one row only.
    planning.schedule_day(ds, second["id"], ds.today())
    window.changed()
    iterate()
    late = [r.task_id for r in page.rows if r.get_parent() is page.overdue_list]
    assert late == [parent["id"], first["id"]]
    assert [r.task_id for r in page.rows].count(second["id"]) == 1
    assert validate.problems(ds.data) == []

    # A done task keeps its subtasks to itself.
    planning.schedule_day(ds, parent["id"], ds.today())
    tasks.set_done(ds, parent["id"], True)
    window.changed()
    iterate()
    assert [r.task_id for r in page.rows if r.get_parent() is page.done_list] == [parent["id"]]
    assert validate.problems(ds.data) == []
    window.close()


def test_overdue_section(app, tmp_path):
    from pensum.store import dates, planning, tasks
    window = new_window(app, tmp_path)
    task = tasks.add_task(window.ds, "Late", Context.today())
    planning.schedule_day(window.ds, task["id"], dates.shift_day(window.ds.today(), -3))
    window.changed()
    iterate()
    page = window.list_page
    assert page.overdue_header.get_visible()
    page._on_move_overdue()
    iterate()
    assert not page.overdue_header.get_visible()
    assert [r.task_id for r in page.rows] == [task["id"]]
    window.close()


def test_time_dialog(app, tmp_path):
    from pensum.store import tasks
    from pensum.ui.time_dialog import TimeDialog
    window = new_window(app, tmp_path)
    task = tasks.add_task(window.ds, "T", Context.today())
    dialog = TimeDialog(window, task["id"])
    dialog.present(window)
    iterate()
    row = Adw.EntryRow(text="1h 5m")
    dialog._on_apply(row, window.ds.today())
    assert window.ds.task(task["id"])["timeSpent"] == 3_900_000
    window.close()


def test_finish_day(app, tmp_path):
    window = new_window(app, tmp_path, demo.create())
    window.show_list(Context.today())
    iterate()
    page = window.list_page
    assert page.done_header.get_visible()
    page._on_finish()
    iterate()
    assert not page.done_header.get_visible()
    assert validate.problems(window.ds.data) == []
    window.close()


def test_backlog_section(app, tmp_path):
    from pensum.store import tasks
    window = new_window(app, tmp_path, demo.create())
    garden = Context("project", "demo-garden")
    first = window.ds.top_level_ids(garden)[0]
    tasks.set_backlog(window.ds, first, True)
    window.show_list(garden)
    iterate()
    page = window.list_page
    assert page.backlog.get_visible()
    backlog_row = [r for r in page.rows if r.task_id == first][0]
    backlog_row.activate_action("row.backlog", None)
    iterate()
    assert not page.backlog.get_visible()
    window.close()


def test_search_page(app, tmp_path):
    window = new_window(app, tmp_path, demo.create())
    window.show_search()
    iterate()
    page = window.nav.get_visible_page()
    page.entry.set_text("plumber")
    page.refresh()
    row = page.results.get_row_at_index(0)
    assert row is not None and row.task_id
    page._on_activated(page.results, row)
    iterate()
    assert window.nav.get_visible_page().task_id == row.task_id
    window.close()


def test_ephyra_layout_and_swipe_back_stack(app, tmp_path):
    """Ephyra's layout (phosh-toolkit adaptive rule 9): one navigation view
    whose first page holds a split view with the lists as sidebar and the
    list as content. Collapsed, the list sits above the lists, so a swipe
    goes back to them; pushed pages can pop."""
    window = new_window(app, tmp_path, demo.create())
    window.split.set_collapsed(True)
    iterate()
    assert window._navigation_root() is window.main_page
    assert window.split.get_sidebar() is window.lists_page
    window.show_list(Context("project", "demo-garden"))
    iterate()
    assert window.split.get_show_content()
    assert window.visible_page() is window.list_page
    assert window.list_page.get_can_pop()
    window.show_task(window.ds.current_task_id())
    iterate()
    assert all(p.get_can_pop() for p in window._pages()[1:])
    window.nav.pop()
    iterate()
    assert window.visible_page() is window.list_page
    window.show_lists()
    iterate()
    assert window.visible_page() is window.lists_page
    window.show_journey()
    iterate()
    assert window.visible_page().get_tag() == "journey"
    assert window.split.get_content() is window.journey_page
    window.show_list(Context.today())
    iterate()
    assert window.split.get_content() is window.list_page
    window.split.set_collapsed(False)
    iterate()
    assert window.visible_page() is window.list_page
    window.close()


def test_opens_on_the_journeys_once_there_are_any(app, tmp_path):
    """Day Planner opens on the journeys when the dataset holds a QuestArc
    record, with Journeys first in the sidebar, and on the list shown last
    without one (#78)."""
    from pensum.game import content
    if not content.available():
        pytest.skip("QuestArc's engine is not here")

    def first_row(window):
        return window.sidebar.listbox.get_row_at_index(0).context.kind

    window = new_window(app, tmp_path / "with", demo.create())
    assert window.journeys.in_use()
    assert window.visible_page().get_tag() == "journey"
    assert first_row(window) == "journey"
    window.show_list(Context.today())
    iterate()
    assert window.visible_page() is window.list_page
    window.close()

    window = new_window(app, tmp_path / "without")
    assert not window.journeys.in_use()
    assert window.visible_page() is window.list_page
    assert first_row(window) == "today"
    window.close()


def test_delete_with_undo(app, tmp_path):
    window = new_window(app, tmp_path, demo.create())
    task_id = window.ds.top_level_ids(Context("project", "demo-garden"))[0]
    window.show_task(task_id)
    iterate()
    window.nav.get_visible_page()._on_delete()
    iterate()
    assert task_id not in window.ds.tasks
    window.show_list(Context("project", "demo-garden"))
    window.list_page.activate_action("list.delete", None)
    assert "demo-garden" not in window.ds.project_entities
    from pensum.store import contexts
    toast = window.undoable("deleted", lambda: contexts.delete_project(
        window.ds, "demo-website"))
    assert "demo-website" not in window.ds.project_entities
    toast.emit("button-clicked")
    iterate()
    assert "demo-website" in window.ds.project_entities
    assert validate.problems(window.ds.data) == []
    window.close()


def test_change_project_on_the_task_page(app, tmp_path):
    """Choosing another project used to crash: the redraw replaced the
    combo row's list while the row still handled the selection."""
    window = new_window(app, tmp_path, demo.create())
    task_id = window.ds.top_level_ids(Context("project", "demo-website"))[0]
    window.show_task(task_id)
    iterate()
    page = window.nav.get_visible_page()
    model = page.project_row.get_model()
    page.project_row.activate()
    iterate()
    page.project_row.set_selected(page._project_ids.index("demo-garden"))
    iterate()
    assert window.ds.task(task_id)["projectId"] == "demo-garden"
    assert task_id in window.ds.project_entities["demo-garden"]["taskIds"]
    assert task_id not in window.ds.project_entities["demo-website"]["taskIds"]
    assert page.project_row.get_model() is model
    assert page._project_ids[page.project_row.get_selected()] == "demo-garden"
    assert validate.problems(window.ds.data) == []
    window.close()


def test_make_a_task_repeat_and_stop_with_undo(app, tmp_path):
    window = new_window(app, tmp_path)
    page = window.list_page
    page.entry.set_text("Walk")
    page.add_bar._on_add(page.entry)
    iterate()
    task_id = page.rows[0].task_id
    window.show_task(task_id)
    iterate()
    task_page = window.nav.get_visible_page()
    assert task_page.repeat_row.get_subtitle() == "Never"
    task_page._on_repeat()
    iterate()
    repeat = window.nav.get_visible_page()
    assert repeat.get_tag() == f"repeat-{task_id}"
    repeat.schedule_row.set_selected(2)  # Monday to Friday
    iterate()
    cfg_id = window.ds.task(task_id)["repeatCfgId"]
    cfg = window.ds.data["taskRepeatCfg"]["entities"][cfg_id]
    assert cfg["quickSetting"] == "MONDAY_TO_FRIDAY"
    assert repeat.pause_row.get_visible()
    repeat._on_stop()
    iterate()
    assert "repeatCfgId" not in window.ds.task(task_id)
    assert task_page.repeat_row.get_subtitle() == "Never"
    window.flush()
    assert validate.problems(backup.read(window.files.path)) == []
    window.close()


def visible(window):
    return window.visible_page()


@needs_engine
def test_walk_into_a_journey(app, tmp_path):
    window = new_window(app, tmp_path)
    window.show_journey()
    iterate()
    page = visible(window)
    assert page.get_tag() == "journey"
    # The welcome: no mode to choose and nothing written (pensum#61).
    assert window.journeys.records() == {}
    from pensum.game import content
    assert page.main_button.get_label() == content.t("ui.home.choose")
    page.main_button.emit("clicked")
    iterate()
    choose = visible(window)
    assert choose.get_tag() == "journey-choose"
    # A tap on a journey opens its start page, with its stations (#118).
    choose._start("gentle-morning")
    iterate()
    start = visible(window)
    assert start.get_tag() == "journey-start-gentle-morning"
    start.why_row.set_text("Calmer mornings")
    start._main()  # Start: the journey and its task in one go
    iterate(40)
    # The journey stands at a new moment in the user's words (QuestArc 4.0).
    run_page = visible(window)
    assert type(run_page).__name__ == "RunPage"
    anchors = [k for k in window.journeys.records() if k.startswith("anchor:")]
    assert len(anchors) == 1
    assert window.journeys.records()[anchors[0]] == {"kind": "routine", "words": "getting up"}
    assert window.journeys.view["valley"][0]["name"] == "getting up"
    run = window.journeys.active()
    assert run["why"] == "Calmer mornings"
    assert run["stations"][0]["state"] == "current"
    task_id = next(t["id"] for t in window.ds.tasks.values() if t.get("repeatCfgId"))
    from pensum.store import tasks
    tasks.set_done(window.ds, task_id, True)
    window.journeys.refresh_now()
    iterate()
    assert window.journeys.active()["stations"][0]["completions"] == 1
    window.flush()
    assert validate.problems(backup.read(window.files.path)) == []
    window.close()


def settle(window, seconds=10):
    """Run the main loop until the background evaluation has finished."""
    import time
    model = window.journeys
    deadline = time.monotonic() + seconds
    iterate()
    while (model._source is not None or model._running) and time.monotonic() < deadline:
        iterate()
        time.sleep(0.02)
    iterate()


@needs_engine
def test_journey_comes_forward_only_for_its_own_task(app, tmp_path, monkeypatch):
    from pensum.game import content, engine, records
    from pensum.store import tasks
    window = new_window(app, tmp_path)
    journey = content.journey("gentle-morning")
    records.write(window.ds, engine.action("startJourney", {
        "runId": "r", "journey": journey, "startDay": window.ds.today()}))
    window.changed()
    window.journeys.refresh_now()
    window.show_run()
    iterate()
    page = visible(window)
    assert type(page).__name__ == "RunPage"
    page._main_action()  # Set up the task
    iterate()
    setup = visible(window)
    assert setup.get_tag() == "journey-setup"
    setup._main()  # Create the task
    iterate(40)
    assert type(visible(window)).__name__ == "RunPage"
    stage_task = next(t["id"] for t in window.ds.tasks.values() if t.get("repeatCfgId"))

    # Unrelated actions keep the user where they are, though the set-up
    # page they came through is still alive.
    window.show_list(Context.today())
    iterate()
    other = tasks.add_task(window.ds, "Water the plants", Context.today())["id"]
    window.changed()
    settle(window)
    assert visible(window) is window.list_page
    tasks.set_done(window.ds, other, True)
    window.changed()
    settle(window)
    assert visible(window) is window.list_page
    window.show_task(other)
    iterate()
    tasks.update(window.ds, other, title="Water the roses")
    window.changed()
    settle(window)
    assert type(visible(window)).__name__ != "RunPage"

    # Ticking off the station's own task grows its flowers in the strip on
    # Today and leaves the user there (#57).
    window.show_list(Context.today())
    iterate()
    strip = window.list_page.strip
    assert strip.get_visible() and strip.growth.count == 0
    assert strip.title.get_label() == "A gentle morning"
    # Noted as the growing starts: on a busy machine its 600 ms are over
    # before settle() returns.
    grown, attach = [], strip.growth.attach
    monkeypatch.setattr(strip.growth, "attach", lambda picture: (
        grown.append(list(strip.growth.new)), attach(picture)))
    tasks.set_done(window.ds, stage_task, True)
    window.changed()
    settle(window)
    assert visible(window) is window.list_page
    assert window.journeys.active()["stations"][0]["completions"] == 1
    assert strip.growth.count > 0 and grown == [list(range(strip.growth.count))]
    assert "1 of 5 days" in strip.state.get_label()
    assert "flowers, in bud" in strip.words
    # Only on Today, and not when switched off in the preferences.
    window.show_list(Context("project", window.ds.default_project_id()))
    iterate()
    assert not strip.get_visible()
    window.show_list(Context.today())
    window.settings.journey_strip = False
    window.list_page.refresh()
    assert not strip.get_visible()
    window.settings.journey_strip = True
    strip.emit("clicked")
    iterate()
    assert type(visible(window)).__name__ == "RunPage"
    window.flush()
    assert validate.problems(backup.read(window.files.path)) == []
    window.close()


@needs_engine
def test_journey_comes_forward_when_the_station_is_reached(app, tmp_path):
    """The completion that meets the stage's condition brings the journey
    forward: a choice waits there (#57)."""
    from pensum import demo_journey
    from pensum.store import tasks
    window = new_window(app, tmp_path)
    ds, today = window.ds, window.ds.today()
    demo_journey.walk(ds, today, "walk", [(8, range(1, 5), None)])
    cfg_id = ds.data["taskRepeatCfg"]["ids"][-1]
    task = tasks.add_task(ds, "Drink a glass of water", Context.today())
    task["repeatCfgId"] = cfg_id
    window.changed()
    window.journeys.refresh_now()
    window.show_list(Context.today())
    iterate()
    assert window.journeys.current()[3]["state"] == "current"
    assert window.list_page.strip.get_visible()
    tasks.set_done(ds, task["id"], True)
    window.changed()
    settle(window)
    assert window.journeys.current()[3]["state"] == "met"
    assert type(visible(window)).__name__ == "RunPage"
    assert validate.problems(ds.data) == []
    window.close()


def _labels(widget):
    """The text of every label below a widget."""
    found = [widget.get_label()] if isinstance(widget, Gtk.Label) else []
    child = widget.get_first_child()
    while child:
        found += _labels(child)
        child = child.get_next_sibling()
    return found


@needs_engine
def test_journey_shows_its_build_and_the_stations_as_a_list(app, tmp_path):
    """The journey page shows the build (QuestArc#42, pensum#57, #61): the
    demo's second station of First Things First is a well sweep (the
    Well's second version) with the next version under way; the stations are a list under
    Stations, with no level, no mode and no drawn path."""
    from pensum.game import content
    if not content.ladders():
        pytest.skip("no ladders in PENSUM_QUESTARC_DIR")
    window = new_window(app, tmp_path, demo.create())
    window.journeys.refresh_now()
    window.show_run()
    iterate()
    page = visible(window)
    assert type(page).__name__ == "RunPage"
    build = window.journeys.active()["build"]
    assert (build["ladder"], build["version"], build["versions"]) == ("well", 2, 6)
    assert page.build is not None
    words = _labels(page.build)
    assert "1" in words and "2" in words and "3" not in words  # only what stands
    assert any(w.startswith("A well sweep stands") for w in words)
    assert page.title.get_subtitle() == ""
    assert "mode" not in window.journeys.view and "level" not in window.journeys.view
    page.show_stations()
    iterate()
    stations = visible(window)
    assert stations.get_tag() == "journey-stations"
    rows = [w for w in _widgets(stations) if "pensum-journey-station" in w.get_css_classes()]
    assert [r.get_subtitle() for r in rows][:2] == ["Station 1 of 5 · Done",
                                                    "Station 2 of 5 · You are here"]
    window.nav.pop()
    iterate()
    window.close()


@needs_engine
def test_what_you_build_writes_only_the_choice(app, tmp_path):
    """Changing what grows writes the place's kind (the run's own build
    record where it has no moment); there is nothing else to choose (no
    colour, no marker); the journey's suggestion withdraws it. The data
    stays valid."""
    from pensum.game import content, records
    if not content.ladders():
        pytest.skip("no ladders in PENSUM_QUESTARC_DIR")
    window = new_window(app, tmp_path, demo.create())
    window.journeys.refresh_now()
    window.show_run()
    iterate()
    visible(window).show_build()
    iterate()
    page = visible(window)
    assert page.get_tag() == "journey-build"
    # No colour rows (the hue belongs to the place, QuestArc 4.1) and no
    # "What hangs" (flowers are the only marker, QuestArc 4.2).
    titles = [w.get_title() for w in _widgets(page) if hasattr(w, "get_title")]
    assert "Meadow green" not in titles and "Colour" not in _labels(page)
    assert "What hangs" not in _labels(page) and "Lanterns" not in titles
    # A hue record from an older version stays as it was read.
    window.journeys.action("chooseBuild", "demo", {"hue": "slate"})
    iterate()
    run = window.journeys.active()
    # At a place the kind belongs to the place (QuestArc 4.3, #158): the
    # choice is the place's record, covers every thing there and keeps the version.
    version = run["build"]["version"]
    page._choose(run, "ladder", "home")
    iterate()
    assert records.load(window.ds)["build:demo"] == {"hue": "slate"}
    assert records.load(window.ds)["place:desk"]["ladder"] == "home"
    build = window.journeys.active()["build"]
    assert (build["ladder"], build["version"]) == ("home", version)
    window.journeys.action("withdrawPlaceKind", window.journeys.view, "desk")
    iterate()
    assert "ladder" not in records.load(window.ds).get("place:desk", {})
    assert window.journeys.active()["build"]["ladder"] == "well"
    window.flush()
    assert validate.problems(backup.read(window.files.path)) == []
    window.close()


def test_sync_page_reads_folder_and_imports(app, tmp_path):
    """Read a sync folder written by Super Productivity, show its counts,
    import it; the folder stays as it was and the data stays valid."""
    import shutil
    from pathlib import Path
    folder = tmp_path / "sync"
    shutil.copytree(Path(__file__).parent / "fixtures" / "sync", folder)
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    window = new_window(app, tmp_path, demo.create())
    window.show_sync()
    iterate()
    page = window.nav.get_visible_page()
    assert window.get_focus() is None or not isinstance(window.get_focus(), Gtk.Text)
    page.read(wait=True)  # WebDAV without an address
    assert page.banner.get_revealed() and page.snapshot is None
    page.kind_row.set_selected(1)
    window.settings.sync_local_path = str(folder)
    page.read(wait=True)
    iterate()
    assert not page.banner.get_revealed()
    assert page.snapshot.format == "v2"
    assert int(page.rows["open"].get_label()) + int(page.rows["done"].get_label()) == \
        len(page.snapshot.data["task"]["ids"])
    assert page.rows["changes"].get_label() == "0"
    assert page.import_button.get_sensitive()
    page.import_now()
    iterate()
    titles = {t["title"] for t in window.ds.data["task"]["entities"].values()}
    assert "Sync test: water the plants" in titles
    assert validate.problems(window.ds.data) == []
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == before
    assert window.settings.sync_kind == "local"
    window.close()


def test_sync_page_asks_for_encryption_password(app, tmp_path):
    """An encrypted folder (#29): without the password the page says so,
    with it the data is read."""
    from pathlib import Path
    window = new_window(app, tmp_path, demo.create())
    window.settings.sync_kind = "local"
    window.settings.sync_local_path = str(Path(__file__).parent / "fixtures" / "sync-encrypted")
    window.show_sync()
    iterate()
    page = window.nav.get_visible_page()
    page.read(wait=True)
    assert page.banner.get_revealed() and "encryption password" in page.banner.get_title()
    page.encryption_row.set_text("test password")
    page.read(wait=True)
    iterate()
    assert not page.banner.get_revealed() and page.snapshot is not None
    assert validate.problems(page.snapshot.data) == []
    window.close()


def test_import_over_newer_data_warns_with_counts(app, tmp_path):
    """#47: the dialog counts what an older file would lose and names the
    journey's completions; Import Anyway keeps the records only here."""
    from pensum.game import records
    from pensum.store import tasks
    from pensum.ui import backup_actions
    from test_import import WORKDAY as now  # the journey's task exists on a workday
    ds = demo.create(now)
    older = tmp_path / "older.json"
    backup.write(older, ds.data, now)
    window = new_window(app, tmp_path, ds)
    later = now + 6 * 3_600_000
    tasks.add_task(window.ds, "Added after the export", Context.today(), later)
    tasks.set_done(window.ds, records.load(window.ds)["binding:demo:focus-15"]["taskId"],
                   True, later)
    run = records.load(window.ds)["run:demo"]
    records.write(window.ds, {"run:demo": dict(run, why="Calmer mornings"),
                              "checkin:demo:w": {"answer": 3}})

    dialog = backup_actions.confirm(window, str(older))
    iterate()
    assert dialog.get_heading() == "Import Older Data?"
    body = dialog.get_body()
    # At least the added task and the journey's; on another day than the
    # dataset's the window has made that day's repeating tasks as well.
    lost = re.search(r"(\d+) tasks and 1 journey entry would be lost", body)
    assert lost and int(lost.group(1)) >= 2
    assert "your journey's task, done on " in body
    assert dialog.get_response_label("delete") == "Import Anyway"
    dialog.emit("response", "delete")
    iterate()
    assert records.load(window.ds)["checkin:demo:w"] == {"answer": 3}
    assert records.load(window.ds)["run:demo"] == run
    assert validate.problems(window.ds.data) == []
    window.close()


def test_import_without_loss_asks_the_plain_question(app, tmp_path):
    from pensum.ui import backup_actions
    now = demo.demo_now()
    ds = demo.create(now)
    window = new_window(app, tmp_path, ds)
    same = tmp_path / "same.json"
    backup.write(same, window.ds.data, now)
    dialog = backup_actions.confirm(window, str(same))
    assert dialog.get_heading() == "Replace All Tasks?"
    assert dialog.get_response_label("delete") == "Replace"
    dialog.close()
    window.close()


def test_report_a_problem_is_in_the_menu_and_about_links_the_form(app, monkeypatch):
    """"Report a Problem…" (phosh-toolkit docs/feedback.md): the action
    exists, the main menu offers it next to About, and the About dialog's
    issue link is the repository's bug form with version and device."""
    from urllib.parse import parse_qs, urlparse

    from pensum import REPO_SLUG, VERSION_LABEL
    from pensum.ui import sidebar

    assert app.lookup_action("report-problem") is not None
    menu = sidebar.main_menu()
    targets = []
    for i in range(menu.get_n_items()):
        section = menu.get_item_link(i, "section")
        for j in range(section.get_n_items()):
            targets.append(section.get_item_attribute_value(j, "action").get_string())
    assert targets[-3:] == ["app.report-problem", "app.whats-new", "app.about"]

    shown = []
    monkeypatch.setattr(Adw.AboutDialog, "present", lambda self, *_: shown.append(self))
    app._on_about()
    url = urlparse(shown[0].get_issue_url())
    assert url.path == f"/{REPO_SLUG}/issues/new"
    query = parse_qs(url.query)
    assert query["template"] == ["bug.yml"]
    assert query["version"] == [VERSION_LABEL]
    assert query["device"]


def _typing(window):
    """Whether a text field holds the keyboard focus (the on-screen
    keyboard would open on the phone)."""
    return isinstance(window.get_focus(), (Gtk.Text, Gtk.TextView))


def test_opening_a_task_focuses_no_text_field(app, tmp_path):
    """#121: the task page opens without a focused field."""
    from pensum.store import tasks
    window = new_window(app, tmp_path)
    task = tasks.add_task(window.ds, "Water the plants", Context.today())
    window.changed()
    iterate()
    # A tap focuses the row, then opens the task.
    window.list_page.rows[0].grab_focus()
    window.list_page.rows[0].activate()
    iterate(60)
    page = window.nav.get_visible_page()
    assert page.task_id == task["id"]
    assert not _typing(window)
    # Nor is the title left selected (highlighted, scrolled to its end).
    assert not page.title_row.get_selection_bounds()
    assert page.title_row.get_position() == 0
    window.close()


def _frames(window, seconds=0.5):
    """Run the main loop for a while and until the window has drawn a
    frame: GTK moves the focus off a destroyed widget only then, and on a
    busy machine one stall can use up the time before any frame (#217)."""
    clock = window.get_frame_clock()
    drawn = []
    handler = clock.connect("after-paint", lambda _: drawn.append(True))
    clock.request_phase(Gdk.FrameClockPhase.AFTER_PAINT)
    end = time.monotonic() + seconds
    ctx = GLib.MainContext.default()
    while time.monotonic() < end or (not drawn and time.monotonic() < end + 10):
        ctx.iteration(False)
    clock.disconnect(handler)
    assert drawn, "no frame was drawn"


def test_ticking_the_only_overdue_task_focuses_no_text_field(app, tmp_path):
    """#121: ticking the only overdue task empties its list and its row
    does not show in Today's Done: the focus goes to the next row on the
    page without scrolling, or, with no row left, nowhere (GTK would pass
    it to the add field)."""
    from pensum.store import tasks
    window = new_window(app, tmp_path)
    ds = window.ds
    today = Context.today()
    for title in reversed([f"Task {n}" for n in range(15)]):
        tasks.add_task(ds, title, today)
    overdue = []
    for title in ("Return the books", "Pay the bill"):
        task = tasks.add_task(ds, title, today)
        task["dueDay"] = "2020-01-01"
        overdue.append(task["id"])
    window.changed()
    _frames(window)
    page = window.list_page
    first_open = page.open_list.get_first_child().task_id
    adjustment = page.scroller.get_vadjustment()
    assert adjustment.get_upper() > adjustment.get_page_size()

    def tick(task_id):
        row = next(r for r in page.rows if r.task_id == task_id and r.get_parent())
        row.check.grab_focus()
        row.check.set_active(True)
        _frames(window)
        assert ds.task(task_id)["isDone"]
        assert not _typing(window)

    tick(overdue[0])
    tick(overdue[1])
    assert window.get_focus().task_id == first_open
    assert adjustment.get_value() == 0
    assert validate.problems(ds.data) == []
    window.close()

    window = new_window(app, tmp_path / "alone")
    ds = window.ds
    task = tasks.add_task(ds, "Return the books", today)
    task["dueDay"] = "2020-01-01"
    window.changed()
    _frames(window)
    page = window.list_page
    tick(task["id"])
    assert window.get_focus() is None
    window.close()


def test_ticking_a_task_keeps_the_focus_in_the_list(app, tmp_path):
    """#121: after a tick the focus goes to the row that took the ticked
    row's place (the previous one at the end, the next row on the page
    when its list is left empty), never to the add field; a subtask
    ticked on the task page keeps its own row."""
    from pensum.store import tasks
    window = new_window(app, tmp_path)
    ds = window.ds
    today = Context.today()
    last, middle, first = (tasks.add_task(ds, t, today)["id"] for t in ("C", "B", "A"))
    window.changed()
    iterate()
    page = window.list_page

    def row(task_id):
        return next(r for r in page.rows if r.task_id == task_id and r.get_parent())

    for ticked, then in ((middle, last), (last, first), (first, None)):
        if then is None:  # the open list is left empty: the first done row
            then = page.done_list.get_first_child().task_id
        row(ticked).check.grab_focus()
        row(ticked).check.set_active(True)
        iterate()
        assert ds.task(ticked)["isDone"]
        assert not _typing(window)
        assert window.get_focus() is row(then)
    # Unticking a done task moves the focus within the done list too.
    row(middle).check.grab_focus()
    row(middle).check.set_active(False)
    iterate()
    assert not _typing(window)
    assert window.get_focus().task_id in (first, last)
    assert validate.problems(ds.data) == []

    parent = tasks.add_task(ds, "Clean the kitchen", today)
    sub = tasks.add_subtask(ds, parent["id"], "Dishes")
    tasks.add_subtask(ds, parent["id"], "Floor")
    window.changed()
    window.show_task(parent["id"])
    iterate(60)
    task_page = window.nav.get_visible_page()
    sub_row = task_page.sub_rows[0]
    sub_row.check.grab_focus()
    sub_row.check.set_active(True)
    iterate()
    assert ds.task(sub["id"])["isDone"]
    assert window.get_focus() is task_page.sub_rows[0]
    assert task_page.sub_rows[0].task_id == sub["id"]
    window.close()

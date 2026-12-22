"""Undo takes back only its own change (#162, pensum.ui.undo and
pensum.sync.merge.take_back): what a send brought in and what the user
did since stays, with the running timer. As in test_sync_merge the
folder is a local one and the edits are made from inside `writer.send`:
no real network, no real Super Productivity, no real tap on the toast."""
import copy
import random
import time

import pytest

from pensum.store import (archive, attachments, contexts, menu_tree, notes, planning, sections,
                          tasks, tracking, validate)
from pensum.store.dataset import Context, Dataset
from pensum.sync import merge, pending, reader

from test_sync_merge import (MIN, NOW, _anything, _desktop_title, _during_the_send, _open_tasks,
                             page, places, start)  # noqa: F401


def changed(ds, change):
    """The data before and after `change(ds)`."""
    before = copy.deepcopy(ds.data)
    change(ds)
    return before, copy.deepcopy(ds.data)


def taken_back(before, after, now):
    sides = copy.deepcopy((before, after, now))
    data = merge.take_back(before, after, now)
    assert (before, after, now) == sides
    assert validate.problems(data) == []
    return Dataset(data)


def _delete_attachment(ds):
    attachments.delete(ds, ds.a, ds.tasks[ds.a]["attachments"][0]["id"])


CHANGES = {
    "task": lambda ds: tasks.delete(ds, ds.a),
    "parent": lambda ds: tasks.delete(ds, ds.c),
    "subtask": lambda ds: tasks.delete(ds, ds.sub),
    "finish": lambda ds: archive.archive_tasks(ds, [ds.a, ds.c], NOW),
    "list": lambda ds: contexts.delete_project(ds, ds.home),
    "tag": lambda ds: contexts.delete_tag(ds, ds.tag),
    "folder": lambda ds: menu_tree.delete_folder(ds, "project", ds.folder),
    "section": lambda ds: sections.delete(ds, next(iter(ds.data["section"]["entities"]))),
    "note": lambda ds: notes.delete(ds, next(iter(ds.data["note"]["entities"]))),
    "attachment": _delete_attachment,
}


@pytest.fixture
def filled(start):  # noqa: F811
    """`start` with something for every change that has an Undo."""
    attachments.add(start, start.a, "https://example.org", "Page")
    tasks.set_tags(start, start.b, [start.tag], NOW)
    start.folder = menu_tree.add_folder(start, "project", "Folder")["id"]
    menu_tree.move_to_folder(start, "project", start.home, start.folder)
    tracking.add_time(start, start.sub, 5 * MIN, NOW)
    return start


@pytest.mark.parametrize("name", CHANGES)
def test_with_nothing_since_the_data_is_as_before(filled, name):
    before, after = changed(filled, CHANGES[name])
    assert before != after
    assert taken_back(before, after, after).data == before


@pytest.mark.parametrize("name", CHANGES)
def test_what_came_since_stays(filled, name):
    before, after = changed(filled, CHANGES[name])
    garden = Context("project", filled.garden)
    new = tasks.add_task(filled, "Since", garden, NOW)["id"]
    contexts.add_project(filled, "New list")
    ds = taken_back(before, after, filled.data)
    assert ds.tasks[new]["title"] == "Since"
    assert new in ds.project_entities[filled.garden]["taskIds"]
    for task_id, task in before["task"]["entities"].items():
        assert ds.tasks[task_id] == task
    # Nothing else differs from before.
    assert set(pending.changed_parts(before, ds.data)) <= {"project", "menuTree"}
    assert len(ds.tasks) == len(before["task"]["entities"]) + 1


def test_a_task_of_a_list_deleted_since_goes_to_the_inbox(filled):
    before, after = changed(filled, CHANGES["task"])
    contexts.delete_project(filled, filled.home)
    ds = taken_back(before, after, filled.data)
    assert filled.home not in ds.project_entities
    assert filled.a in ds.project_entities[ds.default_project_id()]["taskIds"]


def test_a_list_moved_since_is_only_where_it_was_moved(filled):
    before, after = changed(filled, CHANGES["folder"])
    other = menu_tree.add_folder(filled, "project", "Other")["id"]
    menu_tree.move_to_folder(filled, "project", filled.home, other)
    ds = taken_back(before, after, filled.data)
    assert {i for i, _n, _d in menu_tree.folders(ds, "project")} == {filled.folder, other}
    assert menu_tree.folder_of(ds, "project", filled.home) == other
    assert places(ds.data) == {}


def test_a_list_deleted_since_is_not_in_its_folder(filled):
    before, after = changed(filled, CHANGES["folder"])
    contexts.delete_project(filled, filled.home)
    ds = taken_back(before, after, filled.data)
    assert menu_tree.folder_of(ds, "project", filled.home) is None


def _in_a_section(ds, context):
    """A second section, and `ds.a` in the first, which is deleted."""
    first, second = (sections.add(ds, context, name)["id"] for name in ("First", "Second"))
    sections.place(ds, first, ds.a)
    return (first, second, *changed(ds, lambda ds: sections.delete(ds, first)))


def test_a_task_moved_since_is_only_in_its_new_section(filled):
    home = Context("project", filled.home)
    first, second, before, after = _in_a_section(filled, home)
    sections.place(filled, second, filled.a)
    ds = taken_back(before, after, filled.data)
    assert first in ds.data["section"]["entities"] and places(ds.data) == {}
    assert sections.section_of(ds, home, filled.a)["id"] == second


def test_a_task_that_left_the_list_since_is_not_in_its_section(filled):
    first, _second, before, after = _in_a_section(filled, Context("project", filled.home))
    tasks.move_to_project(filled, filled.a, filled.garden, NOW)
    ds = taken_back(before, after, filled.data)
    assert ds.data["section"]["entities"][first]["taskIds"] == []


def test_a_task_that_left_today_since_is_not_in_its_section(filled):
    planning.schedule_day(filled, filled.a, filled.today(NOW), NOW)
    first, _second, before, after = _in_a_section(filled, Context.today())
    assert filled.a in filled.tag_entities["TODAY"]["taskIds"]
    planning.schedule_day(filled, filled.a, None, NOW)
    ds = taken_back(before, after, filled.data)
    assert ds.data["section"]["entities"][first]["taskIds"] == []


def test_the_time_booked_since_stays(filled):
    """On the parent of the deleted subtask's brother."""
    other = tasks.add_subtask(filled, filled.c, "other", NOW)["id"]
    before, after = changed(filled, CHANGES["subtask"])
    tracking.add_time(filled, other, 2 * MIN, NOW)
    ds = taken_back(before, after, filled.data)
    assert ds.tasks[other]["timeSpent"] == 2 * MIN
    assert ds.tasks[filled.c]["timeSpent"] == 7 * MIN


def test_the_timer_of_now_stays(filled):
    tracking.set_current(filled, filled.a)
    before, after = changed(filled, CHANGES["task"])
    # The change stopped it: taken back too.
    assert taken_back(before, after, filled.data).current_task_id() == filled.a
    tracking.set_current(filled, filled.b)
    assert taken_back(before, after, filled.data).current_task_id() == filled.b
    tracking.set_current(filled, None)
    assert taken_back(before, after, filled.data).current_task_id() is None


def test_what_was_wrong_before_the_undo_is_not_repaired(filled):
    """A repair would be one more change that Send Changes can't send."""
    before, after = changed(filled, CHANGES["task"])
    filled.tag_entities["TODAY"]["taskIds"].append("stale")
    ds = taken_back(before, after, filled.data)
    assert "stale" in ds.tag_entities["TODAY"]["taskIds"]


@pytest.mark.parametrize("seed", range(200))
def test_whatever_came_since_the_data_is_valid(filled, seed):
    """A change, edits and, every other time, a send that ends meanwhile."""
    rng = random.Random(seed)
    local, folder = copy.deepcopy(filled.data), Dataset(copy.deepcopy(filled.data))
    for _i in range(rng.randrange(4)):
        _anything(filled, rng)
    ids = set(filled.tasks)
    before, after = changed(filled, lambda ds: _anything(ds, rng))
    for _i in range(rng.randrange(1, 6)):
        _anything(filled, rng)
    now = filled.data
    if seed % 2:
        for _i in range(rng.randrange(1, 6)):
            _anything(folder, rng)
        before, after, now = (merge.onto_folder(local, folder.data, side)[0]
                              for side in (before, after, now))
    ds = taken_back(before, after, now)
    kept = [i for name in merge.ARCHIVES for i in ds.data[name]["task"]["entities"]]
    assert len(set(kept)) == len(kept) and not set(kept) & set(ds.tasks)
    assert not any(t.get("dueDay") and t.get("dueWithTime") for t in ds.tasks.values())
    assert places(ds.data) == {}
    # No task added since is lost.
    since = set(Dataset(now).tasks) - set(after["task"]["entities"]) - ids
    assert since <= set(ds.tasks) | set(kept)
    # Nothing since: exactly the data from before, the folder's edits in it.
    assert merge.take_back(before, after, after) == before


# --- the window -----------------------------------------------------------

def test_undo_after_a_send_keeps_what_the_desktop_did(page, monkeypatch):  # noqa: F811
    """A task is deleted while the send runs; the desktop had renamed it
    and another one."""
    window = page.window
    sent, deleted, renamed = _open_tasks(window)[:3]
    tasks.update(window.ds, sent, title="Sent")
    _desktop_title(page, deleted, "Desktop's newer title")
    _desktop_title(page, renamed, "Desktop too")
    toasts = []
    _during_the_send(monkeypatch, lambda: toasts.append(
        window.undoable("deleted", lambda: tasks.delete(window.ds, deleted))))
    page.send(wait=True)
    assert deleted not in window.ds.tasks
    assert window.ds.tasks[renamed]["title"] == "Desktop too"
    toasts[0].emit("button-clicked")
    folder = reader.read(page.folder).data
    assert window.ds.tasks[renamed]["title"] == "Desktop too"
    assert window.ds.tasks[deleted]["title"] == "Desktop's newer title"
    assert window.ds.tasks[sent]["title"] == "Sent"
    assert pending.count(folder, window.ds.data) == 0
    assert validate.problems(window.ds.data) == []


def test_undo_of_a_deletion_before_a_send(page):  # noqa: F811
    """A task that was never sent is deleted, then a send ends."""
    window = page.window
    sent, renamed = _open_tasks(window)[:2]
    new = tasks.add_task(window.ds, "Never sent", Context.today())["id"]
    toast = window.undoable("deleted", lambda: tasks.delete(window.ds, new))
    tasks.update(window.ds, sent, title="Sent")
    _desktop_title(page, renamed, "Desktop")
    page.send(wait=True)
    assert page.toasts == [("1 change sent", None)]
    toast.emit("button-clicked")
    assert window.ds.tasks[new]["title"] == "Never sent"
    assert window.ds.tasks[renamed]["title"] == "Desktop"
    assert window.ds.tasks[sent]["title"] == "Sent"
    assert validate.problems(window.ds.data) == []


def test_undo_keeps_the_timer_started_since(page):  # noqa: F811
    window = page.window
    deleted, timed = _open_tasks(window)[:2]
    toast = window.undoable("deleted", lambda: tasks.delete(window.ds, deleted))
    window.timer.toggle(timed)
    tasks.update(window.ds, timed, title="Edited since")
    toast.emit("button-clicked")
    assert deleted in window.ds.tasks
    assert window.timer.task_id == timed and window.timer._source is not None
    assert window.ds.tasks[timed]["title"] == "Edited since"


def test_each_undo_takes_back_its_own_change(page):  # noqa: F811
    window = page.window
    first, second = _open_tasks(window)[:2]
    one, two = [window.undoable("deleted", lambda i=i: tasks.delete(window.ds, i))
                for i in (first, second)]
    one.emit("button-clicked")
    assert first in window.ds.tasks and second not in window.ds.tasks
    one.emit("button-clicked")  # a second tap does nothing
    two.emit("button-clicked")
    assert {first, second} <= set(window.ds.tasks)


def test_an_import_leaves_nothing_to_undo(page):  # noqa: F811
    from journey_support import iterate
    window = page.window
    deleted = _open_tasks(window)[0]
    toast = window.undoable("deleted", lambda: tasks.delete(window.ds, deleted))
    dismissed = []
    toast.connect("dismissed", dismissed.append)
    # An older toast is still sliding out; libadwaita 1.5 aborts when the new
    # one is dismissed within that moment, faster than anyone can import.
    end = time.monotonic() + 1
    while time.monotonic() < end:
        iterate(1)
    page.read(wait=True)
    page.import_now()
    assert dismissed == [toast] and deleted in window.ds.tasks
    imported = copy.deepcopy(window.ds.data)
    toast.emit("button-clicked")
    assert window.ds.data == imported

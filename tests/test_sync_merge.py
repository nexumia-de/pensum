"""Edits made while Send Changes runs (#160, pensum.sync.merge): applied
again on top of the folder's data, with the running timer; what both
sides changed, added and deleted; the dataset stays valid whatever both
sides did. The folder is a local one and the edits are made from inside
`writer.send`: no real network, no real Super Productivity."""
import copy
import os
import random
import shutil
import threading
import time

import pytest

from pensum.store import (archive, contexts, menu_tree, notes, planning, sections, tasks,
                          tracking, validate)
from pensum.store.dataset import Context, Dataset
from pensum.sync import base as sync_base, merge, merge_places, pending, reader, writer
from pensum.sync.local import LocalFolder

from conftest import FIXTURES
from test_sync_write import _folder_op

NOW = 1_795_400_000_000
MIN = 60_000


@pytest.fixture
def start(tmp_path):
    """Two lists, a tag, a parent with a subtask, a note and a section."""
    shutil.copy(FIXTURES / "sync" / "sync-data.json", tmp_path / "sync-data.json")
    ds = Dataset(reader.read(LocalFolder(tmp_path)).data)
    ds.home = contexts.add_project(ds, "Home")["id"]
    ds.garden = contexts.add_project(ds, "Garden")["id"]
    ds.tag = contexts.add_tag(ds, "Errand")["id"]
    ds.a, ds.b, ds.c = (tasks.add_task(ds, name, Context("project", ds.home), NOW)["id"]
                        for name in "abc")
    ds.sub = tasks.add_subtask(ds, ds.c, "sub", NOW)["id"]
    sections.add(ds, Context("project", ds.home), "Soon")
    notes.add(ds, ds.home, "note")
    assert validate.problems(ds.data) == []
    return ds


def both(ds):
    """A folder and a live copy of `ds`."""
    return Dataset(copy.deepcopy(ds.data)), Dataset(copy.deepcopy(ds.data))


def merged(start, folder, live):
    before = copy.deepcopy((start.data, folder.data, live.data))
    data, gone = merge.onto_folder(start.data, folder.data, live.data)
    assert (start.data, folder.data, live.data) == before
    assert validate.problems(data) == []
    return Dataset(data), gone


def test_without_edits_the_folder_is_taken_and_the_timer_stays(start):
    folder, live = both(start)
    tasks.update(folder, start.a, NOW + 1, title="Desktop")
    tracking.set_current(live, start.b)
    ds, gone = merged(start, folder, live)
    assert ds.current_task_id() == start.b and gone == []
    assert pending.count(folder.data, ds.data) == 0
    folder.data["task"]["currentTaskId"] = start.a  # the desktop's timer
    tracking.set_current(live, None)
    assert merged(start, folder, live)[0].current_task_id() is None


def test_edits_of_both_sides_stay(start):
    folder, live = both(start)
    tasks.update(folder, start.a, NOW + 1, title="Desktop title", notes="Desktop")
    theirs = tasks.add_task(folder, "From the desktop", Context("project", start.home), NOW)["id"]
    tasks.update(live, start.a, NOW + 2, title="Phone title")
    tasks.set_estimate(live, start.a, MIN, NOW + 2)
    mine = tasks.add_task(live, "From the phone", Context("project", start.home), NOW)["id"]
    tasks.delete(live, start.b)
    ds, gone = merged(start, folder, live)
    task = ds.tasks[start.a]
    assert (task["title"], task["notes"], task["timeEstimate"]) == ("Phone title", "Desktop", MIN)
    assert start.b not in ds.tasks and gone == []
    listed = ds.project_entities[start.home]["taskIds"]
    assert set(listed) == {mine, theirs, start.a, start.c} and len(listed) == 4


def test_time_of_both_sides_is_added_up(start):
    tracking.add_time(start, start.sub, 5 * MIN, NOW)
    folder, live = both(start)
    tracking.add_time(folder, start.sub, 2 * MIN, NOW)
    tracking.add_time(live, start.sub, MIN, NOW)
    ds, _gone = merged(start, folder, live)
    assert ds.tasks[start.sub]["timeSpent"] == ds.tasks[start.c]["timeSpent"] == 8 * MIN
    assert sum(ds.tasks[start.c]["timeSpentOnDay"].values()) == 8 * MIN


def test_the_order_of_a_list_moved_here_stays(start):
    folder, live = both(start)
    order = live.project_entities[start.home]["taskIds"]
    order.reverse()
    new = tasks.add_task(folder, "Desktop", Context("project", start.home), NOW, top=False)["id"]
    ds, _gone = merged(start, folder, live)
    found = ds.project_entities[start.home]["taskIds"]
    assert [i for i in found if i != new] == order and new in found


def test_a_task_the_desktop_deleted_stays_deleted_and_is_named(start):
    folder, live = both(start)
    tasks.delete(folder, start.a)
    tasks.delete(folder, start.b)
    tasks.update(live, start.a, NOW + 1, title="Edited too late")
    tracking.set_current(live, start.a)
    ds, gone = merged(start, folder, live)
    assert start.a not in ds.tasks and gone == [start.a]
    assert ds.current_task_id() is None


def test_what_was_added_to_something_deleted_is_kept(start):
    folder, live = both(start)
    tasks.delete(folder, start.c)
    contexts.delete_project(folder, start.garden)
    contexts.delete_tag(folder, start.tag)
    sub = tasks.add_subtask(live, start.c, "New subtask", NOW)["id"]
    task = tasks.add_task(live, "New in the garden", Context("project", start.garden), NOW)["id"]
    tagged = tasks.add_task(live, "New errand", Context("tag", start.tag), NOW)["id"]
    note = notes.add(live, start.garden, "New note")
    note = note["id"] if isinstance(note, dict) else note
    ds, _gone = merged(start, folder, live)
    inbox = ds.default_project_id()
    assert "parentId" not in ds.tasks[sub]
    assert sub in ds.project_entities[start.home]["taskIds"]
    assert task in ds.project_entities[inbox]["taskIds"]
    assert ds.tasks[tagged]["tagIds"] == []
    assert note in ds.project_entities[inbox]["noteIds"]


def test_a_day_finished_meanwhile_takes_the_desktops_edit_along(start):
    folder, live = both(start)
    tasks.update(folder, start.a, NOW + 1, title="Desktop title")
    tasks.set_done(live, start.a, True, NOW)
    archive.archive_tasks(live, [start.a], NOW)
    ds, gone = merged(start, folder, live)
    assert start.a not in ds.tasks and gone == []
    kept = {**ds.data["archiveYoung"]["task"]["entities"],
            **ds.data["archiveOld"]["task"]["entities"]}[start.a]
    assert kept["title"] == "Desktop title" and kept["isDone"] is True


def _finish(ds, task_id, now=NOW):
    tasks.set_done(ds, task_id, True, now)
    archive.archive_tasks(ds, [task_id], now)


def _archived(ds, task_id):
    """The archives that hold the task."""
    return [name for name in merge.ARCHIVES if task_id in ds.data[name]["task"]["entities"]]


def test_a_task_finished_on_both_sides_is_archived_once(start):
    tracking.add_time(start, start.a, 5 * MIN, NOW)
    folder, live = both(start)
    _finish(folder, start.a, NOW + 1)
    _finish(live, start.a, NOW + 2)
    ds, gone = merged(start, folder, live)
    (name,) = _archived(ds, start.a)
    assert ds.data[name]["task"]["entities"][start.a]["timeSpent"] == 5 * MIN and gone == []
    # The desktop has moved it on to its other archive.
    here, there = (folder.data[n]["task"] for n in (name, *(set(merge.ARCHIVES) - {name})))
    there["entities"][start.a] = here["entities"].pop(start.a)
    there["ids"].append(start.a)
    here["ids"].remove(start.a)
    assert len(_archived(merged(start, folder, live)[0], start.a)) == 1


def test_work_start_end_and_breaks_of_both_sides(start):
    folder, live = both(start)
    tracking.add_time(folder, start.a, 60 * MIN, NOW)
    tracking.add_time(live, start.a, MIN, NOW + 30 * MIN)
    day = start.today(NOW)
    for ds, count in ((folder, 2), (live, 1)):
        ds.data["timeTracking"]["project"][start.home][day].update(b=count, bt=count * MIN)
    ds, _gone = merged(start, folder, live)
    assert ds.data["timeTracking"]["project"][start.home][day] == {
        "s": NOW - 60 * MIN, "e": NOW + 30 * MIN, "b": 3, "bt": 3 * MIN}


def test_a_task_planned_on_both_sides_has_the_plan_made_here(start):
    folder, live = both(start)
    planning.schedule_time(folder, start.a, "2026-12-23", 9, 0, NOW)
    planning.schedule_day(live, start.a, "2026-12-24", NOW)
    ds, _gone = merged(start, folder, live)
    assert ds.tasks[start.a]["dueDay"] == "2026-12-24"
    assert "dueWithTime" not in ds.tasks[start.a]
    task = merged(start, live, folder)[0].tasks[start.a]
    assert "dueDay" not in task and task["dueWithTime"]


def places(data):
    """Where lists and tasks are, for those in more than one place."""
    return {item: found for item, found in merge_places.placed(data).items() if len(found) > 1}


def test_a_list_and_a_task_moved_on_both_sides_are_where_they_were_moved_here(start):
    home = Context("project", start.home)
    one, two = (menu_tree.add_folder(start, "project", name)["id"] for name in ("One", "Two"))
    first, second = (sections.add(start, home, name)["id"] for name in ("First", "Second"))
    folder, live = both(start)
    for ds, menu_folder, section in ((folder, one, first), (live, two, second)):
        menu_tree.move_to_folder(ds, "project", start.home, menu_folder)
        sections.place(ds, section, start.a)
    ds, _gone = merged(start, folder, live)
    assert places(ds.data) == {}
    assert menu_tree.folder_of(ds, "project", start.home) == two
    assert sections.section_of(ds, home, start.a)["id"] == second


def test_what_the_folder_had_wrong_is_not_a_change_to_send(start):
    """A stale id in Today's order and a list without `noteIds`: repaired
    here they would block the next send."""
    start.tag_entities["TODAY"]["taskIds"].append("stale")
    start.project_entities[start.garden].pop("noteIds", None)
    folder, live = both(start)
    tasks.update(live, start.a, NOW + 1, title="Phone title")
    ds, _gone = merged(start, folder, live)
    assert ds.tasks[start.a]["title"] == "Phone title"
    assert pending.changed_parts(folder.data, ds.data) == []
    assert pending.count(folder.data, ds.data) == 1


def _anything(ds, rng):
    """One random edit, as the pages make them."""
    top = [i for i, t in ds.tasks.items() if not t.get("parentId")]
    projects, tags = (list(ds.project_entities), [t["id"] for t in ds.tags()])
    own_projects = [i for i in projects if i != ds.default_project_id()]
    one = rng.choice(list(ds.tasks)) if ds.tasks else None
    edits = [lambda: tasks.add_task(ds, "new", Context("project", rng.choice(projects)), NOW),
             lambda: contexts.add_project(ds, "list"),
             lambda: sections.add(ds, Context("project", rng.choice(projects)), "section"),
             lambda: notes.add(ds, rng.choice(projects), "note"),
             lambda: menu_tree.add_folder(ds, "project", "folder")]
    folders = [i for i, _name, _depth in menu_tree.folders(ds, "project")]
    if folders:
        edits += [lambda: menu_tree.move_to_folder(ds, "project", rng.choice(projects),
                                                   rng.choice(folders + [None])),
                  lambda: menu_tree.delete_folder(ds, "project", rng.choice(folders))]
    if one:
        edits += [lambda: tasks.update(ds, one, title=str(rng.random())),
                  lambda: tasks.set_done(ds, one, rng.random() < .5, NOW),
                  lambda: tasks.delete(ds, one),
                  lambda: tasks.move_to_project(ds, one, rng.choice(projects), NOW),
                  lambda: tasks.set_backlog(ds, one, rng.random() < .5, NOW),
                  lambda: planning.schedule_day(ds, one, "2026-12-24", NOW),
                  lambda: planning.schedule_time(ds, one, "2026-12-23", 9, 0, NOW)]
        if not ds.tasks[one].get("subTaskIds"):  # a parent can't be timed
            edits.append(lambda: tracking.add_time(ds, one, MIN, NOW))
    task = ds.tasks[rng.choice(top)] if top else {}
    placed = Context("project", task.get("projectId"))
    if sections.of_context(ds, placed):
        source = sections.section_of(ds, placed, task["id"])
        edits += [lambda: sections.place(ds, rng.choice(sections.of_context(ds, placed))["id"],
                                         task["id"], None, source and source["id"]),
                  lambda: sections.delete(ds, sections.of_context(ds, placed)[0]["id"])]
    if top:
        edits += [lambda: tasks.add_subtask(ds, rng.choice(top), "sub", NOW),
                  lambda: archive.archive_tasks(ds, [rng.choice(top)], NOW)]
    if tags and top:
        edits += [lambda: tasks.set_tags(ds, rng.choice(top), [rng.choice(tags)], NOW),
                  lambda: contexts.delete_tag(ds, rng.choice(tags))]
    if own_projects:
        edits.append(lambda: contexts.delete_project(ds, rng.choice(own_projects)))
    rng.choice(edits)()


@pytest.mark.parametrize("seed", range(150))
def test_whatever_both_sides_did_the_data_is_valid(start, seed):
    rng = random.Random(seed)
    folder, live = both(start)
    for ds in (folder, live):
        for _i in range(rng.randrange(1, 9)):
            _anything(ds, rng)
        assert validate.problems(ds.data) == []
    ds, _gone = merged(start, folder, live)
    # Nothing added on either side is lost.
    archived = {i for name in merge.ARCHIVES for i in ds.data[name]["task"]["entities"]}
    for side in (folder, live):
        assert set(side.tasks) - set(start.tasks) <= set(ds.tasks) | archived
    # No task twice, none with two plans.
    kept = [i for name in merge.ARCHIVES for i in ds.data[name]["task"]["entities"]]
    assert len(set(kept)) == len(kept) and not set(kept) & set(ds.tasks)
    assert not any(t.get("dueDay") and t.get("dueWithTime") for t in ds.tasks.values())
    assert places(ds.data) == {}
    # Every task is on the list of its project.
    for task in ds.tasks.values():
        if not task.get("parentId") and task.get("projectId"):
            project = ds.project_entities[task["projectId"]]
            assert task["id"] in project["taskIds"] + project["backlogTaskIds"]
    # Only one side edited: exactly that side's data.
    assert merged(start, start, live)[0].data == live.data
    assert merged(start, folder, start)[0].data == folder.data


# --- the sync page --------------------------------------------------------

@pytest.fixture
def page(app, tmp_path):
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        pytest.skip("needs a display")
    from journey_support import fresh, iterate, window_with
    folder = tmp_path / "sync"
    shutil.copytree(FIXTURES / "sync", folder)
    window = window_with(app, tmp_path, fresh())
    window.settings.sync_kind = "local"
    window.settings.sync_local_path = str(folder)
    window.show_sync()
    iterate()
    page = window.nav.get_visible_page()
    page.read(wait=True)
    page.import_now()
    page.folder = LocalFolder(folder)
    page.toasts = []
    window.toast = lambda message, button=None: page.toasts.append((message, button))
    yield page
    window.close()
    iterate()


def _during_the_send(monkeypatch, edit):
    """`edit` runs after the folder was written, before the page goes on."""
    send = writer.send

    def slow(*args, **kwargs):
        result = send(*args, **kwargs)
        edit()
        return result

    monkeypatch.setattr(writer, "send", slow)


def _open_tasks(window):
    return [t["id"] for t in window.ds.tasks.values()
            if not t.get("isDone") and not t.get("parentId")]


def test_edits_and_the_timer_survive_a_send(page, monkeypatch):
    window = page.window
    sent, timed = _open_tasks(window)[:2]
    tasks.update(window.ds, sent, title="Sent")
    added = []

    def edit():
        window.timer.toggle(timed)
        tasks.update(window.ds, sent, title="Edited meanwhile")
        added.append(tasks.add_task(window.ds, "Added meanwhile", Context.today())["id"])
        window.changed()

    _during_the_send(monkeypatch, edit)
    page.send(wait=True)
    folder = reader.read(page.folder)
    assert folder.data["task"]["entities"][sent]["title"] == "Sent"
    assert page.toasts == [("1 change sent", None)]
    assert window.ds.tasks[sent]["title"] == "Edited meanwhile"
    assert added[0] in window.ds.tasks
    assert window.timer.task_id == timed and window.timer.unbooked_ms() >= 0
    assert window.timer._source is not None  # still counting
    assert validate.problems(window.ds.data) == []
    # Saved, and unsent: the base is what the folder has.
    assert added[0] in window.files.load().tasks
    base = sync_base.load(window.files, page.source_key)
    assert base.data == folder.data and base.sync_version == folder.sync_version
    assert pending.count(base.data, window.ds.data) >= 2
    assert page.status_row.get_title().endswith("changes not sent")


def test_the_window_can_be_used_while_the_thread_sends(page, monkeypatch):
    """The way the button does it: the send waits in its thread while the
    main loop runs and the user adds a task."""
    from journey_support import iterate
    window, send = page.window, writer.send
    started, go_on = threading.Event(), threading.Event()

    def slow(*args, **kwargs):
        started.set()
        assert go_on.wait(10)
        return send(*args, **kwargs)

    monkeypatch.setattr(writer, "send", slow)
    sent = _open_tasks(window)[0]
    tasks.update(window.ds, sent, title="Sent")
    page.send_button.emit("clicked")
    assert started.wait(10) and not page.send_button.get_sensitive()
    added = tasks.add_task(window.ds, "Added meanwhile", Context.today())["id"]
    window.changed()
    iterate()
    go_on.set()
    end = time.monotonic() + 10
    while not page.send_button.get_sensitive() and time.monotonic() < end:
        iterate()
    assert page.toasts == [("1 change sent", None)]
    found = reader.read(page.folder).data["task"]["entities"]
    assert found[sent]["title"] == "Sent" and added not in found
    assert added in window.ds.tasks


def test_an_edit_made_meanwhile_goes_out_with_the_next_send(page, monkeypatch):
    window = page.window
    first, second = _open_tasks(window)[:2]
    tasks.update(window.ds, first, title="First send")
    with monkeypatch.context() as patch:
        _during_the_send(patch, lambda: tasks.update(window.ds, second, title="Second send"))
        page.send(wait=True)
    assert page.status_row.get_title() == "1 change not sent"
    page.send(wait=True)
    found = reader.read(page.folder).data["task"]["entities"]
    assert (found[first]["title"], found[second]["title"]) == ("First send", "Second send")
    assert page.status_row.get_title() == "All changes sent"


def _desktop_title(page, task_id, title):
    _folder_op(page.folder, {"a": "HU", "d": task_id, "ds": [task_id], "p": {
        "actionPayload": {"task": {"id": task_id, "changes": {"title": title}}},
        "entityChanges": []}})


def test_undo_of_a_conflict_keeps_the_newer_edit(page, monkeypatch):
    """Title and notes conflict; the title is changed again meanwhile."""
    window = page.window
    task_id = _open_tasks(window)[0]
    tasks.update(window.ds, task_id, title="Phone", notes="Phone notes")
    _desktop_title(page, task_id, "Desktop")
    _during_the_send(monkeypatch, lambda: tasks.update(window.ds, task_id, title="Phone, newer"))
    page.send(wait=True)
    (message, (_label, undo)), = page.toasts
    assert message == "1 conflict not sent"
    assert window.ds.tasks[task_id]["title"] == "Phone, newer"
    assert window.ds.tasks[task_id].get("notes") != "Phone notes"
    undo()
    task = window.ds.tasks[task_id]
    assert (task["title"], task["notes"]) == ("Phone, newer", "Phone notes")


def test_a_task_edited_meanwhile_but_deleted_on_the_desktop_is_told(page, monkeypatch):
    window = page.window
    sent, gone = _open_tasks(window)[:2]
    deleted = copy.deepcopy(window.ds.tasks[gone])
    tasks.update(window.ds, sent, title="Sent")
    _folder_op(page.folder, {"a": "HD", "o": "DEL", "d": gone, "ds": [gone], "p": {
        "actionPayload": {"task": deleted}, "entityChanges": []}})
    _during_the_send(monkeypatch, lambda: tasks.update(window.ds, gone, title="Too late"))
    page.send(wait=True)
    assert gone not in window.ds.tasks
    assert reader.read(page.folder).data["task"]["entities"][sent]["title"] == "Sent"
    assert page.toasts == [("1 conflict not sent", None)]

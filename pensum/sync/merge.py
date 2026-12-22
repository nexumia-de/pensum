"""Day Planner's edits made while Send Changes ran, applied again on top
of the folder's data it takes afterwards (#160, pensum.ui.sync_send): a
three-way merge of `start` (Day Planner's data when the send began),
`folder` (the folder's data after it) and `live` (Day Planner's data
now).

- What only one side changed is taken from that side. Changed on both,
  the live value wins (it is the newest edit); objects are merged key by
  key, lists of ids entry by entry, tracked time is added up. When a
  task is planned (day, time, reminder) is one value, as is the menu
  folder a list is in and the section a task is in.
- Deleted on either side stays deleted, as for a conflicting send
  (#153): `gone` names the tasks edited here that the folder no longer
  has. What was *added* on one side is never lost: a new task whose
  list or parent the other side deleted goes to the default list, or
  becomes a task of its own.
- The running timer is this device's only and stays, unless its task
  can't be timed any more.
- The result refers to nothing missing (pensum.store.validate). What
  the folder's data already had wrong stays as it is: a repair would be
  a change that Send Changes can't send.

The same merge takes back one change (`take_back`, the Undo of
pensum.ui.undo, #162).
No GTK."""
import copy
import json

from pensum.store import tasks as store_tasks
from pensum.store.dataset import Dataset
from pensum.sync import merge_places, pending

_MISSING = object()
ARCHIVES = ("archiveYoung", "archiveOld")
_PLAN = ("dueDay", "dueWithTime", "remindAt")


def onto_folder(start, folder, live):
    """(the merged dataset, [ids of tasks edited in `live` that `folder`
    no longer has]). The arguments stay as they are."""
    merged = _merged(start, folder, live, folder)
    _keep_timer(Dataset(merged), live)
    before, now = start["task"]["entities"], live["task"]["entities"]
    gone = [i for i in now if i in before and i not in folder["task"]["entities"]
            and pending.own(now[i]) != pending.own(before[i])]
    return merged, gone


def take_back(before, after, now):
    """`now` without one change: `before` and `after` are the data right
    before and after it. What was changed since stays, also where the
    change had touched it. The timer goes on as it is now; only one the
    change itself stopped runs again, when none was started since. The
    arguments stay as they are."""
    merged = _merged(after, before, now, now)
    timer = before if _timer(now) == _timer(after) else now
    _keep_timer(Dataset(merged), timer)
    return merged


def _merged(start, folder, live, present):
    """The three-way merge; `present` is the side whose own faults stay
    as they are."""
    merged = copy.deepcopy(_merge(_shared(start), folder, _shared(live)))
    if _shared(start) == _shared(live):
        return merged
    _keep_plans(merged, start, folder, live)
    _update_archived(merged, start, folder, live)
    merge_places.keep(merged, start, live, present)
    _mend(Dataset(merged), present)
    mended = copy.deepcopy(present)
    _mend(Dataset(mended), present)
    if mended != present:  # not our repair to make
        merged = copy.deepcopy(_merge(mended, present, merged))
    return merged


def _shared(data):
    """`data` without what is kept on this device only."""
    return {name: pending.without_local(slice_, name) for name, slice_ in data.items()}


# --- merging values ------------------------------------------------------

def _merge(start, folder, live, combine=None):
    if live == start:
        return folder
    if folder in (start, live):
        return live
    if isinstance(folder, dict) and isinstance(live, dict):
        return _merge_dicts(start if isinstance(start, dict) else {}, folder, live,
                            combine or _COMBINE)
    if isinstance(folder, list) and isinstance(live, list):
        return _merge_lists(start if isinstance(start, list) else [], folder, live)
    return live


def _merge_dicts(start, folder, live, combine):
    found = {}
    for key in list(folder) + [k for k in live if k not in folder]:
        was, theirs, mine = (side.get(key, _MISSING) for side in (start, folder, live))
        if mine is _MISSING:
            if was is _MISSING:
                found[key] = theirs
        elif theirs is _MISSING:
            # An object (a task, a list) the folder deleted stays deleted;
            # a plain field it dropped keeps its new value.
            if was is _MISSING or (mine != was and not isinstance(mine, dict)):
                found[key] = mine
        elif key in combine:
            found[key] = combine[key](was, theirs, mine)
        else:
            found[key] = _merge(was, theirs, mine,
                                _COMBINE_SPANS if key == "timeTracking" else combine)
    return found


def _added_up(start, folder, live):
    base = 0 if start is _MISSING else start or 0
    return max(0, (folder or 0) + (live or 0) - base)


def _merge_days(start, folder, live):
    start = {} if start is _MISSING else start or {}
    folder, live = folder or {}, live or {}
    days = {day: _added_up(start.get(day), folder.get(day), live.get(day))
            for day in list(folder) + [d for d in live if d not in folder]}
    return {day: ms for day, ms in days.items() if ms}


# Fields that hold a sum or a limit of both sides, not one side's value.
_COMBINE = {"timeSpent": _added_up, "timeSpentOnDay": _merge_days}
# A day of `timeTracking`: work start and end, breaks and their time.
_COMBINE_SPANS = {"s": lambda _start, *both: min(filter(None, both), default=None),
                  "e": lambda _start, *both: max(filter(None, both), default=None),
                  "b": _added_up, "bt": _added_up}


def _entry_key(entry):
    if isinstance(entry, dict) and "id" in entry:
        return json.dumps([entry.get("k"), entry["id"]])
    return json.dumps(entry, sort_keys=True)


def _merge_lists(start, folder, live):
    """Entries added or removed on either side; the order of the side that
    moved entries (live before folder), the other side's new entries after
    the entry they followed there."""
    was, theirs, mine = ({_entry_key(e): e for e in side} for side in (start, folder, live))
    if len(theirs) != len(folder) or len(mine) != len(live):
        return live  # values, not a list of entries
    kept = {k for k in theirs if k in mine or k not in was} | {k for k in mine if k not in was}
    moved = [k for k in was if k in mine] != [k for k in mine if k in was]
    first, second = (mine, theirs) if moved else (theirs, mine)
    order, previous = [k for k in first if k in kept], None
    for key in second:
        if key not in kept:
            continue
        if key not in first:
            order.insert(order.index(previous) + 1 if previous is not None else 0, key)
        previous = key
    return [_merge(was.get(k, _MISSING), theirs[k], mine[k]) if k in theirs and k in mine
            else theirs.get(k, mine.get(k)) for k in order]


# --- keeping the dataset consistent --------------------------------------

def _keep_plans(merged, start, folder, live):
    """A task planned anew here keeps that plan whole: a day chosen here
    beside a time chosen on the desktop would be two plans."""
    before, theirs = start["task"]["entities"], folder["task"]["entities"]
    for task_id, task in live["task"]["entities"].items():
        was, found = before.get(task_id), merged["task"]["entities"].get(task_id)
        if was and found and task_id in theirs and any(
                task.get(k) != was.get(k) for k in _PLAN):
            for key in _PLAN:
                found.pop(key, None)
                if key in task:
                    found[key] = task[key]


def _update_archived(merged, start, folder, live):
    """A task finished here meanwhile (Finish Day) takes the folder's
    changes of it along into the archive; finished on both sides it is
    one task, in the folder's archive."""
    theirs = folder["task"]["entities"]
    for task_id, was in start["task"]["entities"].items():
        if task_id in live["task"]["entities"]:
            continue
        here, there = _archive_with(live, task_id), _archive_with(folder, task_id)
        if not here or not (there or task_id in theirs):
            continue
        task = _merge(was, folder[there]["task"]["entities"][task_id] if there
                      else theirs[task_id], live[here]["task"]["entities"][task_id])
        for name in ARCHIVES:
            merged[name]["task"]["entities"].pop(task_id, None)
        merged[there or here]["task"]["entities"][task_id] = copy.deepcopy(task)


def _archive_with(data, task_id):
    return next((name for name in ARCHIVES if task_id in data[name]["task"]["entities"]), None)


def _mend(ds, present):
    """What one side added to or left in something the other deleted, and
    a task both sides moved; `present` as in `_merged`."""
    data, tasks, projects = ds.data, ds.tasks, ds.project_entities
    present_tasks = present["task"]["entities"]
    for slice_ in [s for s in data.values() if isinstance(s, dict)] + [
            data[name]["task"] for name in ARCHIVES]:
        if isinstance(slice_.get("ids"), list) and isinstance(slice_.get("entities"), dict):
            entities = slice_["entities"]
            ids = [i for i in slice_["ids"] if i in entities]
            known = set(ids)
            slice_["ids"] = ids + [i for i in entities if i not in known]
    default = ds.default_project_id()
    for task in tasks.values():
        _mend_task(ds, task, default)
    changed = [i for i in tasks if tasks[i] != present_tasks.get(i)]
    for task_id in changed:
        for sub in ds.subtasks(tasks[task_id]):
            if tasks[task_id].get("projectId"):
                sub["projectId"] = tasks[task_id]["projectId"]
    for kind in ("note", "taskRepeatCfg"):
        for entity in data[kind]["entities"].values():
            if entity.get("projectId") and entity["projectId"] not in projects:
                entity["projectId"] = default
    listed = {i for p in present["project"]["entities"].values()
              for i in (p.get("taskIds") or []) + (p.get("backlogTaskIds") or [])}
    _mend_lists(ds, listed | set(changed))
    for parent_id in {tasks[i].get("parentId") for i in changed} | {
            i for i in changed if tasks[i].get("subTaskIds")}:
        store_tasks.recalc_parent(ds, parent_id)


def _mend_task(ds, task, default):
    if task.get("parentId") and task["parentId"] not in ds.tasks:
        del task["parentId"]
    if any(i not in ds.tag_entities for i in task.get("tagIds") or ()):
        task["tagIds"] = [i for i in task["tagIds"] if i in ds.tag_entities]
    if task.get("projectId") and task["projectId"] not in ds.project_entities or not (
            task.get("projectId") or task.get("parentId") or task.get("tagIds")):
        task["projectId"] = default
    if task.get("repeatCfgId") and task["repeatCfgId"] not in ds.data["taskRepeatCfg"]["entities"]:
        del task["repeatCfgId"]
    if task.get("subTaskIds"):
        task["subTaskIds"] = [i for i in task["subTaskIds"]
                              if (ds.tasks.get(i) or {}).get("parentId") == task["id"]]


def _mend_lists(ds, expected):
    """`expected`: the tasks that must be on their project's list."""
    tasks, notes = ds.tasks, ds.data["note"]["entities"]
    for project in ds.project_entities.values():
        listed = set()
        for key in ("taskIds", "backlogTaskIds"):
            project[key] = [i for i in project.get(key) or () if i not in listed
                            and (tasks.get(i) or {}).get("projectId") == project["id"]]
            listed |= set(project[key])
        project["taskIds"] += [
            i for i, t in tasks.items() if t.get("projectId") == project["id"]
            and not t.get("parentId") and i not in listed and i in expected]
        note_ids = [i for i in project.get("noteIds") or ()
                    if (notes.get(i) or {}).get("projectId") == project["id"]]
        project["noteIds"] = note_ids + [i for i, n in notes.items() if i not in note_ids
                                         and n.get("projectId") == project["id"]]
    for tag in ds.tag_entities.values():
        tag["taskIds"] = [i for i in tag.get("taskIds") or () if i in tasks]
    ds.data["note"]["todayOrder"] = [i for i in ds.data["note"]["todayOrder"] if i in notes]
    sections = ds.data["section"]
    for section_id, section in list(sections["entities"].items()):
        if section.get("contextType") == "PROJECT" \
                and section.get("contextId") not in ds.project_entities:
            del sections["entities"][section_id]
        else:
            section["taskIds"] = [
                i for i in section.get("taskIds") or () if i in tasks and (
                    section.get("contextType") != "PROJECT"
                    or tasks[i].get("projectId") == section["contextId"])]
    sections["ids"] = [i for i in sections["ids"] if i in sections["entities"]]


def _timer(data):
    return [data["task"].get(key) for key in pending.LOCAL_ONLY["task"]]


def _keep_timer(ds, live):
    state = ds.data["task"]
    for key in pending.LOCAL_ONLY["task"]:
        state.pop(key, None)
        if key in live["task"]:
            task_id = live["task"][key]
            state[key] = task_id if task_id in ds.tasks else None
    # As pensum.store.tracking.set_current: neither a parent nor a done task.
    current = ds.tasks.get(state.get("currentTaskId")) or {}
    if current.get("subTaskIds") or current.get("isDone"):
        state["currentTaskId"] = None

"""What Day Planner changed since it last imported from or sent to the
sync folder (the base, pensum.sync.base), for the sync page (#130): how
many changes are not sent yet (its status line and the warning before an
import replaces them) and, in the user's words, the parts Send Changes
can't send one by one yet. No GTK."""
from pensum.i18n import N_, _

# Kept on this device only, never a change to send (pensum.sync.writer).
LOCAL_ONLY = {"task": ("currentTaskId", "lastCurrentTaskId")}
# Change along with an edit; alone (an edit taken back) nothing to send.
FOLLOWS = ("modified", "doneOn")

_PARTS = {
    "archiveYoung": N_("finished days"), "archiveOld": N_("finished days"),
    "planner": N_("planned days"), "menuTree": N_("menu folders"),
    "project": N_("lists"), "tag": N_("lists"),
    "timeTracking": N_("tracked time"), "taskRepeatCfg": N_("repeating tasks"),
    "note": N_("notes"), "section": N_("sections"), "reminders": N_("reminders"),
    "simpleCounter": N_("counters"), "metric": N_("daily summaries"),
    "globalConfig": N_("settings"),
}
_FIELDS = {
    "timeSpent": N_("tracked time"), "timeSpentOnDay": N_("tracked time"),
    "tagIds": N_("lists"), "projectId": N_("lists"),
    "parentId": N_("subtasks"), "subTaskIds": N_("subtasks"),
    "dueDay": N_("planned days"), "dueWithTime": N_("planned days"),
    "remindAt": N_("reminders"), "reminderId": N_("reminders"),
    "attachments": N_("attachments"), "repeatCfgId": N_("repeating tasks"),
}
OTHER_DATA = N_("other data")
OTHER_TASK_DETAILS = N_("other task details")
TASKS_ADDED_OR_DELETED = N_("new or deleted tasks")


def without_local(slice_, name):
    if not isinstance(slice_, dict):
        return slice_
    return {k: v for k, v in slice_.items() if k not in LOCAL_ONLY.get(name, ())}


def part_name(name):
    """A slice of the dataset in the user's words."""
    return _(_PARTS.get(name, OTHER_DATA))


def field_names(fields):
    """Task fields in the user's words, each once."""
    return list(dict.fromkeys(_(_FIELDS.get(f, OTHER_TASK_DETAILS)) for f in sorted(fields)))


def changed_parts(base, local):
    """The slices other than tasks that differ, by name."""
    return [name for name in sorted(set(base) | set(local)) if name != "task"
            and without_local(base.get(name), name) != without_local(local.get(name), name)]


def own(task):
    """A task without what only follows an edit."""
    return task and {k: v for k, v in task.items() if k not in FOLLOWS}


def count(base, local):
    """Unsent changes: each task added, deleted or changed, and each other
    part (lists, planned days, …) that changed."""
    before = base.get("task", {}).get("entities") or {}
    after = local.get("task", {}).get("entities") or {}
    tasks = sum(1 for i in set(before) | set(after) if own(before.get(i)) != own(after.get(i)))
    parts = {_PARTS.get(name, name) for name in changed_parts(base, local)}
    return tasks + len(parts)

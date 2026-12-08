"""Today's step on the Journeys home (#117): the growing stage's task as
the same row as in the task lists, under the growing card, so the daily
tick needs one tap where Day Planner opens. It is the same task, ticked
the same way, so QuestArc's data does not change; once ticked, the row
says "Done today" until the day ends."""
from gi.repository import Gtk

from pensum.game import stages
from pensum.i18n import _
from pensum.store.repeat import instances


def _due_day(ds, task):
    if task.get("dueDay"):
        return task["dueDay"]
    return ds.today(task["dueWithTime"]) if task.get("dueWithTime") else None


def todays_tasks(ds, view):
    """Ids of the active journey's tasks for today, oldest first: the live
    instances of the rule bound to the growing stage that are open and due
    by today (or have no day), or were ticked off today. Empty while the
    journey is paused or its stage has no live rule."""
    run = (view or {}).get("active")
    if not run or run.get("paused"):
        return []
    station = run["stations"][run["position"]["stage"]]
    if station.get("state") not in ("current", "met"):
        return []
    today = ds.today()
    cfg = stages.rule_of_stage(ds, run["runId"], station["stageId"], today)
    if not cfg:
        return []
    found = []
    for task in instances.live_instances(ds, cfg["id"]):
        if task.get("isDone"):
            keep = bool(task.get("doneOn")) and ds.today(task["doneOn"]) == today
        else:
            due = _due_day(ds, task)
            keep = due is None or due <= today
        if keep:
            found.append(task)
    found.sort(key=lambda task: task.get("created") or 0)
    return [task["id"] for task in found]


def done_today(task):
    return _("Done today") if task.get("isDone") else ""


class TodayStep(Gtk.ListBox):
    """The rows of today's step; hidden when there is none."""

    def __init__(self, window, task_ids):
        from pensum.ui.task_row import TaskRow
        super().__init__(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"],
                         visible=bool(task_ids))
        self.update_property([Gtk.AccessibleProperty.LABEL], [_("Today’s Step")])
        self.rows = [TaskRow(window, task_id, context_label=done_today) for task_id in task_ids]
        for row in self.rows:
            self.append(row)

    def focus_check(self, task_id):
        """Give the keyboard focus to a row's check button (after the home
        was rebuilt by its own tick)."""
        for row in self.rows:
            if row.task_id == task_id:
                return row.check.grab_focus()
        return False

    def tick(self):
        for row in self.rows:
            row.refresh()

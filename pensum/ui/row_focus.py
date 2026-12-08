"""Where the keyboard focus goes when ticking a task rebuilds its list:
never to a text field, which on the phone opens the on-screen keyboard
(#121). It stays on the task's row if the row kept its place, else it
goes to the row that took its place: the next one, or the previous one
at the end of the list."""
from gi.repository import Adw

from pensum.ui import scroll


def _rows_of(listbox):
    child = listbox.get_first_child() if listbox else None
    while child is not None:
        if hasattr(child, "task_id"):
            yield child
        child = child.get_next_sibling()


def _neighbours(row):
    """Task ids of the rows after `row` in its list, nearest first, then
    of the rows before it, nearest first."""
    ids = [r.task_id for r in _rows_of(row.get_parent())]
    at = ids.index(row.task_id)
    return ids[at + 1:] + ids[:at][::-1]


def _place(row):
    """The task ids right before and right after `row` in its list."""
    ids = [r.task_id for r in _rows_of(row.get_parent())]
    at = ids.index(row.task_id)
    return (ids[at - 1] if at else None, ids[at + 1] if at + 1 < len(ids) else None)


def _shown_rows(widget):
    child = widget.get_first_child()
    while child is not None:
        if hasattr(child, "task_id") and isinstance(child, Adw.ActionRow):
            yield child
        else:
            yield from _shown_rows(child)
        child = child.get_next_sibling()


def keep(row, change):
    """Run `change`, which rebuilds the rows of the page `row` is on, and
    keep the keyboard focus in the list if `row` held it (or nothing did).
    Pages that keep the focus themselves (no `focus_row`) are left alone."""
    window = row.window
    page = row.get_ancestor(Adw.NavigationPage)
    focus = window.get_focus()
    held = focus is None or focus is row or focus.is_ancestor(row)
    if page is None or not hasattr(page, "focus_row") or not held or row.get_parent() is None:
        change()
        return
    place, nearby = _place(row), _neighbours(row)
    change()
    rows = {r.task_id: r for r in _shown_rows(page)}
    same = rows.get(row.task_id)
    if same is not None and _place(same) == place:
        target = same
    else:
        target = next((rows[i] for i in nearby if i in rows), same)
    if target is not None:
        scroll.focus_in_place(target)
    else:
        window.set_focus(None)

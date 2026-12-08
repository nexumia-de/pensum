"""Where the keyboard focus goes when ticking a task rebuilds its list:
never to a text field, which on the phone opens the on-screen keyboard
(#121). It stays on the task's row if the row kept its place, else it
goes to the row that took its place: the next one, or the previous one
at the end of the list. When that list is left empty, it goes to the
nearest row on the page."""
from gi.repository import Adw, Gdk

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
    """The task rows in `widget` in page order, without those in a hidden
    part (a collapsed section, an empty list)."""
    child = widget.get_first_child()
    while child is not None:
        if child.get_visible() and child.get_child_visible():
            if hasattr(child, "task_id") and isinstance(child, Adw.ActionRow):
                yield child
            else:
                yield from _shown_rows(child)
        child = child.get_next_sibling()


def _page_neighbours(page, row):
    """Task ids of the rows shown after `row` on the page, nearest first,
    then of the rows before it, nearest first."""
    ids = [r.task_id for r in _shown_rows(page)]
    at = ids.index(row.task_id) if row.task_id in ids else len(ids)
    return ids[at + 1:] + ids[:at][::-1]


def _unfocus_after_move(window):
    """GTK moves the focus away from a destroyed focused widget only at the
    next layout, to the next focusable widget, which can be the add field:
    drop the focus once that frame is drawn."""
    clock = window.get_frame_clock()
    if clock is None:
        window.set_focus(None)
        return
    handler = None

    def after_paint(clock):
        clock.disconnect(handler)
        window.set_focus(None)

    handler = clock.connect("after-paint", after_paint)
    clock.request_phase(Gdk.FrameClockPhase.AFTER_PAINT)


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
    place, nearby = _place(row), _neighbours(row) + _page_neighbours(page, row)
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
        _unfocus_after_move(window)

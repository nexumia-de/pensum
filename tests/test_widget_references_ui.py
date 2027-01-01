"""Handlers that watch their widget without keeping it still find it while
it is shown (#214): in the GNOME 51 runtime a widget's Python object goes
as soon as no Python code refers to it, and a weakref.ref() of it is dead
then. Each test therefore drops the references the app has to the widget
before it uses the handler. On Ubuntu's PyGObject they pass with
weakref.ref() too; they prove something only in the shipped runtime
(docs/dev-environment.md). The drag's signals are emitted here, no pointer
moves. Needs a display."""
import gc
import os
from types import SimpleNamespace

import pytest

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    pytest.skip("needs a display", allow_module_level=True)

from journey_support import iterate, window_with  # noqa: E402
from gi.repository import Adw, Gdk, Gtk  # noqa: E402

from pensum import demo  # noqa: E402
from pensum.store import sections  # noqa: E402
from pensum.store.dataset import Context  # noqa: E402
from pensum.ui import row_drag  # noqa: E402
from pensum.ui.journey.base import listen  # noqa: E402

GARDEN = Context("project", "demo-garden")


def controller(widget, kind):
    return next(c for c in widget.observe_controllers() if isinstance(c, kind))


def drag_and_drop(source, target):
    """Drag with the controller `source` and drop on `target`; nobody holds
    the widgets they are on."""
    gc.collect()
    assert isinstance(source.emit("prepare", 5, 5), Gdk.ContentProvider)
    source.emit("drag-begin", None)
    assert target.emit("motion", 5, 5) == Gdk.DragAction.MOVE
    assert target.emit("drop", "", 5, 5)
    source.emit("drag-end", None, False)
    iterate()


def test_a_row_of_a_list_is_dragged_onto_another(app, tmp_path):
    window = window_with(app, tmp_path, demo.create())
    window.show_list(GARDEN)
    iterate()
    page = window.list_page
    ids = [row.task_id for row in page.rows]
    source = controller(page.rows[0], Gtk.DragSource)
    target = controller(page.rows[2], Gtk.DropTarget)
    page.rows.clear()
    drag_and_drop(source, target)
    assert [row.task_id for row in page.rows] == [ids[1], ids[2], ids[0]] + ids[3:]


def test_a_subtask_is_dragged_onto_another(app, tmp_path):
    window = window_with(app, tmp_path, demo.create())
    parent = next(t for t in window.ds.tasks.values() if len(t.get("subTaskIds", ())) >= 2)
    subs = list(parent["subTaskIds"])
    window.show_task(parent["id"])
    iterate()
    page = window.nav.get_visible_page()
    source = controller(page.sub_rows[-1], Gtk.DragSource)
    target = controller(page.sub_rows[0], Gtk.DropTarget)
    page.sub_rows.clear()
    drag_and_drop(source, target)
    assert parent["subTaskIds"] == [subs[-1]] + subs[:-1]


def test_a_row_is_dragged_onto_a_sections_header(app, tmp_path):
    ds = demo.create()
    section_id = sections.add(ds, GARDEN, "Later")["id"]
    window = window_with(app, tmp_path, ds)
    window.show_list(GARDEN)
    iterate()
    page = window.list_page
    dragged = page.rows[0].task_id
    source = controller(page.rows[0], Gtk.DragSource)
    target = controller(page.section_groups[0].get_first_child(), Gtk.DropTarget)
    page.rows.clear()
    page.section_groups.clear()
    drag_and_drop(source, target)
    assert window.ds.data["section"]["entities"][section_id]["taskIds"] == [dragged]


class Page(Adw.NavigationPage):
    """A page nothing in Python refers to: the app's own ones are held by
    their buttons' handlers."""

    def __init__(self, window):
        super().__init__(title="0", tag="page")
        self.window = window
        listen(self, self.count)

    def count(self):
        self.set_title(str(int(self.get_title()) + 1))


def change(journeys):
    gc.collect()
    for listener in list(journeys.listeners):
        listener()


def test_a_page_follows_the_game_view_until_it_is_closed():
    nav, journeys = Adw.NavigationView(), SimpleNamespace(listeners=[])
    nav.add(Adw.NavigationPage(title="Start", tag="start"))
    nav.push(Page(SimpleNamespace(nav=nav, journeys=journeys)))
    change(journeys)
    change(journeys)
    assert nav.get_visible_page().get_title() == "2"
    nav.pop()
    change(journeys)
    assert journeys.listeners == []

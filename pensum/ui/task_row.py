"""One task in a list: a check button to mark it done, the title with its
time and subtask summary, a button to start or stop its timer, and the
row menu that moves it."""
from gi.repository import Adw, Gdk, Gio, GLib, Gtk
from phosh_toolkit.widgets import weakly

from pensum import duration
from pensum.day_text import day_label
from pensum.i18n import N_, _
from pensum.ui import row_drag
from pensum.ui.handlers import calls


PRIORITY_NAMES = {1: N_("Low priority"), 2: N_("Medium priority"), 3: N_("High priority")}


def summary(ds, task, today, running_ms=0):
    """"25m / 1h · 2 of 3 subtasks · Garden": what the row's subtitle says."""
    from pensum.store.tasks import priority_level
    parts = []
    level = priority_level(task)
    if level:
        parts.append(_(PRIORITY_NAMES[level]))
    if task.get("dueWithTime") and not task.get("isDone"):
        from datetime import datetime
        clock = datetime.fromtimestamp(task["dueWithTime"] / 1000).strftime("%H:%M")
        parts.append(_("At {time}").format(time=clock))
    planned = ds.planned_day(task) if not task.get("isDone") else None
    if planned and planned > today:
        parts.append(_("Planned {date}").format(
            date=day_label(planned, today)))
    from pensum.store.tasks import deadline_day
    deadline = deadline_day(ds, task) if not task.get("isDone") else None
    if deadline:
        if deadline < today:
            parts.append(_("Deadline passed"))
        elif deadline == today:
            parts.append(_("Deadline today"))
        else:
            parts.append(_("Deadline {date}").format(
                date=day_label(deadline, today)))
    spent = task.get("timeSpent", 0) + running_ms
    estimate = task.get("timeEstimate", 0)
    if spent and estimate:
        parts.append(f"{duration.format_spent(spent)} / {duration.format_short(estimate)}")
    elif spent:
        parts.append(duration.format_spent(spent))
    elif estimate:
        parts.append(_("{time} estimated").format(time=duration.format_short(estimate)))
    subs = ds.subtasks(task)
    if subs:
        done = sum(1 for s in subs if s.get("isDone"))
        parts.append(_("{done} of {total} subtasks").format(done=done, total=len(subs)))
    return " · ".join(parts)


SUBTASK_INDENT = 24  # px a subtask's row is indented under its parent's

MOVES = ((N_("Move to Top"), "top", -10_000), (N_("Move Up"), "up", -1),
         (N_("Move Down"), "down", 1), (N_("Move to Bottom"), "bottom", 10_000))


def _take_off(popover, _row):
    """Once its menu closed. The menu's action runs after that and may take
    the row away: the idle callback holds `_row` until then."""
    if popover.get_parent() is not None and not popover.get_visible():
        popover.unparent()
    return GLib.SOURCE_REMOVE


class TaskRow(Adw.ActionRow):
    def __init__(self, window, task_id, context_label=None, context=None):
        """`context` is the list the row is in; None for a subtask row."""
        super().__init__(activatable=True, title_lines=2, subtitle_lines=2)
        self.window = window
        self.task_id = task_id
        self.context_label = context_label
        self.context = context
        # Set by the list page for the rows of its open tasks, which move
        # between the list's sections.
        self.in_main_list = False
        self._add_move_menu()
        self.check = Gtk.CheckButton(valign=Gtk.Align.CENTER)
        self.check.add_css_class("selection-mode")
        self._check_handler = self.check.connect("toggled", weakly(self._on_done))
        self.add_prefix(self.check)
        self.play = Gtk.Button(valign=Gtk.Align.CENTER)
        self.play.add_css_class("flat")
        self.play.add_css_class("circular")
        self.play.connect("clicked", weakly(self._on_play))
        self.add_suffix(self.play)
        self.connect("activated", lambda *_: window.show_task(task_id))
        self.refresh()

    def _add_move_menu(self):
        """The row menu (long press, right click, Menu key) and Alt+Up/Down
        reorder the task; so does dragging the row."""
        group = Gio.SimpleActionGroup()
        menu = Gio.Menu()
        self.move_actions = []
        for label, name, offset in MOVES:
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", calls(self.move, offset))
            group.add_action(action)
            self.move_actions.append(action)
            menu.append(_(label), f"row.{name}")
        self._add_section_menu(group, menu)
        self.backlog_action = Gio.SimpleAction.new("backlog", None)
        self.backlog_action.connect("activate", weakly(self._on_backlog))
        group.add_action(self.backlog_action)
        if self.context is not None and self.context.kind == "project":
            section = Gio.Menu()
            section.append(_("Move to Backlog / List"), "row.backlog")
            menu.append_section(None, section)
        self.insert_action_group("row", group)
        self.popover = Gtk.PopoverMenu(menu_model=menu, has_arrow=True)
        # On the row only while it is open (show_menu): GTK does not take a
        # popover off a row that is freed, and one left there crashes. The
        # list may be filled anew while the menu is open.
        self.popover.connect("closed", lambda popover: GLib.idle_add(
            _take_off, popover, popover.get_parent()))
        self.connect("destroy", lambda *_, popover=self.popover:
                     popover.get_parent() is not None and popover.unparent())
        # A long press makes the row ready: dragging it then reorders
        # (row_drag), letting go without moving opens the menu.
        self.held = False
        press = Gtk.GestureLongPress(touch_only=False)
        press.connect("pressed", weakly(self._on_held))
        self.add_controller(press)
        release = Gtk.GestureClick(button=Gdk.BUTTON_PRIMARY)
        release.connect("pressed", calls(self._set_held, False))
        release.connect("released", weakly(self._on_release))
        release.connect("cancel", calls(self._set_held, False))
        self.add_controller(release)
        click = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
        click.connect("pressed", weakly(self._on_secondary))
        self.add_controller(click)
        keys = Gtk.ShortcutController()
        for key, offset in (("<Alt>Up", -1), ("<Alt>Down", 1)):
            keys.add_shortcut(Gtk.Shortcut.new(
                Gtk.ShortcutTrigger.parse_string(key),
                Gtk.CallbackAction.new(calls(self._move_by_key, offset))))
        keys.add_shortcut(Gtk.Shortcut.new(
            Gtk.ShortcutTrigger.parse_string("Menu|<Shift>F10"),
            Gtk.CallbackAction.new(calls(self._menu_by_key))))
        self.add_controller(keys)
        row_drag.attach(self)

    def _add_section_menu(self, group, menu):
        """Move to Section: the list's sections and No Section."""
        from pensum.store import order, sections
        ds = self.window.ds
        found = sections.of_context(ds, self.context)
        if not found or not order.sectionable(ds, self.task_id, self.context):
            return
        action = Gio.SimpleAction.new("section", GLib.VariantType("s"))
        action.connect("activate", weakly(self._on_section))
        group.add_action(action)
        submenu = Gio.Menu()
        for title, section_id in [(_("No Section"), "")] + [
                (s.get("title") or _("Untitled"), s["id"]) for s in found]:
            item = Gio.MenuItem.new(title.replace("_", "__"), None)
            item.set_action_and_target_value("row.section", GLib.Variant("s", section_id))
            submenu.append_item(item)
        menu.append_submenu(_("Move to Section"), submenu)

    def _on_section(self, _action, value):
        self.to_section(value.unpack() or None)

    def to_section(self, section_id):
        from pensum.store import order
        if order.to_section(self.window.ds, self.task_id, self.context, section_id):
            self.window.changed()
            self.window.focus_task_row(self.task_id)

    def _set_held(self, held):
        self.held = held
        if held:
            self.add_css_class("pensum-held")
        else:
            self.remove_css_class("pensum-held")

    def _on_held(self, _gesture, _x, _y):
        self._set_held(True)

    def _on_release(self, gesture, _n_press, x, y):
        if not self.held:
            return
        self._set_held(False)
        # Not a tap: the row must not open the task as well.
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        self.show_menu(x, y)

    def _on_secondary(self, gesture, _n_press, x, y):
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        self.show_menu(x, y)

    def show_menu(self, x=None, y=None):
        """The row menu at a point of the row; from the keyboard, at the row."""
        if self.popover.get_parent() is None:
            self.popover.set_parent(self)
        if x is None:
            self.popover.set_pointing_to(None)
        else:
            rect = Gdk.Rectangle()
            rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
            self.popover.set_pointing_to(rect)
        self.popover.popup()

    def _on_backlog(self, *_):
        from pensum.store import tasks
        ds = self.window.ds
        project = ds.project_entities.get((self.task or {}).get("projectId")) or {}
        in_backlog = self.task_id in project.get("backlogTaskIds", [])
        if tasks.set_backlog(ds, self.task_id, not in_backlog):
            self.window.changed()

    def move(self, offset):
        from pensum.store import order
        if order.move(self.window.ds, self.task_id, self.context, offset):
            self.window.changed()
            self.window.focus_task_row(self.task_id)

    def _move_by_key(self, offset):
        self.move(offset)
        return True

    def _menu_by_key(self):
        self.show_menu()
        return True

    def show_as_subtask(self):
        """Indented under its parent's row in a list, so it reads as part
        of that task."""
        self.check.set_margin_start(SUBTASK_INDENT)

    @property
    def task(self):
        return self.window.ds.task(self.task_id)

    def refresh(self):
        task = self.task
        if task is None:
            return
        ds = self.window.ds
        self.set_title(GLib.markup_escape_text(task.get("title") or _("Untitled")))
        running = self.window.timer.task_id
        running_ms = self.window.timer.unbooked_ms() if running == self.task_id else 0
        if running and running in task.get("subTaskIds", ()):
            running_ms = self.window.timer.unbooked_ms()
        text = summary(ds, task, ds.today(), running_ms)
        if self.context_label:
            label = self.context_label(task)
            if label:
                text = f"{text} · {label}" if text else label
        self.set_subtitle(GLib.markup_escape_text(text))
        self.check.handler_block(self._check_handler)
        self.check.set_active(bool(task.get("isDone")))
        self.check.handler_unblock(self._check_handler)
        title = task.get("title") or _("Untitled")
        self.check.update_property([Gtk.AccessibleProperty.LABEL],
                                   [_("Mark “{title}” as done").format(title=title)])
        trackable = not task.get("subTaskIds") and not task.get("isDone")
        self.play.set_visible(trackable or running == self.task_id)
        is_running = running == self.task_id
        # The same stop square as the timer bar (#123).
        self.play.set_icon_name("media-playback-stop-symbolic" if is_running
                                else "media-playback-start-symbolic")
        tip = _("Stop Timer") if is_running else _("Start Timer")
        self.play.set_tooltip_text(tip)
        self.play.update_property([Gtk.AccessibleProperty.LABEL], [tip])
        # Nothing to move among: an overdue task, or one that Today lists
        # by its time.
        from pensum.store import order
        movable = len(order.siblings(ds, self.task_id, self.context)) > 1
        for action in self.move_actions:
            action.set_enabled(movable)
        if is_running:
            self.add_css_class("pensum-running")
        else:
            self.remove_css_class("pensum-running")

    def _on_done(self, check):
        from pensum.store import tasks
        from pensum.ui import row_focus

        def change():
            tasks.set_done(self.window.ds, self.task_id, check.get_active())
            self.window.changed()
        row_focus.keep(self, change)

    def _on_play(self, *_):
        self.window.timer.toggle(self.task_id)

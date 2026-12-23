"""The add field at the bottom of a list (#122): adds a task with the
short syntax, shows the syntax while the empty field has the focus, and
says where a task went that the list does not show."""
from gi.repository import Adw, GLib, Gtk
from phosh_toolkit.widgets import weakly

from pensum.i18n import _
from pensum.store import dates, short_syntax, tasks
from pensum.ui import scroll
from pensum.ui.handlers import calls


def hint(ds):
    """The tokens of the short syntax that are switched on, as one line."""
    cfg = ds.config.get("shortSyntax") or {}
    tokens = []
    if cfg.get("isEnableProject", True):
        tokens.append(_("+project"))
    if cfg.get("isEnableTag", True):
        tokens.append(_("#tag"))
    tokens.append("30m")
    if cfg.get("isEnablePriority", True):
        tokens.append("p1")
    if cfg.get("isEnableDue", True):
        tokens += ["@tomorrow", "@14:30"]
    return "  ".join(tokens)


def landed_elsewhere(ds, task, context, today=None):
    """Where a task added in `context` went when that list does not show
    it, as the place to name; None when the list shows it."""
    today = today or ds.today()
    if task["id"] in ds.top_level_ids(context, today):
        return None
    day = ds.planned_day(task)
    if context.kind == "today" and day and day != today:
        if day == dates.shift_day(today, 1):
            return _("Tomorrow")
        from pensum.ui.planner_page import day_title
        return day_title(day, today)
    project = ds.project_entities.get(task.get("projectId")) or {}
    return project.get("title") or ""


class QuickAdd(Gtk.Box):
    def __init__(self, page):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                         margin_top=6, margin_bottom=6, margin_start=12, margin_end=12)
        self.page = page
        self.toast = None  # the last "Added to …" toast
        row = Gtk.Box(spacing=6)
        self.entry = Gtk.Entry(hexpand=True, placeholder_text=_("Add Task"))
        self.entry.update_property([Gtk.AccessibleProperty.LABEL], [_("Add Task")])
        self.entry.connect("activate", weakly(self._on_add))
        self.entry.connect("changed", calls(self._update_hint))
        focus = Gtk.EventControllerFocus()
        focus.connect("notify::contains-focus", calls(self._update_hint))
        self.entry.add_controller(focus)
        self._focus = focus
        row.append(self.entry)
        button = Gtk.Button(icon_name="list-add-symbolic", tooltip_text=_("Add Task"))
        button.add_css_class("suggested-action")
        button.update_property([Gtk.AccessibleProperty.LABEL], [_("Add Task")])
        button.connect("clicked", calls(self._add_typed))
        row.append(button)
        self.append(row)
        # The short syntax, findable without a long placeholder: only while
        # the empty field has the focus, so it never takes room otherwise.
        self.hint = Gtk.Label(xalign=0, wrap=True, visible=False, margin_start=6)
        self.hint.add_css_class("caption")
        self.hint.add_css_class("dimmed")
        self.append(self.hint)

    def refresh(self, title):
        context = self.page.context
        self.entry.set_placeholder_text(
            _("Add Task to Today") if context.kind == "today"
            else _("Add Task to {list}").format(list=title))
        text = hint(self.page.window.ds)
        self.hint.set_label(text)
        self.entry.update_property([Gtk.AccessibleProperty.DESCRIPTION], [text])

    def _update_hint(self):
        self.hint.set_visible(self._focus.contains_focus()
                              and not self.entry.get_text())

    def _add_typed(self):
        self._on_add(self.entry)

    def _on_add(self, entry):
        title = entry.get_text().strip()
        if not title:
            return
        # Several quick adds in a row would queue one toast each, shown long
        # after; only the newest place is worth saying.
        if self.toast is not None:
            self.toast.dismiss()
            self.toast = None
        page, window = self.page, self.page.window
        ds = window.ds
        parsed = short_syntax.parse(ds, title)
        task = tasks.add_task(ds, parsed.title, page.context)
        short_syntax.apply(ds, task, parsed)
        entry.set_text("")
        window.changed()
        entry.grab_focus()
        place = landed_elsewhere(ds, task, page.context)
        if place is None:
            row = page.row_of(task["id"])
            if row is not None:
                scroll.reveal(row)
            return
        toast = Adw.Toast(title=GLib.markup_escape_text(_("Added to {place}").format(place=place)),
                          button_label=_("Show"))
        toast.connect("button-clicked", lambda *_: window.show_task(task["id"]))
        window.toasts.add_toast(toast)
        self.toast = toast

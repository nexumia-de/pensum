"""The sidebar: Today, the projects and the tags with their open task
counts, the main menu and the buttons that add a project or a tag."""
from gi.repository import Adw, Gio, Gtk, Pango
from phosh_toolkit.widgets import weakly

from pensum import NAME
from pensum.store.dataset import Context
from pensum.i18n import _


def main_menu():
    menu = Gio.Menu()
    backup = Gio.Menu()
    backup.append(_("Import Backup…"), "app.import-backup")
    backup.append(_("Export Backup…"), "app.export-backup")
    backup.append(_("Read Sync Folder…"), "app.show-sync")
    menu.append_section(None, backup)
    plan = Gio.Menu()
    plan.append(_("Planner"), "app.show-planner")
    plan.append(_("Daily Summary"), "app.show-summary")
    menu.append_section(None, plan)
    rest = Gio.Menu()
    rest.append(_("Archived Projects"), "app.show-archived")
    rest.append(_("Preferences"), "app.preferences")
    rest.append(_("Report a Problem…"), "app.report-problem")
    rest.append(_("What's New"), "app.whats-new")
    rest.append(_("About {name}").format(name=NAME), "app.about")
    menu.append_section(None, rest)
    return menu


def add_menu():
    menu = Gio.Menu()
    menu.append(_("New Project…"), "win.new-project")
    menu.append(_("New Tag…"), "win.new-tag")
    folders = Gio.Menu()
    folders.append(_("New Project Folder…"), "win.new-project-folder")
    folders.append(_("New Tag Folder…"), "win.new-tag-folder")
    menu.append_section(None, folders)
    return menu


class Sidebar(Adw.Bin):
    def __init__(self, window):
        super().__init__()
        self.window = window
        toolbar = Adw.ToolbarView()
        self.set_child(toolbar)
        header = Adw.HeaderBar(title_widget=Adw.WindowTitle(title=NAME))
        menu = Gtk.MenuButton(icon_name="open-menu-symbolic", primary=True,
                              menu_model=main_menu(), tooltip_text=_("Main Menu"))
        menu.update_property([Gtk.AccessibleProperty.LABEL], [_("Main Menu")])
        header.pack_end(menu)
        toolbar.add_top_bar(header)
        # Frequent actions within thumb reach (phosh-toolkit adaptive rule 10).
        bar = Gtk.ActionBar()
        find = Gtk.Button(icon_name="system-search-symbolic", tooltip_text=_("Search"),
                          action_name="app.search")
        find.update_property([Gtk.AccessibleProperty.LABEL], [_("Search")])
        bar.pack_start(find)
        add = Gtk.MenuButton(icon_name="list-add-symbolic", menu_model=add_menu(),
                             tooltip_text=_("Add List"), direction=Gtk.ArrowType.UP)
        add.update_property([Gtk.AccessibleProperty.LABEL], [_("Add List")])
        bar.pack_end(add)
        toolbar.add_bottom_bar(bar)
        for name, kind in (("new-project", "project"), ("new-tag", "tag")):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", weakly(self._on_new), kind)
            window.add_action(action)

        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.listbox.add_css_class("navigation-sidebar")
        self.listbox.set_header_func(weakly(self._header))
        self.listbox.connect("row-activated", weakly(self._on_activated))
        toolbar.set_content(Gtk.ScrolledWindow(
            child=self.listbox, hscrollbar_policy=Gtk.PolicyType.NEVER))
        self._contexts = []
        from pensum.ui import sidebar_folders
        sidebar_folders.install(window)

    def _on_new(self, action, param, kind):
        from pensum.ui.dialogs import name_dialog
        from pensum.store import contexts
        title = _("New Project") if kind == "project" else _("New Tag")

        def create(name):
            add = contexts.add_project if kind == "project" else contexts.add_tag
            entity = add(self.window.ds, name)
            self.window.changed()
            self.window.show_list(Context(kind, entity["id"]))

        name_dialog(self.window, title, "", _("Create"), create)

    def _row(self, context, title, icon, count):
        box = Gtk.Box(spacing=12)
        box.append(Gtk.Image(icon_name=icon, accessible_role=Gtk.AccessibleRole.PRESENTATION))
        label = Gtk.Label(label=title, xalign=0, hexpand=True,
                          ellipsize=Pango.EllipsizeMode.END)
        box.append(label)
        if count:
            counter = Gtk.Label(label=str(count))
            counter.add_css_class("dimmed")
            counter.add_css_class("numeric")
            box.append(counter)
        row = Gtk.ListBoxRow(child=box)
        row.context = context
        row.update_property([Gtk.AccessibleProperty.LABEL],
                            [_("{title}, {count} open").format(title=title, count=count)
                             if count else title])
        return row

    def _header(self, row, before):
        kind = row.context.kind
        if before is not None and before.context.kind == kind:
            row.set_header(None)
            return
        if kind in ("today", "journey"):
            row.set_header(None)
            return
        label = Gtk.Label(label=_("Projects") if kind == "project" else _("Tags"),
                          xalign=0, margin_start=12, margin_top=12, margin_bottom=6)
        label.add_css_class("heading")
        label.add_css_class("dimmed")
        row.set_header(label)

    def refresh(self):
        ds = self.window.ds
        selected = self.window.list_page.context
        if self.window.split.get_content() is not self.window.list_page:
            selected = Context("journey", "questarc")
        self.listbox.remove_all()
        today = ds.today()
        entries = [(Context.today(), _("Today"), "weather-clear-symbolic")]
        if self.window.journeys.available:
            # First once the user has journeys: they are what Day Planner
            # opens on (#78).
            entries.insert(0 if self.window.journeys.in_use() else 1,
                           (Context("journey", "questarc"), _("Journeys"),
                            "mark-location-symbolic"))
        from pensum.store import menu_tree
        from pensum.ui.sidebar_folders import INDENT, folder_row
        for kind, items, icon in (("project", ds.projects(), "folder-symbolic"),
                                  ("tag", ds.tags(), "pensum-tag-symbolic")):
            by_id = {e["id"]: e for e in items}
            for what, value, depth in menu_tree.entries(ds, kind, list(by_id)):
                if what == "folder":
                    entries.append((folder_row(self.window, kind, value, depth), None, None))
                else:
                    entries.append((Context(kind, value), by_id[value].get("title")
                                    or _("Untitled"), icon, depth))
        for entry in entries:
            if entry[1] is None:  # a folder row
                self.listbox.append(entry[0])
                continue
            context, title, icon = entry[:3]
            count = 0 if context.kind == "journey" else len(ds.list_tasks(context, today)[0])
            row = self._row(context, title, icon, count)
            if len(entry) > 3 and entry[3]:
                row.get_child().set_margin_start(entry[3] * INDENT)
            self.listbox.append(row)
            if context == selected:
                self.listbox.select_row(row)

    def select(self, context):
        row = self.listbox.get_first_child()
        while row is not None:
            if getattr(row, "context", None) == context:
                self.listbox.select_row(row)
                return
            row = row.get_next_sibling()

    def _on_activated(self, listbox, row):
        if getattr(row, "folder", None):
            from pensum.ui.sidebar_folders import toggle
            toggle(self.window, row)
            return
        if row.context.kind == "journey":
            self.window.show_journey()
            return
        self.window.show_list(row.context)

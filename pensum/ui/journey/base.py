"""What every page pushed from the journey page shares: a header, a
scrolling preferences page and an optional main action in the bottom
bar, and a redraw when the game view changes."""
from gi.repository import Adw, Gtk
from phosh_toolkit import closing
from phosh_toolkit.widgets import weakly


def stack_of(window):
    """The pages on the window's navigation stack, the lowest first."""
    stack = window.nav.get_navigation_stack()
    return [stack.get_item(i) for i in range(stack.get_n_items())]


def listen(page, callback):
    """Call the page's method `callback` when the game view changes, while
    the page is on the navigation stack: a popped one would keep reacting (a
    set-up page would show the journey after every change in the task
    lists). The listener removes itself then, and does not keep the page
    alive until the next change (docs/closed-pages.md). It watches the
    widget, not its Python object, which may go while the page is shown
    (#214)."""
    ref, call, listeners = page.weak_ref(), weakly(callback), page.window.journeys.listeners

    def on_change():
        alive = ref()
        if alive is None or closing.closed(alive) or alive not in stack_of(alive.window):
            listeners.remove(on_change)
            return
        call()
    listeners.append(on_change)


class JourneySubpage(Adw.NavigationPage):
    def __init__(self, window, title, tag):
        super().__init__(title=title, tag=tag)
        self.window = window
        self.model = window.journeys
        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(Adw.HeaderBar())
        self.page = Adw.PreferencesPage()
        toolbar.set_content(self.page)
        bar = Gtk.Box(margin_top=6, margin_bottom=6, margin_start=12, margin_end=12,
                      spacing=6, homogeneous=True)
        self.main_button = Gtk.Button(hexpand=True)
        self.main_button.add_css_class("suggested-action")
        self.main_button.add_css_class("pensum-bar-button")
        self.main_button.connect("clicked", lambda *_: self._main and self._main())
        bar.append(self.main_button)
        # A second choice of the same size beside the first (Continue and
        # Stay Here a While are equals, QuestArc behaviour flow C).
        self.other_button = Gtk.Button(hexpand=True, visible=False)
        self.other_button.add_css_class("pensum-bar-button")
        self.other_button.connect("clicked", lambda *_: self._other and self._other())
        bar.append(self.other_button)
        self.bottom = Adw.Clamp(child=bar, maximum_size=480, visible=False)
        toolbar.add_bottom_bar(self.bottom)
        self.set_child(toolbar)
        self._main = None
        self._other = None
        self._groups = []

    def listen(self, callback):
        listen(self, callback)

    def _stack(self):
        return stack_of(self.window)

    def run_page(self):
        """The journey's own page below this one on the stack."""
        from pensum.ui.journey.run_page import RunPage
        return next(page for page in self._stack() if isinstance(page, RunPage))

    def set_main(self, label, action):
        self._main = action
        self.main_button.set_label(label or "")
        self.main_button.add_css_class("suggested-action")
        self.other_button.set_visible(False)
        self.bottom.set_visible(bool(label))

    def set_choices(self, first, second):
        """Two equal choices in the bottom bar, each (label, action,
        suggested): the suggested one is filled, the other outlined; with
        no suggestion both are outlined."""
        for button, (label, action, suggested) in ((self.main_button, first),
                                                   (self.other_button, second)):
            button.set_label(label)
            (button.add_css_class if suggested else button.remove_css_class)(
                "suggested-action")
        self._main, self._other = first[1], second[1]
        self.other_button.set_visible(True)
        self.bottom.set_visible(True)

    def clear(self):
        for group in self._groups:
            self.page.remove(group)
        self._groups = []

    def group(self, title=None, description=None):
        group = Adw.PreferencesGroup(title=title or "", description=description or "")
        self.page.add(group)
        self._groups.append(group)
        return group

    def text(self, text, *classes):
        group = self.group()
        label = Gtk.Label(label=text, xalign=0, wrap=True)
        for name in classes:
            label.add_css_class(name)
        group.add(label)
        return label

    def show_checkin(self, run_id=None):
        from pensum.ui.journey.checkin_page import CheckinPage
        self.window.nav.push(CheckinPage(self.window, run_id))

    def show_graduate(self, run_id):
        from pensum.ui.journey.graduate_page import GraduatePage
        self.window.nav.push(GraduatePage(self.window, run_id))

    def show_still(self, run_id):
        from pensum.ui.journey.still_page import StillPage
        self.window.nav.push(StillPage(self.window, run_id))

    def back_to_journey(self):
        """Back to the journey's own page (on top of the Valley)."""
        self.window.show_run()

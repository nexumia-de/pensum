"""The way into the journeys from Today while the user has none (#119): a
card on top of Today, in the place of the growing step's strip, that says
what journeys are for and opens Choose a Journey. Its own ✕ hides it for
good (kept in the settings, with Undo); it also goes once a journey is
started, and shows again after the journeys were removed."""
from gi.repository import Adw, Gtk

from pensum.game.content import t
from pensum.i18n import _
from pensum.ui.handlers import calls


class TodayInvite(Gtk.Box):
    def __init__(self, window):
        super().__init__(spacing=12, visible=False,
                         css_classes=["card", "pensum-today-invite"])
        self.window = window
        self.append(Gtk.Image(icon_name="mark-location-symbolic", icon_size=Gtk.IconSize.LARGE,
                              valign=Gtk.Align.START, css_classes=["accent"],
                              accessible_role=Gtk.AccessibleRole.PRESENTATION))
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, hexpand=True,
                        valign=Gtk.Align.CENTER)
        self.text = Gtk.Label(label=_("Build a habit, one small step at a time."),
                              xalign=0, wrap=True, css_classes=["heading"])
        words.append(self.text)
        self.choose = Gtk.Button(label=t("ui.home.choose"), halign=Gtk.Align.START,
                                 css_classes=["suggested-action", "pensum-bar-button"])
        self.choose.connect("clicked", calls(self._on_choose))
        words.append(self.choose)
        self.append(words)
        self.close = Gtk.Button(icon_name="window-close-symbolic", valign=Gtk.Align.START,
                                tooltip_text=_("Hide Journeys on Today"),
                                css_classes=["flat", "circular", "pensum-touch"])
        self.close.update_property([Gtk.AccessibleProperty.LABEL],
                                   [_("Hide Journeys on Today")])
        self.close.connect("clicked", calls(self._on_close))
        self.append(self.close)
        window.journeys.listeners.append(self.refresh)

    def refresh(self):
        """Shown on Today while journeys are installed, the dataset has no
        QuestArc record and the user has not closed it."""
        model = self.window.journeys
        page = self.get_ancestor(Adw.NavigationPage)  # the task list
        self.set_visible(self.window.settings.journey_invite
                         and page is not None and page.context.kind == "today"
                         and model.available and not model.in_use())

    def _on_choose(self):
        from pensum.ui.journey.choose_page import ChoosePage
        self.window.nav.push(ChoosePage(self.window))

    def _on_close(self):
        self._set(False)
        toast = Adw.Toast(title=_("Journeys stay in the lists"),
                          button_label=_("Undo"), priority=Adw.ToastPriority.HIGH)
        toast.connect("button-clicked", lambda *_: self._set(True))
        self.window.toasts.add_toast(toast)

    def _set(self, shown):
        self.window.settings.journey_invite = shown
        self.window.save_settings()
        self.refresh()

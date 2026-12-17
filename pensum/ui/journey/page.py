"""The home of the journeys (QuestArc docs/behaviour.md, screen 0): the
Valley, one path through the day with a place for every moment, and the
growing step as a card below it, and today's step of it as a task row to
tick (`today_step.py`, #117). The welcome and the error states are here
too. Tapping the growing place or its card opens the journey's own page
(`run_page.py`). **A New Moment** is the main action at the bottom while
no journey grows; while one grows it stands at the end of the page, so
the bottom bar does not take the room of the daily step. While the
growing station has no task, the bottom bar's action is **Set up the
task** (#118). At 720 sp and wider the scene stands on the left and the
card on the right, in two equal columns of at most the scene's width
(#120)."""
from gi.repository import Adw, Gtk

from pensum.game import engine, moments
from pensum.game.content import t
from pensum.ui.journey.notice import notice
from pensum.ui.journey.confirm_card import confirm_cards
from pensum.ui.journey import read_only as read_only_page
from pensum.ui.journey.growing_card import growing_card
from pensum.ui.journey.habits import habit_banners
from pensum.ui.journey.today_step import TodayStep, todays_tasks
from pensum.ui.journey.valley import MAX_WIDTH, ValleyScene
from pensum.i18n import _

PLACE_UNITS = 120  # layout units per place: six fill a phone's 720
# The row at most as wide as two scene-wide columns, their spacing and
# the box's margins, so in very wide windows the scene and the card stay
# together instead of drifting apart (#120).
ROW_WIDTH = 2 * MAX_WIDTH + 24 + 24


class JourneyPage(Adw.NavigationPage):
    def __init__(self, window):
        super().__init__(title=_("Journeys"), tag="journey")
        self.window = window
        self.model = window.journeys
        self._layouts = {}
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.menu_button = Gtk.MenuButton(icon_name="view-more-symbolic", tooltip_text=_("Menu"))
        self.menu_button.update_property([Gtk.AccessibleProperty.LABEL], [_("Menu")])
        header.pack_end(self.menu_button)
        toolbar.add_top_bar(header)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=12,
                           margin_bottom=24, margin_start=12, margin_end=12)
        clamp = Adw.Clamp(child=self.box, maximum_size=ROW_WIDTH, tightening_threshold=ROW_WIDTH)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True,
                                    child=clamp)
        # At 720 px and wider the scene stands on the left, the card on the right.
        wide = Adw.BreakpointBin(child=scroll, width_request=360, height_request=294)
        breakpoint_ = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("min-width: 720sp"))
        breakpoint_.add_setter(self.box, "orientation", Gtk.Orientation.HORIZONTAL)
        breakpoint_.add_setter(self.box, "spacing", 24)
        # Two equal columns: the drawing has no natural width, so the
        # card's wrapping text would take the whole row otherwise (#120).
        breakpoint_.add_setter(self.box, "homogeneous", True)
        wide.add_breakpoint(breakpoint_)
        toolbar.set_content(wide)
        self.main_button = Gtk.Button(hexpand=True, css_classes=["pensum-bar-button"])
        self._main = self.show_choose
        self.main_button.connect("clicked", lambda *_: self._main())
        bar = Gtk.Box(margin_top=6, margin_bottom=6, margin_start=12, margin_end=12)
        bar.append(self.main_button)
        self.bottom = Adw.Clamp(child=bar, maximum_size=480)
        toolbar.add_bottom_bar(self.bottom)
        self.set_child(toolbar)
        self.scene = None
        self.card = None
        self.step = None
        self.new_button = None
        self._build_menu()
        self.model.listeners.append(self.refresh)
        self.connect("destroy", lambda *_: self._forget())
        self.refresh()

    def _forget(self):
        if self.refresh in self.model.listeners:
            self.model.listeners.remove(self.refresh)

    def _build_menu(self):
        from gi.repository import Gio
        menu = Gio.Menu()
        menu.append(t("ui.shelf.title"), "journey.shelf")
        menu.append(t("ui.motivates.title"), "journey.motivates")
        self.menu_button.set_menu_model(menu)
        actions = Gio.SimpleActionGroup()
        for name, callback in (("shelf", self.show_shelf), ("motivates", self.show_motivates)):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda *_a, c=callback: c())
            actions.add_action(action)
        self.insert_action_group("journey", actions)

    # --- showing -------------------------------------------------------

    def _set_main(self, label, suggested=False, action=None):
        self._main = action or self.show_choose
        self.main_button.set_label(label or "")
        self.bottom.set_visible(bool(label))
        (self.main_button.add_css_class if suggested
         else self.main_button.remove_css_class)("suggested-action")

    def _show(self, *widgets):
        while (child := self.box.get_first_child()) is not None:
            self.box.remove(child)
        for widget in widgets:
            self.box.append(widget)

    def _status(self, icon, title, description):
        self._show(Adw.StatusPage(icon_name=icon, title=title, description=description,
                                  hexpand=True, vexpand=True))

    def refresh(self):
        model = self.model
        focused = self._focused_step()
        self.scene = self.card = self.step = self.new_button = None
        if not model.available:
            self._set_main(None)
            return self._status("dialog-information-symbolic", _("Journeys Are Not Installed"),
                                _("This build of Day Planner comes without QuestArc's "
                                  "journeys."))
        if not model.records():
            self._set_main(t("ui.home.choose"), suggested=True)
            return self._status("mark-location-symbolic", _("Journeys"),
                                f"{t('ui.welcome.what')} {t('ui.welcome.how')}")
        if model.error and model.view is None:
            self._set_main(None)
            return self._status("dialog-warning-symbolic", _("Journeys Can't Be Shown"), model.error)
        if model.view is None:
            model.refresh_now()
            if model.view is None:
                return None
        self._home()
        if focused and self.step:
            self.step.restore_focus(*focused)
        return None

    def _focused_step(self):
        """Which part of a row in today's step has the keyboard focus, so a
        tick or a timer that rebuilds the home keeps it there."""
        return self.step.focused(self.window.get_focus()) if self.step else None

    def tick(self):
        """The running timer's time in today's step."""
        if self.step:
            self.step.tick()

    def _layout(self, sides, things, units):
        key = (tuple(sides), tuple(things), units)
        if key not in self._layouts:
            self._layouts[key] = engine.valley_layout(sides, things, 360, units)
        return self._layouts[key]

    def _scene_units(self, places):
        """The scene's height in layout units: 120 per place (six fill a
        phone's 720, QuestArc's density), at least 230 (one place, as on
        its own page), at most about two thirds of the window and never
        less than 480 from four places on, where the layout's checks hold
        for any number of places. So with few places the card and today's
        step fit on the first screen (#117); QuestArc's checks hold for
        one to three places at these heights too."""
        if not places:
            return 240
        tallest = max(480, round(self.window.get_height() * 2 / 3) if self.window.get_height() > 0
                      else 480)
        return max(230, min(PLACE_UNITS * places, tallest))

    def _home(self):
        view = self.model.view
        # A read-only active journey takes the place of the home (QuestArc
        # behaviour, screen 4): it stands at no moment and nothing is written.
        read_only = self.model.read_only()
        if read_only:
            self._show(read_only_page.status_page(read_only))
            self._set_main(None)
            return
        places = view.get("valley", [])
        titles = [moments.place_title(view, p) for p in places]
        units = self._scene_units(len(places))
        layout = self._layout([p["side"] for p in places],
                              [max(1, len(p["things"])) for p in places], units)
        self.scene = ValleyScene(places, titles, layout, on_open=self._open_place)
        left = Adw.Clamp(child=self.scene, maximum_size=MAX_WIDTH, tightening_threshold=MAX_WIDTH,
                         valign=Gtk.Align.START)
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, hexpand=True,
                        valign=Gtk.Align.START)
        for card in confirm_cards(self):
            right.append(card)
        current = self.model.current()
        if current:
            run, journey, index, station, stage = current
            self.step = TodayStep(self.window, todays_tasks(self.window.ds, view))
            self.card = growing_card(run, stage, index, station, view["todayStr"],
                                     self.show_run, step_shown=bool(self.step.rows))
            right.append(self.card)
            right.append(self.step)
            for banner in notice(self, run, journey, index):
                right.append(banner)
        else:
            for banner in habit_banners(self):
                right.append(banner)
        if not current and not places:
            right.append(Adw.StatusPage(title=t("ui.home.empty.title"),
                                        description=t("ui.home.empty.text")))
        if current:
            # A rare action: at the end of the page, not in the thumb's spot.
            self.new_button = Gtk.Button(label=t("ui.anchor.new"), halign=Gtk.Align.CENTER,
                                         margin_top=12, css_classes=["pill"])
            self.new_button.connect("clicked", lambda *_: self.show_choose())
            right.append(self.new_button)
            # A station without a task is a dead end unless the way on is
            # the main action (#118).
            state = current[3]["state"] if not current[0]["paused"] else None
            if state in ("unbound", "unsupported-repeat"):
                self._set_main(t("ui.action.setup") if state == "unbound"
                               else t("ui.action.change-repeat"), True, self.show_setup)
            else:
                self._set_main(None)
        else:
            self._set_main(t("ui.anchor.new"), suggested=True)
        self._show(left, right)

    def _open_place(self, index):
        place = self.model.view["valley"][index]
        if place["growing"]:
            self.show_run()
        else:
            from pensum.ui.journey.place_page import PlacePage
            self._push(PlacePage(self.window, place["anchorId"]))

    # --- pushed pages ---------------------------------------------------

    def _push(self, page):
        self.window.nav.push(page)

    def show_run(self):
        from pensum.ui.journey.run_page import RunPage
        self._push(RunPage(self.window))

    def show_setup(self):
        from pensum.ui.journey.setup_page import SetupPage
        self._push(SetupPage(self.window))

    def show_choose(self):
        from pensum.ui.journey.choose_page import ChoosePage
        self._push(ChoosePage(self.window))

    def show_smaller(self):
        from pensum.ui.journey.smaller_page import SmallerPage
        self._push(SmallerPage(self.window))

    def show_checkin(self, run_id=None):
        from pensum.ui.journey.checkin_page import CheckinPage
        self._push(CheckinPage(self.window, run_id))

    def show_graduate(self, run_id):
        from pensum.ui.journey.graduate_page import GraduatePage
        self._push(GraduatePage(self.window, run_id))

    def show_still(self, run_id):
        from pensum.ui.journey.still_page import StillPage
        self._push(StillPage(self.window, run_id))

    def show_shelf(self):
        from pensum.ui.journey.shelf_page import ShelfPage
        self._push(ShelfPage(self.window))

    def show_motivates(self):
        from pensum.ui.journey.motivates_page import MotivatesPage
        self._push(MotivatesPage())

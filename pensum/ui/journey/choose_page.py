"""Choosing a journey (QuestArc docs/behaviour.md, screen 2): the
journeys with their first step. A tap opens the journey's start page
directly, which shows its stations too (#118: no separate preview and
Start This Journey). Below the built-in journeys: the user's own, the
quick form for a new one and importing a journey file (#80)."""
from gi.repository import Adw, Gtk

from pensum.game import content, own
from pensum.i18n import _
from pensum.game.content import t
from pensum.game.sentences import plan_sentence
from pensum.ui.journey.base import JourneySubpage


class ChoosePage(JourneySubpage):
    """`anchor_id`: "Extend This Moment", the moment is already chosen."""

    def __init__(self, window, anchor_id=None):
        super().__init__(window, t("ui.choose.title"), "journey-choose")
        self.anchor_id = anchor_id
        self._fill()
        self.listen(self._fill)

    def _fill(self):
        self.clear()
        group = self.group()
        for journey in content.builtin():
            group.add(self._row(journey))
        if not (content.own() or own.available()):
            return
        mine = self.group(_("Your Own"))
        for journey in content.own():
            mine.add(self._row(journey))
        if not own.available():
            return
        for title, subtitle, icon, action in (
                (_("Your Own Habit"), _("A few questions make a journey of your habit."),
                 "list-add-symbolic", self._quick),
                (_("Import a Journey File"), "", "document-open-symbolic", self._import)):
            row = Adw.ActionRow(title=title, subtitle=subtitle, activatable=True)
            row.add_prefix(Gtk.Image(icon_name=icon))
            row.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
            row.connect("activated", lambda _r, a=action: a())
            mine.add(row)

    def _row(self, journey):
        first = journey["stages"][0]
        lines = [t("ui.choose.stations", n=len(journey["stages"]))]
        if journey.get("author"):
            lines.append(t("ui.journey.author", name=journey["author"]))
        lines.append(plan_sentence(first))
        row = Adw.ActionRow(title=t(journey["title"]), use_markup=False,
                            subtitle=t(journey["description"]) + "\n" + " · ".join(lines[:-1])
                            + "\n" + lines[-1], activatable=True, subtitle_lines=0)
        row.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
        row.connect("activated", lambda _r: self._start(journey["id"]))
        return row

    def _start(self, journey_id):
        from pensum.ui.journey.start_page import StartPage
        self.window.nav.push(StartPage(self.window, journey_id, self.anchor_id))

    def _quick(self):
        from pensum.ui.journey.quick_page import QuickPage
        self.window.nav.push(QuickPage(self.window, self.anchor_id))

    def _import(self):
        from pensum.ui.journey import own_file
        own_file.import_journey(self.window, lambda journey: self._start(journey["id"]))

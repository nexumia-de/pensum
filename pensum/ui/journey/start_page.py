"""Starting a journey (QuestArc docs/behaviour.md, screens 2 and 3 on one
page, #118): what the journey is and its stations, the moment it starts
from (one of the user's, or a new one in their words), the user's own
reason, optional and never focused when the page opens, a self-chosen
start day (or a picked date), the first station's task and what the
journey builds. Start starts the journey and sets up the task in one go;
starting while another journey runs pauses it."""
import secrets

from gi.repository import Adw, Gtk

from pensum.game import content, engine, moments
from pensum.game.content import t
from pensum.game.sentences import (capitalise, find_stage, first_of_next_month, next_monday,
                                   short_date, tomorrow)
from pensum.ui.journey import plan_check, start_about, start_build
from pensum.ui.journey.base import JourneySubpage
from pensum.ui.journey.moment_rows import MomentRows
from pensum.ui.journey.start_task import TaskPart


class StartPage(JourneySubpage):
    def __init__(self, window, journey_id, anchor_id=None):
        journey = content.journey(journey_id)
        super().__init__(window, t(journey["title"]), f"journey-start-{journey_id}")
        self.journey = journey
        start_about.about(self, journey)
        self.anchor_id = anchor_id  # None: a new moment; "Extend This Moment" names one
        today = window.ds.today()
        self.after = None
        self._moment_group()
        self.chain = self.group(t("ui.moment.tie"), t("ui.moment.tie.hint"))
        self._chain_rows = []
        self._show_chain()
        # The journey's question wraps in the description; as the field's
        # title it was cut and ran under the pencil at 360 px (#123).
        question = self.journey.get("why")
        why = self.group(t("ui.start.why"), t(question) if question else None)
        self.why_row = Adw.EntryRow(title=t("ui.start.why.private"))
        why.add(self.why_row)
        self.plan_rows = plan_check.start_expander(self.group())
        self._when_group(today)
        self.task = TaskPart(self, journey["stages"][0])
        self.build = start_build.BuildPart(self, self.journey, lambda: self.anchor_id)
        active = self.model.current()
        label = t("ui.start.start")
        if active:
            self.text(t("ui.start.pauses", title=t(active[1]["title"])), "dimmed")
            label = t("ui.start.pause-and-start")
        self.set_main(label, self._start)
        start_about.own_group(self, journey)

    def _when_group(self, today):
        """Today, tomorrow, next Monday, the first of next month, or **Pick
        a date** (today or later). Tomorrow waits for a QuestArc release that
        has its text and is left out when it is next Monday or the 1st."""
        when = self.group(t("ui.start.when"))
        self.day = today
        first = None
        options = [(t("ui.start.today"), today)]
        soon = tomorrow(today)
        if soon and t("ui.start.tomorrow") != "ui.start.tomorrow":
            options.append((t("ui.start.tomorrow", date=short_date(soon)), soon))
        options += [(t("ui.start.monday", date=short_date(next_monday(today))),
                     next_monday(today)),
                    (t("ui.start.month", date=short_date(first_of_next_month(today))),
                     first_of_next_month(today)),
                    (t("ui.start.date"), None)]
        for label, day in options:
            check = Gtk.CheckButton(active=day == today, group=first)
            first = first or check
            row = Adw.ActionRow(title=label, activatable_widget=check)
            row.add_prefix(check)
            when.add(row)
            if day is None:
                self.date_check, self.date_row = check, row
                self.picked = today
                check.connect("toggled", lambda c: c.get_active() and self._pick(self.picked))
                self.calendar = Gtk.Calendar()
                self.calendar.connect("day-selected", self._on_calendar)
                button = Gtk.MenuButton(icon_name="x-office-calendar-symbolic",
                                        popover=Gtk.Popover(child=self.calendar),
                                        valign=Gtk.Align.CENTER, tooltip_text=t("ui.start.date"))
                button.add_css_class("flat")
                button.update_property([Gtk.AccessibleProperty.LABEL], [t("ui.start.date")])
                row.add_suffix(button)
            else:
                check.connect("toggled", lambda c, d=day: c.get_active()
                              and setattr(self, "day", d))

    def _on_calendar(self, calendar):
        value = calendar.get_date()
        self._pick(f"{value.get_year():04d}-{value.get_month():02d}-"
                   f"{value.get_day_of_month():02d}")

    def _pick(self, day):
        """A picked day before today starts today, as in QuestArc (min today)."""
        today = self.window.ds.today()
        self.picked = max(day, today)
        self.day = self.picked
        self.date_row.set_subtitle(short_date(self.picked))
        if not self.date_check.get_active():
            self.date_check.set_active(True)

    def _moment_group(self):
        """Your moment: the user's own as options, then a new one with
        the two fields of "Change this moment", filled with the journey's
        example words."""
        hint = self.journey.get("anchor") or {}
        group = self.group(t("ui.moment.title"), t("ui.moment.hint", moment=t(
            hint.get("moment") or "ui.moment.any")))
        mine = [a for a in (self.model.view or {}).get("anchors", []) if a.get("id")]
        if self.anchor_id not in {a["id"] for a in mine}:
            self.anchor_id = None
        first = None
        for found in mine:
            check = Gtk.CheckButton(group=first, active=found["id"] == self.anchor_id)
            first = first or check
            check.connect("toggled", lambda c, i=found["id"]: c.get_active()
                          and self._choose_anchor(i))
            row = Adw.ActionRow(title=moments.title(found), activatable_widget=check)
            row.add_prefix(check)
            group.add(row)
        new = Gtk.CheckButton(active=self.anchor_id not in {a["id"] for a in mine}, group=first)
        new.connect("toggled", lambda c: c.get_active() and self._choose_anchor(None))
        row = Adw.ActionRow(title=t("ui.moment.new"), activatable_widget=new)
        row.add_prefix(new)
        group.add(row)
        self.rows = MomentRows(group, words=t(hint["example"]) if hint.get("example") else "")

    def _choose_anchor(self, anchor_id):
        self.anchor_id = anchor_id
        self.after = None
        if hasattr(self, "chain"):
            self._show_chain()
        if hasattr(self, "build"):
            self.build.refresh()

    def _show_chain(self):
        """At a moment where a habit stands, the new step may be tied to that
        step instead of the moment (a chain, `anchorRun`'s `after`; the
        user's choice, never the default, QuestArc design rule 3)."""
        for row in self._chain_rows:
            self.chain.remove(row)
        self._chain_rows = []
        anchor = next((a for a in (self.model.view or {}).get("anchors", [])
                       if self.anchor_id and a.get("id") == self.anchor_id), None)
        steps = []
        for step in (anchor or {}).get("steps", ()):
            stage = find_stage(content.journey(step["journeyId"]), step["stageId"])
            if stage and step.get("state") in ("graduated", "maintained"):
                steps.append((step["runId"], t("ui.anchor.then", anchor=t(stage["plan"]["action"]))))
        self.chain.set_visible(bool(steps))
        first = None
        for run_id, label in [(None, capitalise(t("ui.moment.tie.anchor")))] + steps:
            check = Gtk.CheckButton(group=first, active=run_id is None)
            first = first or check
            check.connect("toggled", lambda c, r=run_id: c.get_active()
                          and setattr(self, "after", r))
            row = Adw.ActionRow(title=label, activatable_widget=check, title_lines=0)
            row.add_prefix(check)
            self.chain.add(row)
            self._chain_rows.append(row)

    def _start(self):
        anchor_id, anchor = self.anchor_id, None
        if anchor_id is None:
            anchor = self.rows.anchor()
            if anchor is None:
                self.window.toast(t("ui.moment.missing"))
                return
            anchor_id = secrets.token_hex(8)
        active = self.model.active()
        start = {"runId": secrets.token_hex(16), "journey": self.journey,
                 "startDay": self.day, "today": self.window.ds.today(),
                 "why": self.why_row.get_text(),
                 "anchor": {"anchorId": anchor_id, **({"after": self.after} if self.after else {})}}
        if active:
            start["activeRunId"] = active["runId"]

        def changes():
            found = engine.action("nameAnchor", {"anchorId": anchor_id, "anchor": anchor}) \
                if anchor else {}
            found.update(engine.action("startJourney", start))
            found.update(self._plan_check(start["runId"]))
            found.update(self.build.changes(start["runId"]))
            return found
        if self.model.apply(changes, "startJourney"):
            self.task.bind(start["runId"], self.day)
            self.back_to_journey()

    def _plan_check(self, run_id):
        """The plan check's answers as one record; none written without an answer."""
        given = plan_check.answers(self.plan_rows)
        return engine.action("checkPlan", run_id, given) if given else {}

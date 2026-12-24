"""The first station's task on the start page (#118, QuestArc
docs/behaviour.md flow B folded into screen 3): Start creates it with the
station's suggested schedule, as Create the Task on the set-up page does;
when the user has recurring tasks a journey can follow, one of them may
be followed instead. The binding is written after the start, so a run
always exists before its task; should it fail, the Journeys home offers
Set Up the Task."""
from gi.repository import Adw, Gtk
from phosh_toolkit.widgets import weakly

from pensum.game import stages
from pensum.game.content import t
from pensum.game.sentences import capitalise, schedule_text
from pensum.i18n import _
from pensum.ui.repeat_page import describe


def bind_task(window, bind):
    """Run `bind()` (it writes the task and the binding) through the
    journey model, which tells the user when it is refused."""
    def done():
        bind()
        return {}
    window.journeys.apply(done, "bindStage")
    window.changed()
    window.journeys.refresh_now()


class TaskPart:
    def __init__(self, page, stage):
        self.page, self.stage = page, stage
        self.cfg = None  # None: a new task
        existing = stages.supported_rules(page.window.ds)
        group = page.group(_("Your Task"))
        new = Adw.ActionRow(title=_("A New Task in Today"), subtitle=capitalise(
            schedule_text(stage["schedule"])))
        group.add(new)
        if not existing:
            return
        first = Gtk.CheckButton(active=True, valign=Gtk.Align.CENTER)
        first.connect("toggled", weakly(self._on_toggled), None)
        new.add_prefix(first)
        new.set_activatable_widget(first)
        self.expander = Adw.ExpanderRow(title=_("Follow a Task I Have…"),
                                        subtitle=t("ui.pick.supported"), subtitle_lines=0)
        for cfg in existing:
            check = Gtk.CheckButton(group=first, valign=Gtk.Align.CENTER)
            check.connect("toggled", weakly(self._on_toggled), cfg)
            row = Adw.ActionRow(title=cfg.get("title") or t("ui.pick.untitled"),
                                subtitle=describe(cfg, page.window.ds.today()),
                                activatable_widget=check)
            row.add_prefix(check)
            self.expander.add_row(row)
        group.add(self.expander)

    def _on_toggled(self, check, cfg):
        if check.get_active():
            self.cfg = cfg

    def bind(self, run_id, start_day):
        """Create or follow the task for the new run's first station."""
        window, model = self.page.window, self.page.model
        current = model.current()
        if not current or current[0]["runId"] != run_id:
            return
        run, stage = current[0], current[4]
        if self.cfg is None:
            bind_task(window, lambda: stages.create_stage_task(
                window.ds, run_id, stage, start_day, view=model.view, anchor=run.get("anchor")))
        else:
            bind_task(window, lambda: stages.bind_existing(
                window.ds, run_id, stage["id"], self.cfg["id"], view=model.view))

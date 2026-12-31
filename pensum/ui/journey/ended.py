"""The finished journeys as rows, and removing one the user ended early
(#205): on the shelf and on the page of the moment where it stands. The
engine says which can go and what is withdrawn (`removeRun`, #207); a
journey walked to its end stays, and so do the tasks."""
from gi.repository import Adw, GLib, Gtk

from pensum.game import engine
from pensum.game.content import t
from pensum.game.sentences import short_date
from pensum.i18n import _


def ended_early(model, anchor_id=None):
    """The runs the user ended before the last station and can remove,
    all or those of one moment."""
    return [run for run in (model.view or {}).get("finished") or ()
            if run["runId"] in model.removable() and model.journey(run["journeyId"])
            and (anchor_id is None or (run.get("anchor") or {}).get("id") == anchor_id)]


def _was_ended(model, run):
    """Ended by the user; without a habit alone it can also be a finished
    journey whose later version has one more station."""
    end = model.records().get(f"run-end:{run['runId']}")
    return not run.get("habit") and isinstance(end, dict) and end.get("reason") == "abandoned"


def journey_row(window, run):
    """A finished journey with its days; one ended early can be removed."""
    done = [i for i, s in enumerate(run["stations"]) if s["state"] == "done"]
    end = run["stations"][done[-1]].get("doneDay") if done else None
    key = "ui.shelf.ended" if _was_ended(window.journeys, run) else "ui.shelf.finished"
    title = t(window.journeys.journey(run["journeyId"])["title"])
    row = Adw.ActionRow(use_markup=False, title=title,
                        subtitle=t(key, start=short_date(run["startDay"]),
                                   end=short_date(end) if end else "…"))
    if run["runId"] in window.journeys.removable():
        button = Gtk.Button(icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER,
                            width_request=44, height_request=44, css_classes=["flat"],
                            tooltip_text=t("ui.preview.remove"))
        button.update_property([Gtk.AccessibleProperty.LABEL],
                               [f"{t('ui.preview.remove')}: {title}"])
        button.connect("clicked", lambda *_a: remove(window, run))
        row.add_suffix(button)
    return row


def hint():
    return _("Removing a journey you ended also removes what it built. Your tasks stay.")


def remove(window, run):
    """At once; Undo writes the records back as they were."""
    model, before = window.journeys, {}

    def make():
        stored = model.records()
        changes = engine.action("removeRun", model.view, stored, run["runId"])
        before.update({key: stored.get(key, "") for key in changes})
        return changes
    title = GLib.markup_escape_text(t(model.journey(run["journeyId"])["title"]))
    if not model.apply(make, "removeRun") or not before:
        return  # refused, or it can no longer be removed (a sync)
    toast = Adw.Toast(title=t("ui.preview.removed", title=title),
                      button_label=t("ui.action.undo"))
    toast.connect("button-clicked", lambda *_a: model.apply(lambda: before, "undo"))
    window.toasts.add_toast(toast)

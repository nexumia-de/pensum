"""The finished journeys as rows, and removing one the user ended early
(#205): on the shelf and on the page of the moment where it stands. A
journey walked to its end left a habit and stays. The tasks stay too."""
from gi.repository import Adw, GLib, Gtk

from pensum.game import engine, records
from pensum.game.content import t
from pensum.game.sentences import short_date
from pensum.i18n import _


def ended_early(model, anchor_id=None):
    """The runs the user ended before the last station (they left no
    habit), all or those of one moment."""
    return [run for run in (model.view or {}).get("finished") or ()
            if not run.get("habit") and model.journey(run["journeyId"])
            and (anchor_id is None or (run.get("anchor") or {}).get("id") == anchor_id)]


def journey_row(window, run):
    """A finished journey with its days; one ended early can be removed."""
    done = [i for i, s in enumerate(run["stations"]) if s["state"] == "done"]
    end = run["stations"][done[-1]].get("doneDay") if done else None
    key = "ui.shelf.finished" if len(done) == len(run["stations"]) else "ui.shelf.ended"
    title = t(window.journeys.journey(run["journeyId"])["title"])
    row = Adw.ActionRow(use_markup=False, title=title,
                        subtitle=t(key, start=short_date(run["startDay"]),
                                   end=short_date(end) if end else "…"))
    if not run.get("habit"):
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


def _changes(model, run):
    """Every record of the run withdrawn. Where other journeys stand at its
    moment and it was the first, their kind of thing came from it: it is
    kept as the place's, so a house does not turn into a well."""
    run_id = run["runId"]
    changes = {key: "" for key in records.of_run(model.records(), run_id)}
    place = next((p for p in model.view["valley"]
                  if p["things"] and p["things"][0]["runId"] == run_id), None)
    if place and len(place["things"]) > 1 and not place["chosen"].get("ladder"):
        changes.update(engine.action("choosePlaceKind", model.view, place["anchorId"],
                                     place["things"][0]["ladder"]))
    return changes


def remove(window, run):
    """At once; Undo writes the records back as they were."""
    model, before = window.journeys, {}

    def make():
        changes = _changes(model, run)
        stored = model.records()
        before.update({key: stored.get(key, "") for key in changes})
        return changes
    title = GLib.markup_escape_text(t(model.journey(run["journeyId"])["title"]))
    if not model.apply(make, "removeRun"):
        return
    toast = Adw.Toast(title=t("ui.preview.removed", title=title),
                      button_label=t("ui.action.undo"))
    toast.connect("button-clicked", lambda *_a: model.apply(lambda: before, "undo"))
    window.toasts.add_toast(toast)

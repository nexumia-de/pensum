"""What a journey is, at the top of its start page (QuestArc docs/behaviour.md,
screen 2, which Pensum folds into screen 3, #118): its description, its
author and every station as a plan sentence. An own journey's page
exports it, and removes it while no run uses it (#80)."""
from gi.repository import Adw, Gtk

from pensum.game import engine, own, records
from pensum.game.content import t
from pensum.game.sentences import plan_sentence
from pensum.i18n import _


def about(page, journey):
    page.text(t(journey["description"]))
    if journey.get("author"):
        page.text(t("ui.journey.author", name=journey["author"]), "dimmed", "caption")
    group = page.group(t("ui.preview.stations"))
    for index, stage in enumerate(journey["stages"], 1):
        row = Adw.ActionRow(title=plan_sentence(stage), title_lines=0)
        number = Gtk.Label(label=str(index))
        number.add_css_class("numeric")
        number.add_css_class("dimmed")
        row.add_prefix(number)
        group.add(row)


def own_group(page, journey):
    """Export as a File and Remove This Journey, for an own journey only."""
    if not own.is_own(journey["id"]):
        return
    from pensum.ui.journey import own_file
    group = page.group(_("Your Own"))
    for title, action in ((_("Export as a File"),
                           lambda: own_file.export_journey(page.window, journey)),
                          (_("Remove This Journey"), lambda: remove(page, journey))):
        row = Adw.ActionRow(title=title, activatable=True)
        row.connect("activated", lambda _r, a=action: a())
        group.add(row)


def remove(page, journey):
    """Only while no run uses it (the engine decides); Undo brings the
    record back."""
    window, model = page.window, page.model
    key = own.KEY + journey["id"]
    before = {k: v for k, v in records.load(window.ds).items() if k == key}
    try:
        changes = engine.action("forgetJourney", model.view or
                                {"paused": [], "finished": [], "readOnly": []}, journey["id"])
    except engine.EngineError:
        changes = {}
    if not changes:
        window.toast(_("A journey you have walked stays."))
        return
    if not model.apply(lambda: changes, "forgetJourney"):
        return
    window.nav.pop()
    toast = Adw.Toast(title=_("Journey removed"), button_label=t("ui.action.undo"))
    toast.connect("button-clicked", lambda *_a: model.apply(lambda: before, "undo"))
    window.toasts.add_toast(toast)

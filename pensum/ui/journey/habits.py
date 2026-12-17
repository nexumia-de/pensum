"""The habits finished journeys leave (QuestArc docs/behaviour.md, flow
F and screen 7) and their banners: at most one per habit, the question
after graduation, the offer to graduate (with **Not Now**, a choice
written through `graduateLater`), its weekly look back, or, when
nothing else is asked, that its task's reminder may not be needed any
more (`reminder_banner.py`). Each is put aside on this device when
closed; the shelf keeps the quiet way to all."""
from pensum.game.content import t
from pensum.game.sentences import habit_name
from pensum.ui.journey.banner_card import banner_box
from pensum.ui.journey.banners import iso_week
from pensum.ui.journey.reminder_banner import reminder_banner


def habits_of(model):
    """(run, journey, stage, habit) of every finished journey with a habit."""
    found = []
    for run in (model.view or {}).get("finished") or ():
        habit = run.get("habit")
        journey = model.journey(run["journeyId"])
        stage = next((s for s in (journey or {}).get("stages", ())
                      if habit and s["id"] == habit["stageId"]), None)
        if habit and stage:
            found.append((run, journey, stage, habit))
    return found


def habit_of(model, run_id):
    return next((h for h in habits_of(model) if h[0]["runId"] == run_id), None)


def habit_banners(page, anchor_id=None):
    model, window = page.model, page.window
    today = model.view["todayStr"]
    seen = window.settings.seen
    out = []
    for run, _journey, stage, habit in habits_of(model):
        if anchor_id is not None and (run.get("anchor") or {}).get("id") != anchor_id:
            continue
        name = habit_name(stage, run.get("anchor"))
        run_id = run["runId"]
        due = (habit.get("graduated") or {}).get("checkDue")
        if due and f"still:{run_id}:{stage['id']}:{due}" not in seen:
            out.append(banner_box(t("ui.banner.still", habit=name),
                                  (t("ui.action.answer"), lambda r=run_id: page.show_still(r))))
        elif habit.get("canGraduate") and not habit.get("offerQuietUntil"):
            out.append(banner_box(
                t("ui.banner.graduate", habit=name),
                (t("ui.action.not-now"), lambda r=run: model.action("graduateLater", r, today)),
                (t("ui.action.look"), lambda r=run_id: page.show_graduate(r))))
        elif habit.get("checkinDue") and \
                f"checkin:{run_id}:{stage['id']}:{iso_week(today)}" not in seen:
            text = "ui.banner.habit-checkin-4" if habit.get("fourWeekly") \
                else "ui.banner.habit-checkin"
            out.append(banner_box(t(text, habit=name),
                                  (t("ui.action.answer"),
                                   lambda r=run_id: page.show_checkin(r))))
        else:
            out += reminder_banner(page, run_id, stage["id"], habit.get("reminder"),
                                   iso_week(today), t("ui.banner.habit-fade", habit=name))
    return out

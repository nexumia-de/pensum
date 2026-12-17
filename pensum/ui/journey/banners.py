"""The notice under the current station's card (QuestArc docs/behaviour.md,
screen 4): at most one, the first that applies: paused, the card after a
long break, a hard week with the earlier step and the user's reason, the
weekly look back, a new learning nugget, QuestArc's words about the
task's reminder (`reminder_banner.py`). `notice.py` adds the habits
after these. Closed notices are remembered in Pensum's settings."""
from datetime import date

from pensum.game.content import t
from pensum.game.sentences import short_date
from pensum.store import dates
from pensum.ui.journey.banner_card import banner_box
from pensum.ui.journey.come_back import come_back_card
from pensum.ui.journey.reminder_banner import question, reminder_banner
from pensum.i18n import _


def iso_week(day):
    year, week, _ = date.fromisoformat(day).isocalendar()
    return f"{year}-W{week:02d}"


def _banner(title, button, on_click):
    return banner_box(title, *([(button, on_click)] if button else []))


def banners(page, run, journey, index):
    """[] or one notice."""
    model, window = page.model, page.window
    today = model.view["todayStr"]
    stage = journey["stages"][index]
    seen = window.settings.seen

    def close(key):
        if key not in seen:
            seen.append(key)
            window.save_settings()
        page.refresh()

    if run["paused"]:
        pauses = sorted(k for k in model.records() if k.startswith(f"pause:{run['runId']}:"))
        last = pauses[-1] if pauses else None
        by_user = last and (model.records().get(last) or {}).get("action") == "pause" and \
            (model.records().get(last) or {}).get("source") == "user"
        if by_user:
            return [_banner(t("ui.banner.paused", date=short_date(last.split(":")[2])),
                            t("ui.action.resume"),
                            lambda: model.action("resumeJourney", run["runId"], today))]
        return [_banner(_("Paused: the task's repeat is paused. Paused days don't count."),
                        None, None)]

    # After a long break one card stands alone instead of the banners.
    if run.get("comeBack"):
        return [come_back_card(page, run, journey)]

    key = f"fallback:{run['runId']}:{today}"
    if run["offerFallback"] and key not in seen:
        previous = journey["stages"][index - 1] if index > 0 else None
        text = t("ui.banner.fallback", action=t(previous["plan"]["action"])) if previous \
            else t("ui.banner.fallback-first")
        if run.get("why"):
            text += " " + t("ui.banner.why", why=run["why"])
        plan = (run.get("planCheck") or {}).get("plan")
        if plan:
            text += " " + t("ui.check.yours", plan=plan)
        return [_banner(text, t("ui.action.got-it"), lambda: close(key))]

    week_key = f"checkin:{run['runId']}:{stage['id']}:{iso_week(today)}"
    if run["checkinDue"] and week_key not in seen:
        return [_banner(t("ui.banner.checkin"), t("ui.action.answer"), page.show_checkin)]

    nugget_key = f"nugget:{run['runId']}:{stage['id']}"
    if stage.get("nugget") and nugget_key not in seen and \
            run["stations"][index]["state"] != "ahead":
        return [_banner(t("ui.banner.nugget", nugget=t(stage["nugget"])),
                        t("ui.action.got-it"), lambda: close(nugget_key))]
    accepted = run["stations"][index].get("acceptedDay") or today
    age = (dates.parse_day(today) - dates.parse_day(accepted)).days
    return reminder_banner(page, run["runId"], stage["id"], run.get("reminder"),
                           iso_week(today), t("ui.banner.fade"),
                           question(run, "ui.banner.reminder"), age)

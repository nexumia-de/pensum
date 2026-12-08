"""Starting a journey and setting up its task on Day Planner's journey
pages (QuestArc docs/behaviour.md, screen 3 and flow B,
docs/questarc-coverage.md): Pick a date, what the journey builds, and
why a station has no task (gone, ended, the earlier task). Needs a
display and the engine (PENSUM_QUESTARC_DIR, PENSUM_GJS)."""
import os

import pytest

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    pytest.skip("needs a display", allow_module_level=True)

from gi.repository import Adw, Gtk  # noqa: E402

from pensum.game import content, records  # noqa: E402
from pensum.store import dates, tasks  # noqa: E402
from pensum.store.dataset import Context  # noqa: E402
from pensum.store.repeat import instances, rules  # noqa: E402
from journey_support import (button, fresh, iterate, labels, needs_engine, started,  # noqa: E402
                             valid, window_with)

pytestmark = needs_engine


def start_page(window, journey_id="gentle-morning", anchor_id=None):
    from pensum.ui.journey.start_page import StartPage
    window.show_journey()
    window.nav.push(StartPage(window, journey_id, anchor_id))
    iterate()
    return window.visible_page()


def run_records(window):
    return {k: v for k, v in window.journeys.records().items()
            if k.startswith(("run:", "build:"))}


def test_pick_a_date_starts_on_that_day_and_never_before_today(app, tmp_path):
    window = window_with(app, tmp_path, fresh())
    start = start_page(window)
    today = window.ds.today()
    later = dates.shift_day(today, 10)
    start._pick(later)
    assert start.date_check.get_active() and start.day == later
    start._pick(dates.shift_day(today, -3))
    assert start.day == today
    start._pick(later)
    start._main()
    iterate()
    run = next(v for k, v in run_records(window).items() if k.startswith("run:"))
    assert run["startDay"] == later
    valid(window)
    window.close()


def when_rows(widget):
    """The check buttons of "When to start", in order, with their row titles."""
    found = []
    child = widget.get_first_child()
    while child:
        if isinstance(child, Adw.ActionRow) and isinstance(child.get_activatable_widget(),
                                                           Gtk.CheckButton):
            found.append((child.get_title(), child.get_activatable_widget()))
        found += when_rows(child)
        child = child.get_next_sibling()
    return found


def when_options(page):
    """Only the rows from Today to Pick a date."""
    rows = when_rows(page)
    first = next(i for i, (title, _) in enumerate(rows) if title == content.t("ui.start.today"))
    last = next(i for i, (title, _) in enumerate(rows) if title == content.t("ui.start.date"))
    return rows[first:last + 1]


@pytest.mark.parametrize("today, tomorrow", [
    ("2026-12-02", "2026-12-03"),  # Wednesday
    ("2026-12-05", "2026-12-06"),  # Saturday: Sunday is not Monday
    ("2026-12-06", None),  # Sunday: tomorrow is next Monday
    ("2026-12-31", None),  # tomorrow is the 1st
])
def test_tomorrow_is_offered_between_today_and_next_monday(app, tmp_path, monkeypatch,
                                                           today, tomorrow):
    """QuestArc's `ui.start.tomorrow` row, left out when tomorrow is next
    Monday or the 1st (docs/decisions/start-tomorrow.md there)."""
    from pensum.game import sentences
    from pensum.ui.journey import start_page as page
    window = window_with(app, tmp_path, fresh())
    monkeypatch.setattr(window.ds, "today", lambda: today)
    monkeypatch.setattr(page, "t", lambda key, **p: content.t(key, **p)
                        if key != "ui.start.tomorrow" else "Tomorrow, " + p.get("date", "{date}"))
    start = start_page(window)
    rows = when_options(start)
    titles = [title for title, _ in rows]
    assert titles[0] == content.t("ui.start.today")
    if tomorrow is None:
        assert not any(title.startswith("Tomorrow, ") for title in titles)
        return
    want = f"Tomorrow, {sentences.short_date(tomorrow)}"
    assert titles[1] == want and len(titles) == 5
    rows[1][1].set_active(True)
    assert start.day == tomorrow
    rows[0][1].set_active(True)
    assert start.day == today


def test_without_the_text_in_the_pinned_questarc_there_is_no_tomorrow_row(app, tmp_path):
    """The pinned release may not have `ui.start.tomorrow` yet: no row
    then, never the bare key."""
    if content.t("ui.start.tomorrow") != "ui.start.tomorrow":
        pytest.skip("this QuestArc has the text")
    window = window_with(app, tmp_path, fresh())
    titles = [title for title, _ in when_options(start_page(window))]
    assert not any("tomorrow" in title.lower() for title in titles) and len(titles) <= 4


def test_a_day_selected_in_the_calendar_is_the_start_day(app, tmp_path):
    """The path a tap takes: the calendar's `day-selected` -> `_on_calendar`
    -> `_pick` -> Start -> `startJourney`. Selecting the day in code stands
    in for the tap; the popover and the touch itself are not exercised."""
    from gi.repository import GLib
    window = window_with(app, tmp_path, fresh())
    start = start_page(window)
    today = window.ds.today()
    assert start.day == today and not start.date_check.get_active()
    tomorrow = dates.shift_day(today, 1)
    year, month, day = (int(part) for part in tomorrow.split("-"))
    start.calendar.select_day(GLib.DateTime.new_local(year, month, day, 12, 0, 0))
    iterate()
    assert start.date_check.get_active() and start.day == tomorrow
    assert start.date_row.get_subtitle()
    start._main()
    iterate()
    run = next(v for k, v in run_records(window).items() if k.startswith("run:"))
    assert run["startDay"] == tomorrow
    station = window.journeys.active()["stations"][0]
    assert station["acceptedDay"] == tomorrow
    valid(window)
    window.close()


def test_the_suggested_build_writes_nothing_and_a_change_is_written(app, tmp_path):
    window = window_with(app, tmp_path, fresh())
    start = start_page(window)
    journey = content.journey("gentle-morning")
    assert start.build.chosen == (journey.get("build") or {}).get("ladder", "home")
    assert any(s.startswith("You build: ") for s in labels(start.build.group))
    other = next(name for name in content.ladders() if name != start.build.chosen)
    start.build._choose(other)
    assert start.build.changes("x") == {"build:x": {"ladder": other}}
    start.build._choose(start.build.suggested)
    assert start.build.changes("x") == {}
    start.build._choose(other)
    start._main()
    iterate()
    built = [v for k, v in run_records(window).items() if k.startswith("build:")]
    assert built == [{"ladder": other}]
    assert window.journeys.active()["build"]["ladder"] == other
    valid(window)
    window.close()


def test_a_further_journey_at_a_moment_builds_more_of_the_same(app, tmp_path):
    from pensum import demo_journey
    ds = fresh()
    records.write(ds, {"anchor:up": {"kind": "routine", "words": "getting up"}})
    demo_journey.finished(ds, ds.today(), anchor_id="up")
    window = window_with(app, tmp_path, ds)
    start = start_page(window, "walk-after-lunch", "up")
    assert start.build.further()
    assert start.build.group.get_description() == content.t("ui.start.grows-on")
    assert start.build.changes("x") == {}
    window.close()


def setup_page(window):
    from pensum.ui.journey.setup_page import SetupPage
    window.show_run()
    window.nav.push(SetupPage(window))
    iterate()
    return window.visible_page()


def test_a_journey_that_starts_later_says_so_where_its_task_is_set_up(app, tmp_path):
    """Using a task the user already has leaves today's instance in Today
    (their task stays theirs), so the page names the day the journey starts."""
    from pensum.game.sentences import short_date
    ds = fresh()
    today = ds.today()
    tomorrow = dates.shift_day(today, 1)
    task = tasks.add_task(ds, "Water", Context.today())
    rule = rules.make_recurring(ds, task["id"], rules.schedule_fields("DAILY", today))
    started(ds, start=tomorrow)
    window = window_with(app, tmp_path, ds)
    page = setup_page(window)
    hint = content.t("ui.card.starts", date=short_date(tomorrow))
    assert hint in labels(page) and "Water" in labels(page)
    page._use(window.journeys.active(), content.journey("gentle-morning")["stages"][0], rule)
    iterate()
    assert [t["dueDay"] for t in window.ds.tasks.values() if t.get("repeatCfgId")] == [today]
    valid(window)
    window.close()


def test_a_journey_that_starts_today_names_no_start_day(app, tmp_path):
    ds = fresh()
    started(ds)
    window = window_with(app, tmp_path, ds)
    assert not [text for text in labels(setup_page(window)) if "starts on" in text]
    window.close()


def test_a_station_whose_task_is_gone_says_so(app, tmp_path):
    from pensum import demo_journey
    ds = fresh()
    demo_journey.met(ds, ds.today())
    window = window_with(app, tmp_path, ds)
    bound = window.journeys.records()["binding:walk:water"]["taskId"]
    for task_id in [i for i, t in window.ds.tasks.items()
                    if t.get("repeatCfgId") == "walk-water" or i == bound]:
        tasks.delete(window.ds, task_id)
    rules.delete(window.ds, "walk-water")
    window.changed()
    window.journeys.refresh_now()
    assert window.journeys.active()["stations"][0]["state"] == "unbound"
    page = setup_page(window)
    assert content.t("ui.setup.gone") in labels(page)
    valid(window)
    window.close()


def test_starting_smaller_on_an_ended_task_says_it_ended(app, tmp_path):
    from pensum import demo_journey
    ds = fresh()
    demo_journey.come_back(ds, ds.today())
    first = content.journey(demo_journey.JOURNEY)["stages"][0]["id"]
    cfg = ds.data["taskRepeatCfg"]["entities"][f"walk-{first}"]
    cfg["repeatUntilDay"] = dates.shift_day(ds.today(), -1)
    window = window_with(app, tmp_path, ds)
    run = window.journeys.active()
    assert window.journeys.action("stepBack", run, window.ds.today(), {"pause": False})
    assert window.journeys.active()["stations"][0]["state"] == "unbound"
    page = setup_page(window)
    assert content.t("ui.setup.ended") in labels(page)
    valid(window)
    window.close()


def test_the_next_station_names_the_earlier_task_and_opens_it(app, tmp_path):
    from pensum import demo_journey
    ds = fresh()
    demo_journey.met(ds, ds.today())
    # Today's task of the first station, not yet done.
    cfg = ds.data["taskRepeatCfg"]["entities"]["walk-water"]
    cfg["lastTaskCreationDay"] = dates.shift_day(ds.today(), -1)
    assert instances.create_for(ds, cfg, ds.today(), dates.now_ms())
    window = window_with(app, tmp_path, ds)
    run = window.journeys.active()
    journey = window.journeys.journey(run["journeyId"])
    assert window.journeys.action("continueJourney", run, journey, window.ds.today())
    assert window.journeys.active()["stations"][1]["state"] == "unbound"
    page = setup_page(window)
    assert content.t("ui.setup.open-earlier") in labels(page)
    row = next(r for r in _rows(page) if r.get_title() == content.t("ui.setup.open-earlier"))
    row.emit("activated")
    iterate()
    assert window.visible_page().get_tag().startswith("task-")
    valid(window)
    window.close()


def _rows(widget):
    from gi.repository import Adw
    found = [widget] if isinstance(widget, Adw.ActionRow) else []
    child = widget.get_first_child()
    while child:
        found += _rows(child)
        child = child.get_next_sibling()
    return found


def test_a_habit_whose_task_is_gone_gets_a_task_again_from_the_shelf(app, tmp_path):
    from pensum import demo_journey
    ds = fresh()
    stage_id = demo_journey.finished(ds, ds.today())
    rules.delete(ds, f"walk-{stage_id}")
    window = window_with(app, tmp_path, ds)
    habit = window.journeys.view["finished"][0]["habit"]
    assert habit["state"] == "unbound"
    window.show_journey()
    window.journey_page.show_shelf()
    iterate()
    shelf = window.visible_page()
    assert content.t("ui.shelf.no-task") in labels(shelf)
    button(shelf, content.t("ui.action.setup")).emit("clicked")
    iterate()
    setup = window.visible_page()
    assert setup.run_id == "walk"
    assert not any(s == content.t("ui.action.skip-stage") for s in labels(setup))
    setup._main()
    iterate()
    assert window.journeys.view["finished"][0]["habit"]["state"] == "maintained"
    assert window.visible_page() is shelf
    valid(window)
    window.close()


# --- #118: Start sets up the task, and the home never ends in a dead end ---

def stage_tasks(window):
    return [t for t in window.ds.tasks.values() if t.get("repeatCfgId")]


def test_start_starts_the_journey_and_creates_its_task_in_one_go(app, tmp_path):
    window = window_with(app, tmp_path, fresh())
    start = start_page(window)
    # The preview is part of the start page: the stations and no second Start.
    assert content.t("ui.preview.stations") in labels(start)
    assert start.get_title() == content.t(content.journey("gentle-morning")["title"])
    assert not hasattr(start.task, "expander")  # no recurring task to follow
    start._main()
    iterate(40)
    assert type(window.visible_page()).__name__ == "RunPage"
    assert window.journeys.active()["stations"][0]["state"] == "current"
    made = stage_tasks(window)
    assert len(made) == 1 and made[0]["dueDay"] == window.ds.today()
    assert made[0]["id"] in window.ds.tag_entities["TODAY"]["taskIds"]
    valid(window)
    window.close()


def test_start_can_follow_a_recurring_task_the_user_has(app, tmp_path):
    ds = fresh()
    task = tasks.add_task(ds, "Water", Context.today())
    rule = rules.make_recurring(ds, task["id"], rules.schedule_fields("DAILY", ds.today()))
    window = window_with(app, tmp_path, ds)
    start = start_page(window)
    assert start.task.expander.get_title() == "Follow a Task I Have…"
    assert "Water" in labels(start.task.expander)
    assert start.task.cfg is None  # a new task is the default
    check = next(w for w in _checks(start.task.expander))
    check.set_active(True)
    assert start.task.cfg["id"] == rule["id"]
    start._main()
    iterate(40)
    assert window.journeys.active()["stations"][0]["state"] == "current"
    assert [t["id"] for t in stage_tasks(window)] == [task["id"]]
    valid(window)
    window.close()


def _checks(widget):
    found = [widget] if isinstance(widget, Gtk.CheckButton) else []
    child = widget.get_first_child()
    while child:
        found += _checks(child)
        child = child.get_next_sibling()
    return found


def test_a_station_without_a_task_offers_set_up_on_the_home(app, tmp_path):
    ds = fresh()
    started(ds)
    window = window_with(app, tmp_path, ds)
    window.show_journey()
    iterate()
    home = window.visible_page()
    assert home.main_button.get_label() == content.t("ui.action.setup")
    assert "suggested-action" in home.main_button.get_css_classes()
    assert home.bottom.get_visible()
    home.main_button.emit("clicked")
    iterate()
    setup = window.visible_page()
    assert setup.get_tag() == "journey-setup"
    # No recurring task to use: no empty "Use an existing task" section.
    assert content.t("ui.setup.existing") not in labels(setup)
    setup._main()  # Create the task
    iterate(40)
    window.show_journey()
    iterate()
    # With its task the journey grows: the bottom bar goes (#117) and
    # A New Moment stays the pill at the end of the page.
    home = window.visible_page()
    assert not home.bottom.get_visible()
    assert home.new_button.get_label() == content.t("ui.anchor.new")
    valid(window)
    window.close()

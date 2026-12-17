"""Small design fixes of #123: one date format, one way to show time
worked and the running timer, the Focus icon, the Daily Summary's words,
the journey tick's toast, journey banners as cards, the journey list,
the start page's reason and no reminder sentence at set-up."""
import os

import pytest

from pensum import day_text, duration


def test_time_worked_shows_seconds_only_in_the_first_minute():
    assert duration.format_spent(0) == "0m"
    assert duration.format_spent(4_000) == "4s"
    assert duration.format_spent(59_999) == "59s"
    assert duration.format_spent(60_000) == "1m"
    assert duration.format_spent(5_400_000) == "1h 30m"


def test_one_date_format(monkeypatch):
    monkeypatch.setenv("LANG", "C.UTF-8")
    assert day_text.short_date("2026-12-06") == "6 Dec"
    assert day_text.day_label("2026-12-06", "2026-12-01") == "Sun, 6 Dec"
    assert day_text.day_label("2027-01-04", "2026-12-01") == "Mon, 4 Jan 2027"
    from pensum.game.sentences import short_date
    from pensum.ui.planner_page import day_title
    assert short_date("2026-12-06") == "6 Dec"
    assert day_title("2026-12-06", "2026-12-04") == "Sun, 6 Dec"
    assert day_title("2026-12-04", "2026-12-04") == "Today"


def test_dates_follow_the_language(monkeypatch):
    monkeypatch.setenv("LANG", "de_DE.UTF-8")
    assert day_text.day_label("2026-12-06", "2026-12-01") == "So, 6. Dez."
    assert day_text.short_date("2026-05-01") == "1. Mai"


if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    pytest.skip("needs a display", allow_module_level=True)

from pensum import demo  # noqa: E402
from pensum.game import content, stages  # noqa: E402
from pensum.store import tasks, tracking  # noqa: E402
from pensum.store.dataset import Context  # noqa: E402
from journey_support import (buttons, fresh, iterate, labels, needs_engine,  # noqa: E402
                             started, valid, window_with)


@pytest.fixture
def window(app, tmp_path):
    shown = window_with(app, tmp_path, demo.create())
    yield shown
    shown.close()


def test_the_running_timer_reads_the_same_everywhere(window):
    from pensum.ui.task_page import TaskPage
    from pensum.ui.task_row import TaskRow
    task = tasks.add_task(window.ds, "Write", Context.today())
    window.timer.toggle(task["id"])
    window.timer._since -= 4_000  # four seconds ago
    page = TaskPage(window, task["id"])
    window.nav.push(page)
    iterate()
    row = TaskRow(window, task["id"], context=Context.today())
    row.refresh()
    assert row.get_subtitle() == "4s"
    assert row.play.get_icon_name() == "media-playback-stop-symbolic"
    assert page.timer_row.get_subtitle() == "4s in total, 4s today"
    window.tracker_bar.refresh()
    assert window.tracker_bar.time.get_label() == "4s today"
    window.timer.stop()


def test_focus_is_an_hourglass(window):
    from gi.repository import Gtk
    from pensum.ui.task_page import TaskPage
    task = tasks.add_task(window.ds, "Write", Context.today())
    page = TaskPage(window, task["id"])
    icons = [b.get_icon_name() for b in buttons(page)]
    assert "pensum-focus-symbolic" in icons and "alarm-symbolic" not in icons
    theme = Gtk.IconTheme.get_for_display(window.get_display())
    assert theme.has_icon("pensum-focus-symbolic")


def test_the_summary_lists_what_was_worked_on(window):
    from pensum.ui.summary_page import SummaryPage
    today = window.ds.today()
    done = tasks.add_task(window.ds, "Done one", Context.today())
    tracking.set_time_on_day(window.ds, done["id"], today, 60 * 60_000)
    tasks.set_done(window.ds, done["id"], True)
    worked = tasks.add_task(window.ds, "Only worked on", Context.today())
    tracking.set_time_on_day(window.ds, worked["id"], today, 30 * 60_000)
    page = SummaryPage(window)
    assert page.done.get_title() == "Worked On Today"
    assert page.done.get_description().startswith("Worked: ")
    assert " · Done: " in page.done.get_description()
    assert "tasks done" not in page.done.get_description()
    assert {"Done one", "Only worked on"} <= set(labels(page))


@needs_engine
def test_a_tick_toast_fits_and_shows_the_journey(app, tmp_path):
    ds = fresh()
    journey = started(ds)
    window = window_with(app, tmp_path, ds)
    task = stages.create_stage_task(window.ds, "r", journey["stages"][0], window.ds.today(),
                                    view=window.journeys.view)
    window.changed()
    window.journeys.refresh_now()
    toasts = []
    add_toast = window.toasts.add_toast
    window.toasts.add_toast = lambda toast: (toasts.append(toast), add_toast(toast))
    tasks.set_done(window.ds, task["id"], True)
    window.changed()
    window.journeys.refresh_now()
    title = toasts[-1].get_title()
    assert title.startswith("1 of ") and ": done" not in title
    assert toasts[-1].get_button_label() == "Show"
    toasts[-1].emit("button-clicked")
    iterate()
    assert type(window.visible_page()).__name__ == "RunPage"
    valid(window)
    window.close()


@needs_engine
def test_journeys_are_easy_to_scan_and_banners_are_cards(app, tmp_path):
    from gi.repository import Adw
    from pensum.ui.journey.choose_page import ChoosePage
    from pensum.ui.journey.start_page import StartPage
    window = window_with(app, tmp_path, fresh())
    choose = ChoosePage(window)
    rows = []

    def collect(widget):
        if isinstance(widget, Adw.ActionRow) and widget.get_activatable():
            rows.append(widget)
        child = widget.get_first_child()
        while child:
            collect(child)
            child = child.get_next_sibling()
    collect(choose)
    first = content.builtin()[0]
    row = next(r for r in rows if r.get_title() == content.t(first["title"]))
    assert row.get_subtitle_lines() == 1 and "\n" not in row.get_subtitle()
    start = StartPage(window, "gentle-morning")
    question = content.t(content.journey("gentle-morning")["why"])
    assert start.why_row.get_title() == content.t("ui.start.why.private")
    assert any(question in text for text in labels(start))
    window.close()

    # The nugget on the journey page is a card, not an AdwBanner.
    ds = fresh()
    started(ds)
    window = window_with(app, tmp_path / "run", ds)
    window.show_run()
    iterate()
    page = window.visible_page()
    found, cards = [], []

    def banners(widget):
        if isinstance(widget, Adw.Banner):
            found.append(widget)
        if widget.has_css_class("pensum-journey-banner"):
            cards.append(widget)
        child = widget.get_first_child()
        while child:
            banners(child)
            child = child.get_next_sibling()
    banners(page)
    assert found == [] and cards
    window.close()

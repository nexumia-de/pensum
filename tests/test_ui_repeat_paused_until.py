"""The Repeat page of a rule paused until a day (#196) in the real
window. Needs a display."""
from test_ui import iterate, new_window  # noqa: F401

from pensum.day_text import short_date  # noqa: E402
from pensum.store import dates, defaults, validate  # noqa: E402
from pensum.store.dataset import Dataset  # noqa: E402
from pensum.store.repeat import instances  # noqa: E402
from pensum.ui.repeat_page import RepeatPage, describe  # noqa: E402


def open_page(app, tmp_path, resume_in):
    """The window and the Repeat page of a daily rule whose pause ends in
    `resume_in` days; its last copy is yesterday's."""
    now = dates.now_ms()
    ds = Dataset(defaults.fresh_dataset(now))
    today = ds.today(now)
    cfg = defaults.get("taskRepeatCfg")
    cfg.update(id="r", title="Walk", repeatCycle="DAILY", startDate="2026-01-01",
               lastTaskCreationDay="1970-01-01")
    ds.data["taskRepeatCfg"]["ids"].append("r")
    ds.data["taskRepeatCfg"]["entities"]["r"] = cfg
    task_id = instances.create_due(ds, now - 86_400_000)[0]["id"]
    cfg.update(isPaused=True, resumeOnDay=dates.shift_day(today, resume_in))
    window = new_window(app, tmp_path, ds)
    page = RepeatPage(window, task_id)
    window.nav.push(page)
    iterate()
    return window, page


def test_the_page_shows_the_resume_day_and_a_tap_resumes(app, tmp_path):
    window, page = open_page(app, tmp_path, 6)
    cfg = window.ds.data["taskRepeatCfg"]["entities"]["r"]
    day = short_date(cfg["resumeOnDay"], window.ds.today())
    assert page.pause_row.get_active()
    assert page.pause_row.get_subtitle() == f"No new tasks before {day}"
    assert describe(cfg, window.ds.today()) == f"Every day (paused until {day})"
    page.pause_row.set_active(False)
    iterate()
    assert cfg["isPaused"] is False and "resumeOnDay" not in cfg
    page.pause_row.set_active(True)
    iterate()
    assert cfg["isPaused"] is True and "resumeOnDay" not in cfg
    assert page.pause_row.get_subtitle() == "No new tasks while paused"
    assert describe(cfg, window.ds.today()) == "Every day (paused)"
    assert validate.problems(window.ds.data) == []
    window.close()


def test_a_pause_that_is_over_shows_as_running(app, tmp_path):
    window, page = open_page(app, tmp_path, 0)
    cfg = window.ds.data["taskRepeatCfg"]["entities"]["r"]
    assert not page.pause_row.get_active()
    assert page.pause_row.get_subtitle() == "No new tasks while paused"
    assert describe(cfg, window.ds.today()) == "Every day"
    # Looking at the page changes nothing; pausing again starts a new pause.
    assert cfg["isPaused"] is True and cfg["resumeOnDay"] == window.ds.today()
    page.pause_row.set_active(True)
    iterate()
    assert cfg["isPaused"] is True and "resumeOnDay" not in cfg
    window.close()


def test_resuming_makes_todays_copy_at_once(app, tmp_path):
    """Not only at the next start or day change (#198)."""
    window, page = open_page(app, tmp_path, 6)
    window.settings.repeat_move_open = False
    copy = f"rpt_r_{window.ds.today()}"
    assert copy not in window.ds.tasks
    page.pause_row.set_active(False)
    iterate()
    assert copy in window.ds.tasks
    assert validate.problems(window.ds.data) == []
    window.close()

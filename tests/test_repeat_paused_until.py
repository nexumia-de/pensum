"""A rule paused until a day (`isPaused` with `resumeOnDay`, Super
Productivity 20.4) runs again from that day on without anything being
written, as its is-repeat-cfg-paused.util.ts says (#196)."""
import pytest

from journey_support import needs_engine
from pensum.game import content, engine, records, stages
from pensum.store import dates, defaults, reminders, tasks, validate
from pensum.store.dataset import Context, Dataset
from pensum.store.repeat import instances, rules
from pensum.store.repeat.instances import noon_ms

TODAY = "2026-11-04"  # a Wednesday
NOW = noon_ms(TODAY) + 3_600_000
MONDAYS = dict(repeatCycle="WEEKLY", monday=True, tuesday=False, wednesday=False,
               thursday=False, friday=False, saturday=False, sunday=False,
               startDate="2026-10-05", lastTaskCreationDay="2026-10-26")


@pytest.fixture
def ds():
    return Dataset(defaults.fresh_dataset(NOW))


def paused_rule(ds, resume=None, **fields):
    cfg = defaults.get("taskRepeatCfg")
    cfg.update(id="r", title="Walk", repeatCycle="DAILY", startDate="2026-10-01",
               lastTaskCreationDay="2026-10-26", isPaused=True)
    if resume:
        cfg["resumeOnDay"] = resume
    cfg.update(fields)
    ds.data["taskRepeatCfg"]["ids"].append("r")
    ds.data["taskRepeatCfg"]["entities"]["r"] = cfg
    return cfg


@pytest.mark.parametrize("resume, made", [
    (None, []),
    ("2026-11-05", []),
    ("2026-11-04", ["rpt_r_2026-11-04"]),
    ("2026-11-01", ["rpt_r_2026-11-04"]),
])
def test_copies_come_again_from_the_resume_day_on(ds, resume, made):
    cfg = paused_rule(ds, resume)
    assert [t["id"] for t in instances.create_due(ds, NOW)] == made
    # Nothing is written about the pause; only the creation is noted.
    assert cfg["isPaused"] is True and cfg.get("resumeOnDay") == resume
    assert cfg["lastTaskCreationDay"] == (TODAY if made else "2026-10-26")
    assert validate.problems(ds.data) == []


@pytest.mark.parametrize("move_open", [False, True])
@pytest.mark.parametrize("skip_overdue", [False, True])
def test_a_fixed_schedule_drops_the_days_inside_the_pause(ds, move_open, skip_overdue):
    """Monday 2 November fell into the pause, so it makes nothing on
    Wednesday; the Monday after it does."""
    cfg = paused_rule(ds, "2026-11-03", **MONDAYS, skipOverdue=skip_overdue)
    assert instances.create_due(ds, NOW, move_open) == []
    assert cfg["lastTaskCreationDay"] == "2026-10-26"
    later = noon_ms("2026-11-09")
    assert [t["id"] for t in instances.create_due(ds, later, move_open)] == ["rpt_r_2026-11-09"]


def test_a_day_after_the_resume_day_still_comes_late(ds):
    paused_rule(ds, "2026-11-02", **MONDAYS)
    assert [t["id"] for t in instances.create_due(ds, NOW)] == ["rpt_r_2026-11-02"]


def test_repeating_from_completion_keeps_its_due_copy(ds):
    """Due since 2 November, inside the pause: it comes when the pause ends."""
    cfg = paused_rule(ds, TODAY, repeatEvery=7, repeatFromCompletionDate=True)
    assert instances.create_due(ds, noon_ms("2026-11-03")) == []
    assert [t["id"] for t in instances.create_due(ds, NOW)] == ["rpt_r_2026-11-02"]
    assert cfg["lastTaskCreationDay"] == "2026-11-02"


@pytest.mark.parametrize("resume, comes", [(TODAY, True), ("2026-11-05", False)])
def test_ticking_off_a_waiting_rules_copy(ds, resume, comes):
    paused_rule(ds, resume, waitForCompletion=True)
    task = tasks.add_task(ds, "Walk", Context.today(), now=noon_ms("2026-10-26"))
    task.update(repeatCfgId="r", created=noon_ms("2026-10-26"))
    tasks.set_done(ds, task["id"], True, NOW)
    assert ("rpt_r_2026-11-04" in ds.tasks) is comes


@pytest.mark.parametrize("paused", [True, False])
def test_pausing_or_resuming_by_hand_removes_the_resume_day(ds, paused):
    """An old resume day would end the new pause at once in Super
    Productivity (withPausePair in its reducer)."""
    cfg = paused_rule(ds, "2026-11-01", isPaused=not paused)
    rules.set_paused(ds, "r", paused)
    assert cfg["isPaused"] is paused and "resumeOnDay" not in cfg
    assert bool(instances.create_due(ds, NOW)) is not paused
    assert validate.problems(ds.data) == []


def test_a_reminder_is_expected_unless_the_pause_has_no_end(ds):
    """The closed app waits for the resume day too."""
    cfg = paused_rule(ds, startTime="08:30", remindAt="m10")
    assert not reminders.expected(ds)
    for day in ("2026-11-01", "2026-11-10"):
        cfg["resumeOnDay"] = day
        assert reminders.expected(ds)


def journey_rule(ds, start=TODAY):
    """A journey started on `start` whose task repeats daily; its rule."""
    journey = content.journey("gentle-morning")
    records.write(ds, engine.action("startJourney", {"runId": "r", "journey": journey,
                                                     "startDay": start}))
    stages.create_stage_task(ds, "r", journey["stages"][0], start, noon_ms(start))
    return stages.rule_of_stage(ds, "r", journey["stages"][0]["id"], start)


@needs_engine
@pytest.mark.parametrize("resume, paused", [(TODAY, False), ("2026-11-05", True)])
def test_the_journey_engine_reads_the_pause_as_of_today(ds, resume, paused):
    cfg = journey_rule(ds)
    cfg.update(isPaused=True, resumeOnDay=resume)
    given = engine.host_input(ds, NOW)["repeatCfgs"]
    assert [c["isPaused"] for c in given if c["id"] == cfg["id"]] == [paused]
    assert cfg["isPaused"] is True


class FakeWindow:
    def __init__(self, ds):
        self.ds = ds

    def changed(self):
        pass

    show_run = toast = changed


@needs_engine
def test_a_journey_goes_on_from_the_resume_day(monkeypatch):
    """Day Planner saw the pause, then was closed until after the resume
    day: the resume is recorded for its day, once."""
    from pensum.ui.journey.model import JourneyModel
    now = dates.now_ms()
    today = dates.day_str(now)
    start, resume = dates.shift_day(today, -5), dates.shift_day(today, -1)
    ds = Dataset(defaults.fresh_dataset(now))
    cfg = journey_rule(ds, start)
    cfg.update(isPaused=True, resumeOnDay=resume)
    records.write(ds, engine.action("repeatPause", "r", dates.shift_day(today, -3), True))
    model = JourneyModel(FakeWindow(ds))
    model.refresh_now()
    assert records.load(ds)[f"pause:r:{resume}"] == {"action": "resume", "source": "repeat-cfg"}
    assert not model.view["active"]["paused"]
    before = records.load(ds)
    model.refresh_now()
    assert records.load(ds) == before
    assert validate.problems(ds.data) == []


@needs_engine
def test_the_users_own_pause_of_the_journey_stays():
    from pensum.ui.journey.model import JourneyModel
    now = dates.now_ms()
    today = dates.day_str(now)
    ds = Dataset(defaults.fresh_dataset(now))
    cfg = journey_rule(ds, dates.shift_day(today, -5))
    cfg.update(isPaused=True, resumeOnDay=dates.shift_day(today, -1))
    records.write(ds, engine.action("pauseJourney", "r", dates.shift_day(today, -3)))
    before = {k: v for k, v in records.load(ds).items() if k.startswith("pause:")}
    assert before
    JourneyModel(FakeWindow(ds)).refresh_now()
    assert {k: v for k, v in records.load(ds).items() if k.startswith("pause:")} == before

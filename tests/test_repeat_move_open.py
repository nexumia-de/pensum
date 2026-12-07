"""Day Planner's own choice for repeating tasks (#125): when a rule's next
day comes while an instance is still open, that instance moves to the
day instead of a second one being created. Super Productivity's rules
stay as they are when the choice is off."""
import pytest

from pensum.store import defaults, tasks, validate
from pensum.store.dataset import Context, Dataset
from pensum.store.repeat import instances
from pensum.store.repeat.instances import noon_ms

DAY = 86_400_000
NOW = noon_ms("2026-11-04") + 3_600_000  # Wednesday 4 November 2026, 13:00


@pytest.fixture
def ds():
    return Dataset(defaults.fresh_dataset(NOW))


def add_rule(ds, **fields):
    cfg = defaults.get("taskRepeatCfg")
    cfg.update(id="r", title="Walk", repeatCycle="DAILY", startDate="2026-11-01",
               lastTaskCreationDay="1970-01-01")
    cfg.update(fields)
    ds.data["taskRepeatCfg"]["ids"].append("r")
    ds.data["taskRepeatCfg"]["entities"]["r"] = cfg
    return cfg


def yesterday(ds):
    """The instance of yesterday, left open."""
    return instances.create_due(ds, NOW - DAY, move_open=True)[0]


def today_list(ds):
    return ds.list_tasks(Context.today(), "2026-11-04")[0]


def test_open_instance_moves_to_today(ds):
    cfg = add_rule(ds)
    task = yesterday(ds)
    assert task["dueDay"] == "2026-11-03"
    assert instances.create_due(ds, NOW, move_open=True) == [task]
    assert task["dueDay"] == "2026-11-04"
    assert "rpt_r_2026-11-04" not in ds.tasks
    assert today_list(ds) == [task]
    assert cfg["lastTaskCreationDay"] == "2026-11-04"
    assert instances.create_due(ds, NOW, move_open=True) == []  # idempotent
    assert validate.problems(ds.data) == []


def test_off_creates_a_second_instance_like_super_productivity(ds):
    add_rule(ds)
    yesterday(ds)
    assert [t["id"] for t in instances.create_due(ds, NOW)] == ["rpt_r_2026-11-04"]


def test_done_instance_lets_a_new_one_come(ds):
    add_rule(ds)
    task = yesterday(ds)
    tasks.set_done(ds, task["id"], True, NOW - DAY)
    assert [t["id"] for t in instances.create_due(ds, NOW, move_open=True)] == \
        ["rpt_r_2026-11-04"]


def test_instance_planned_later_stays(ds):
    from pensum.store import planning
    cfg = add_rule(ds)
    task = yesterday(ds)
    planning.schedule_day(ds, task["id"], "2026-11-06", NOW - DAY)
    assert instances.create_due(ds, NOW, move_open=True) == []
    assert task["dueDay"] == "2026-11-06"
    assert cfg["lastTaskCreationDay"] == "2026-11-04"
    assert "rpt_r_2026-11-04" not in ds.tasks


def test_newest_open_instance_moves(ds):
    add_rule(ds)
    older = instances.create_due(ds, NOW - 2 * DAY)[0]
    newer = instances.create_due(ds, NOW - DAY)[0]
    assert instances.create_due(ds, NOW, move_open=True) == [newer]
    assert (older["dueDay"], newer["dueDay"]) == ("2026-11-02", "2026-11-04")


def test_timed_rule_moves_time_and_reminder(ds):
    add_rule(ds, startTime="08:30", remindAt="m10")
    task = yesterday(ds)
    assert instances.create_due(ds, NOW, move_open=True) == [task]
    assert "dueDay" not in task
    assert task["dueWithTime"] == noon_ms("2026-11-04") - 3.5 * 3_600_000
    assert task["remindAt"] == task["dueWithTime"] - 600_000
    assert today_list(ds) == [task]
    assert validate.problems(ds.data) == []


def test_wait_for_completion_moves_the_open_one(ds):
    cfg = add_rule(ds, waitForCompletion=True)
    task = yesterday(ds)
    assert instances.create_due(ds, NOW) == []  # Super Productivity: it just waits
    cfg["lastTaskCreationDay"] = "2026-11-03"
    assert instances.create_due(ds, NOW, move_open=True) == [task]
    assert task["dueDay"] == "2026-11-04"


def test_skip_overdue_moves_nothing_to_a_past_day(ds):
    cfg = add_rule(ds, repeatEvery=7, startDate="2026-10-26", skipOverdue=True)
    task = instances.create_due(ds, noon_ms("2026-10-26"), move_open=True)[0]
    assert instances.create_due(ds, NOW, move_open=True) == []
    assert task["dueDay"] == "2026-10-26"
    assert cfg["lastTaskCreationDay"] == "2026-11-02"

"""Resuming a rule by hand drops the occurrences that passed during the
pause, as Super Productivity 20.4 does: its get-resume-cursor-changes.ts
moves the last creation to the logical yesterday (#198)."""
import pytest

from pensum.store import validate
from pensum.store.repeat import instances, rules
from pensum.store.repeat.instances import noon_ms
from test_repeat_paused_until import MONDAYS, NOW, TODAY, ds, paused_rule  # noqa: F401

YESTERDAY = "2026-11-03"


def resume_and_create(ds, now=NOW):  # noqa: F811
    rules.set_paused(ds, "r", False, now)
    made = [t["id"] for t in instances.create_due(ds, now)]
    assert validate.problems(ds.data) == []
    return made


@pytest.mark.parametrize("resume", [None, "2026-11-10"])
def test_a_day_missed_during_the_pause_stays_away(ds, resume):  # noqa: F811
    """Monday 2 November fell into the pause; the next Monday comes."""
    cfg = paused_rule(ds, resume, **MONDAYS)
    assert resume_and_create(ds) == []
    assert cfg["lastTaskCreationDay"] == YESTERDAY
    assert cfg["lastTaskCreation"] == noon_ms(YESTERDAY)
    later = noon_ms("2026-11-09")
    assert [t["id"] for t in instances.create_due(ds, later)] == ["rpt_r_2026-11-09"]


def test_todays_own_day_still_comes(ds):  # noqa: F811
    cfg = paused_rule(ds)
    assert resume_and_create(ds) == ["rpt_r_2026-11-04"]
    assert cfg["lastTaskCreationDay"] == TODAY


def test_yesterday_is_the_logical_one(ds):  # noqa: F811
    """At 2:00 with days that start at 4:00 it is still Tuesday."""
    ds.config["misc"]["startOfNextDayTime"] = "04:00"
    cfg = paused_rule(ds)
    assert resume_and_create(ds, noon_ms(TODAY) - 10 * 3_600_000) == ["rpt_r_2026-11-03"]
    cfg.update(isPaused=True, lastTaskCreationDay="2026-10-26")
    rules.set_paused(ds, "r", False, noon_ms(TODAY) - 10 * 3_600_000)
    assert cfg["lastTaskCreationDay"] == "2026-11-02"


@pytest.mark.parametrize("last", [YESTERDAY, TODAY, "2026-11-20"])
def test_the_last_creation_never_moves_back(ds, last):  # noqa: F811
    cfg = paused_rule(ds, lastTaskCreationDay=last, lastTaskCreation=noon_ms(last) + 1)
    rules.set_paused(ds, "r", False, NOW)
    assert (cfg["lastTaskCreationDay"], cfg["lastTaskCreation"]) == (last, noon_ms(last) + 1)


def test_an_old_rule_with_only_the_creation_time(ds):  # noqa: F811
    cfg = paused_rule(ds, lastTaskCreation=noon_ms(TODAY))
    del cfg["lastTaskCreationDay"]
    rules.set_paused(ds, "r", False, NOW)
    assert "lastTaskCreationDay" not in cfg and cfg["lastTaskCreation"] == noon_ms(TODAY)
    cfg.update(isPaused=True, lastTaskCreation=noon_ms("2026-10-26"))
    rules.set_paused(ds, "r", False, NOW)
    assert cfg["lastTaskCreationDay"] == YESTERDAY


def test_repeating_from_completion_keeps_its_anchor(ds):  # noqa: F811
    cfg = paused_rule(ds, repeatEvery=7, repeatFromCompletionDate=True)
    before = cfg.get("lastTaskCreation")
    rules.set_paused(ds, "r", False, NOW)
    assert (cfg["lastTaskCreationDay"], cfg.get("lastTaskCreation")) == ("2026-10-26", before)
    assert [t["id"] for t in instances.create_due(ds, NOW)] == ["rpt_r_2026-11-02"]


@pytest.mark.parametrize("fields", [{"isPaused": False}, {"resumeOnDay": "2026-11-01"}])
@pytest.mark.parametrize("paused", [True, False])
def test_only_a_resume_of_a_paused_rule_moves_it(ds, fields, paused):  # noqa: F811
    """Not a rule that runs, nor one whose pause ended by its day."""
    cfg = paused_rule(ds, **fields)
    rules.set_paused(ds, "r", paused, NOW)
    assert cfg["lastTaskCreationDay"] == "2026-10-26"


def test_pausing_moves_nothing(ds):  # noqa: F811
    cfg = paused_rule(ds)
    rules.set_paused(ds, "r", True, NOW)
    assert cfg["lastTaskCreationDay"] == "2026-10-26"

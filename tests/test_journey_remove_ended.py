"""Removing a journey the user ended early (#205): from the shelf and from
the page of its moment, with Undo; its tasks, the other journeys and the
kind of thing at the moment stay. Through the real widgets and the engine
(needs both)."""
import copy
import os

import pytest

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    pytest.skip("needs a display", allow_module_level=True)

from pensum import demo_journey  # noqa: E402
from pensum.game import content, engine, records  # noqa: E402
from journey_support import (buttons, fresh, iterate, labels, needs_engine,  # noqa: E402
                             started, valid, window_with)
from gi.repository import Adw  # noqa: E402  (after journey_support chose the version)

REMOVE = "Remove This Journey"


def ended(ds, run_id, journey_id="gentle-morning", start=None, moment="up"):
    """A journey started at a moment and ended by the user."""
    started(ds, journey_id, run_id, start)
    records.write(ds, {f"anchor:{moment}": {"kind": "routine", "words": "getting up"},
                       f"run-anchor:{run_id}": {"anchorId": moment}})
    records.write(ds, engine.action("endJourney", run_id, ds.today()))


def removers(page):
    return [b for b in buttons(page) if b.get_tooltip_text() == REMOVE]


def open_shelf(window):
    from pensum.ui.journey.shelf_page import ShelfPage
    window.nav.push(ShelfPage(window))
    iterate()
    return window.visible_page()


def open_place(window, moment="up"):
    from pensum.ui.journey.place_page import PlacePage
    window.nav.push(PlacePage(window, moment))
    iterate()
    return window.visible_page()


def undo(window, monkeypatch, press):
    """Press `press` and give back the Undo of the toast it shows."""
    toasts = []
    monkeypatch.setattr(window.toasts, "add_toast", toasts.append)
    press()
    iterate()
    return toasts[-1]


@needs_engine
@pytest.mark.parametrize("show", [open_shelf, open_place])
def test_an_ended_journey_is_removed_and_undo_brings_it_back(app, tmp_path, monkeypatch, show):
    ds = fresh()
    ended(ds, "r")
    window = window_with(app, tmp_path, ds)
    before = window.journeys.records()
    page = show(window)
    assert any("ended early" in s for s in labels(page))
    [button] = removers(page)
    toast = undo(window, monkeypatch, lambda: button.emit("clicked"))
    assert set(window.journeys.records()) == {"anchor:up"}  # the moment stays
    assert window.journeys.view["finished"] == []
    assert window.journeys.view["valley"][0]["things"] == []
    assert not removers(page) and not any("ended early" in s for s in labels(page))
    valid(window)
    toast.emit("button-clicked")
    iterate()
    assert window.journeys.records() == before
    assert len(removers(page)) == 1
    valid(window)
    window.close()


@needs_engine
def test_the_tasks_and_a_journey_walked_to_its_end_stay(app, tmp_path):
    ds = fresh()
    demo_journey.finished(ds, ds.today(), "done")
    demo_journey.come_back(ds, ds.today(), "stopped")
    records.write(ds, engine.action("endJourney", "stopped", ds.today()))
    window = window_with(app, tmp_path, ds)
    kept = {k: v for k, v in window.journeys.records().items() if k.split(":")[1] == "done"}
    data = {k: copy.deepcopy(window.ds.data[k])
            for k in ("task", "taskRepeatCfg", "archiveYoung", "archiveOld")}
    [button] = removers(open_shelf(window))  # not on the finished one
    button.emit("clicked")
    iterate()
    assert window.journeys.records() == kept
    assert {k: window.ds.data[k] for k in data} == data
    assert [r["runId"] for r in window.journeys.view["finished"]] == ["done"]
    valid(window)
    window.close()


@needs_engine
def test_the_other_things_at_the_moment_keep_their_kind(app, tmp_path, monkeypatch):
    """The first journey gave the moment its kind of thing; without it the
    next one's own would apply."""
    from pensum.store import dates
    ds = fresh()
    ended(ds, "first", "gentle-morning", dates.shift_day(ds.today(), -9))
    ended(ds, "second", "tidy-a-little", dates.shift_day(ds.today(), -5))
    window = window_with(app, tmp_path, ds)
    before = window.journeys.records()
    first, second = window.journeys.view["valley"][0]["things"]
    alone = copy.deepcopy(ds)
    changes = engine.action("removeRun", window.journeys.view, before, "first")
    assert changes.pop("place:up")
    records.write(alone, changes)
    # the test means something only while the two journeys differ
    assert engine.evaluate(alone)["valley"][0]["things"][0]["ladder"] != first["ladder"]
    page = open_place(window)
    title = content.t(content.journey("gentle-morning")["title"])
    button = next(b for b in removers(page) if b.get_ancestor(Adw.ActionRow).get_title() == title)
    toast = undo(window, monkeypatch, lambda: button.emit("clicked"))
    [left] = window.journeys.view["valley"][0]["things"]
    assert (left["runId"], left["ladder"]) == ("second", second["ladder"])
    toast.emit("button-clicked")
    iterate()
    assert window.journeys.records() == before
    valid(window)
    window.close()


@needs_engine
@pytest.mark.parametrize("show", [open_shelf, open_place])
def test_a_finished_journey_without_its_habit_stays(app, tmp_path, show):
    """A later version of its journey has one more station, so the last
    one is not done: the engine removes only what the user ended (#207)."""
    ds = fresh()
    stage_id = demo_journey.finished(ds, ds.today(), "r", "up")
    records.write(ds, {"anchor:up": {"kind": "routine", "words": "getting up"},
                       f"stage-done:r:{stage_id}": ""})
    window = window_with(app, tmp_path, ds)
    [run] = window.journeys.view["finished"]
    assert run["runId"] == "r" and not run.get("habit")
    page = show(window)
    assert not removers(page)
    assert not any("ended early" in s for s in labels(page))
    window.close()


@needs_engine
def test_a_journey_that_can_no_longer_be_removed_is_not_said_to_be(app, tmp_path, monkeypatch):
    """A sync resumed it on another device while its row was still shown."""
    ds = fresh()
    ended(ds, "r")
    window = window_with(app, tmp_path, ds)
    [button] = removers(open_shelf(window))
    records.write(window.ds, {"run-end:r": ""})
    before, toasts = window.journeys.records(), []
    monkeypatch.setattr(window.toasts, "add_toast", toasts.append)
    button.emit("clicked")
    iterate()
    assert window.journeys.records() == before and toasts == []
    window.close()


@needs_engine
@pytest.mark.parametrize("show", [open_shelf, open_place])
def test_drawing_the_button_starts_no_engine(app, tmp_path, monkeypatch, show):
    """The pages are drawn again after every change in the background: the
    answer comes with the view, not from a run that holds up the window."""
    ds = fresh()
    ended(ds, "r")
    window = window_with(app, tmp_path, ds)
    runs, run = [], engine.run
    monkeypatch.setattr(engine, "run", lambda request: runs.append(request) or run(request))
    assert len(removers(show(window))) == 1
    assert runs == []
    window.close()


@needs_engine
def test_a_running_journey_offers_no_removal(app, tmp_path):
    ds = fresh()
    started(ds)
    window = window_with(app, tmp_path, ds)
    assert not removers(open_shelf(window))
    window.close()

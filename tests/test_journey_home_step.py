"""Today's step on the Journeys home (#117): the growing stage's task as a
row to tick under the growing card, A New Moment out of the bottom bar
while a journey grows, and a scene whose height follows the number of
places. Needs a display and QuestArc's engine.

The demo's growing journey repeats Monday to Friday, so the tests run on
a fixed day, not on the day of the run (#201)."""
import copy
from datetime import datetime

from test_ui import _widgets, iterate, needs_engine, new_window, settle, visible  # noqa: F401

import pytest  # noqa: E402
from gi.repository import Gtk  # noqa: E402

from pensum import demo  # noqa: E402
from pensum.game import records  # noqa: E402
from pensum.store import backup, dates, validate  # noqa: E402
from pensum.ui.journey.today_step import todays_tasks  # noqa: E402


WEDNESDAY = datetime(2026, 12, 16, 10, 30)
SATURDAY = datetime(2026, 12, 19, 10, 30)
SUNDAY = datetime(2026, 12, 20, 10, 30)


def _start_clock(monkeypatch, moment):
    """Let the app's clock run on from this moment."""
    offset = int(moment.timestamp() * 1000) - dates.now_ms()
    real = dates.now_ms
    monkeypatch.setattr(dates, "now_ms", lambda: real() + offset)


@pytest.fixture(autouse=True)
def workday(monkeypatch):
    _start_clock(monkeypatch, WEDNESDAY)


def _open_home(app, tmp_path, monkeypatch, scenario="3"):
    monkeypatch.setenv("PENSUM_DEMO_VALLEY", scenario)
    window = new_window(app, tmp_path, demo.create(dates.now_ms()))
    window.journeys.refresh_now()
    window.show_journey()
    iterate()
    return window


def _texts(widget):
    found = []
    for w in _widgets(widget):
        for name in ("get_label", "get_title", "get_subtitle"):
            value = getattr(w, name, None)
            if callable(value):
                try:
                    text = value()
                except TypeError:
                    continue
                if isinstance(text, str) and text:
                    found.append(text)
    return found


@needs_engine
def test_todays_step_is_ticked_on_the_home(app, tmp_path, monkeypatch):
    window = _open_home(app, tmp_path, monkeypatch)
    page = window.journey_page
    ds = window.ds
    # The growing stage's task for today, open, as the same row as in the lists.
    assert page.step is not None and page.step.get_visible()
    [row] = page.step.rows
    task = ds.task(row.task_id)
    assert task["repeatCfgId"] and not task["isDone"] and task["dueDay"] == ds.today()
    assert not row.check.get_active()
    # The card says it is open, without sending the user to the task list.
    card = " ".join(_texts(page.card))
    assert "Today: still open." in card and "task list" not in card
    # A rebuild of the home keeps the keyboard focus where it was: on the
    # timer button (its press rebuilds the home) and on the check button.
    row.play.grab_focus()
    row.play.emit("clicked")
    settle(window)
    assert window.timer.task_id == task["id"]
    assert window.get_focus() is page.step.rows[0].play
    page.step.rows[0].play.emit("clicked")
    settle(window)
    page.step.rows[0].check.grab_focus()
    page.refresh()
    assert window.get_focus() is page.step.rows[0].check
    page.step.rows[0].check.set_active(True)
    settle(window)
    task = ds.task(task["id"])
    assert task["isDone"]
    window.flush()
    assert validate.problems(backup.read(window.files.path)) == []
    # This tick reaches the station: the journey comes forward (#57). Back
    # on the home the row stays, ticked, and says so; the card is no longer open.
    from pensum.ui.journey.run_page import RunPage
    assert isinstance(visible(window), RunPage)
    window.nav.pop()
    iterate()
    assert visible(window) is page
    [row] = page.step.rows
    assert row.check.get_active() and "Done today" in row.get_subtitle()
    assert "still open" not in " ".join(_texts(page.card))
    window.close()


@needs_engine
def test_a_new_moment_leaves_the_bottom_bar_while_a_journey_grows(app, tmp_path, monkeypatch):
    window = _open_home(app, tmp_path, monkeypatch)
    page = window.journey_page
    assert page.model.current() is not None
    assert not page.bottom.get_visible()
    assert page.new_button is not None and page.new_button.get_label() == "A New Moment"
    page.new_button.emit("clicked")
    iterate()
    from pensum.ui.journey.choose_page import ChoosePage
    assert isinstance(visible(window), ChoosePage)
    window.close()


@needs_engine
def test_the_scene_follows_the_number_of_places(app, tmp_path, monkeypatch):
    window = _open_home(app, tmp_path, monkeypatch, "1")
    page = window.journey_page
    assert page.scene.layout["height"] == page._scene_units(1) == 230
    assert page._scene_units(2) == 240 and page._scene_units(3) == 360
    tallest = max(480, round(window.get_height() * 2 / 3))
    assert page._scene_units(6) == min(720, tallest) >= 480
    assert page._scene_units(12) == tallest
    window.close()


@needs_engine
def test_only_todays_open_or_done_tasks_count(app, tmp_path, monkeypatch):
    window = _open_home(app, tmp_path, monkeypatch)
    ds, view = window.ds, window.journeys.view
    [task_id] = todays_tasks(ds, view)
    task = ds.task(task_id)
    # Ticked off yesterday: not today's step.
    task.update(isDone=True, doneOn=dates.now_ms() - 86_400_000)
    assert todays_tasks(ds, view) == []
    # Due tomorrow: not yet.
    task.update(isDone=False, dueDay=dates.shift_day(ds.today(), 1))
    task.pop("doneOn")
    assert todays_tasks(ds, view) == []
    # A paused journey shows no step.
    task["dueDay"] = ds.today()
    paused = copy.deepcopy(view)
    paused["active"]["paused"] = True
    assert todays_tasks(ds, view) == [task_id] and todays_tasks(ds, paused) == []
    # Yesterday's instance still open: a tick of it counts for yesterday
    # (QuestArc's backfill window), so only today's stands on the home.
    late = dict(copy.deepcopy(task), id="late", dueDay=dates.shift_day(ds.today(), -1),
                created=(task.get("created") or 0) - 86_400_000)
    ds.tasks["late"] = late
    assert todays_tasks(ds, view) == [task_id]
    # Without today's instance, the newest late one is the step.
    ds.tasks["older"] = dict(late, id="older", dueDay=dates.shift_day(ds.today(), -2))
    task["dueDay"] = dates.shift_day(ds.today(), 1)
    assert todays_tasks(ds, view) == ["late"]
    window.close()


@needs_engine
def test_the_card_keeps_the_task_list_hint_without_a_step(app, tmp_path, monkeypatch):
    window = _open_home(app, tmp_path, monkeypatch)
    page = window.journey_page
    [task_id] = todays_tasks(window.ds, window.journeys.view)
    # Today's instance moved to tomorrow: no row on the home, so the card
    # still says where to tick.
    window.ds.task(task_id)["dueDay"] = dates.shift_day(window.ds.today(), 1)
    page.refresh()
    assert not page.step.rows and not page.step.get_visible()
    assert "task list" in " ".join(_texts(page.card))
    window.close()


@needs_engine
@pytest.mark.parametrize("day", [SATURDAY, SUNDAY], ids=["saturday", "sunday"])
def test_a_day_off_shows_no_step(app, tmp_path, monkeypatch, day):
    """A Monday-to-Friday journey asks for nothing on a weekend: no row,
    and the card neither calls today open nor sends to the task list."""
    _start_clock(monkeypatch, day)
    window = _open_home(app, tmp_path, monkeypatch)
    page = window.journey_page
    assert window.ds.today() == f"{day:%Y-%m-%d}"
    assert page.model.current() is not None
    assert todays_tasks(window.ds, window.journeys.view) == []
    assert not page.step.rows and not page.step.get_visible()
    card = " ".join(_texts(page.card))
    assert "Growing here" in card
    assert "still open" not in card and "task list" not in card
    window.close()


@needs_engine
def test_a_new_moment_is_the_main_action_while_no_journey_grows(app, tmp_path):
    ds = demo.create(dates.now_ms())
    records.write(ds, {key: "" for key in records.load(ds) if key.startswith("run:")})
    window = new_window(app, tmp_path, ds)
    window.journeys.refresh_now()
    window.show_journey()
    iterate()
    page = window.journey_page
    assert page.model.current() is None and page.step is None and page.new_button is None
    assert page.bottom.get_visible() and page.main_button.get_label() == "A New Moment"
    assert "suggested-action" in page.main_button.get_css_classes()
    window.close()


def _resize(window, width, height):
    """Make the window at least this big and wait until the X server and
    the layout have caught up (a default size set after present is
    ignored). The window's own frame takes a few of the pixels."""
    import time
    window.set_size_request(width, height)
    end = time.monotonic() + 5
    while window.get_width() < width - 50 and time.monotonic() < end:
        iterate()
        time.sleep(0.01)
    iterate(30)


@needs_engine
def test_the_scene_keeps_its_width_beside_the_card(app, tmp_path, monkeypatch):
    """At 720 sp and wider the Valley stands left of the card in an equal
    column (#120): the drawing has no natural width and got 0 px before."""
    from pensum.ui.journey.valley import MAX_WIDTH
    window = _open_home(app, tmp_path, monkeypatch)
    _resize(window, 1280, 800)
    page = window.journey_page
    assert page.box.get_orientation() == Gtk.Orientation.HORIZONTAL
    left, right = page.box.get_first_child(), page.box.get_last_child()
    width = page.scene.picture.get_width()
    assert min(left.get_width(), MAX_WIDTH) == width >= 300
    assert abs(left.get_width() - right.get_width()) <= 1
    assert page.scene.picture.get_height() > 0
    # The places can be tapped: their buttons span the picture.
    assert page.scene.buttons and all(b.get_mapped() and b.get_width() > width / 2
                                      for b in page.scene.buttons)
    # In a very wide window the columns stay as wide as the scene, so the
    # scene and the card stand together.
    _resize(window, 2400, 900)
    assert page.scene.picture.get_width() == MAX_WIDTH
    assert left.get_width() <= MAX_WIDTH + 1 and right.get_width() <= MAX_WIDTH + 1
    window.close()

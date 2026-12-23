"""An evaluation still on its way when the journeys' records go
(pensum#181): its result must not bring the removed journey back. The
background evaluation is held back by the test, so the order is fixed;
how long a phone takes is not measured here. Needs a display and the
engine (PENSUM_QUESTARC_DIR, PENSUM_GJS)."""
import copy
import os
import threading
import time

import pytest

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    pytest.skip("needs a display", allow_module_level=True)

from gi.repository import GLib  # noqa: E402

from pensum.game import content, engine, records  # noqa: E402
from pensum.ui.journey import model as journey_model  # noqa: E402
from journey_support import (fresh, iterate, labels, needs_engine, started,  # noqa: E402
                             valid, window_with)

pytestmark = needs_engine
# On the home only while the started journey is shown.
MOMENT = "“getting up”"


class Held:
    """Background evaluations wait for `release()`; the ones in the
    foreground run as usual."""

    def __init__(self, monkeypatch):
        self.started = threading.Event()
        self._go = threading.Event()
        self.calls = 0
        evaluate = engine.evaluate_and_diff

        def held(ds, before, request=None):
            if request is not None:
                self.calls += 1
                self.started.set()
                assert self._go.wait(30)
            return evaluate(ds, before, request=request)

        monkeypatch.setattr(engine, "evaluate_and_diff", held)

    def release(self):
        self._go.set()


def wait_for(done):
    ctx, end = GLib.MainContext.default(), time.monotonic() + 30
    while not done():
        assert time.monotonic() < end, "timed out"
        ctx.iteration(False)
        time.sleep(0.002)


@pytest.fixture
def home(app, tmp_path, monkeypatch):
    """A window on the journey home with a started journey, its background
    evaluations held back."""
    ds = fresh()
    started(ds)
    window = window_with(app, tmp_path, ds)
    window.show_journey()
    iterate()
    # What the window itself scheduled while it opened is over.
    wait_for(lambda: not window.journeys._running and window.journeys._source is None)
    held = Held(monkeypatch)
    yield window, held
    held.release()
    wait_for(lambda: not window.journeys._running)
    window.close()


def running(window, held):
    """Change the dataset and wait until its evaluation is under way."""
    window.changed()
    wait_for(held.started.is_set)


def remove(window):
    """As Preferences > Remove QuestArc's Data does it."""
    model = window.journeys
    model.write({key: "" for key in model.records()}, guard=False)
    iterate()


def let_it_end(window, held):
    held.release()
    wait_for(lambda: not window.journeys._running)
    iterate()


def assert_gone(window):
    assert window.journeys.records() == {}
    assert window.journeys.view is None
    shown = labels(window.visible_page())
    assert MOMENT not in shown
    assert f"{content.t('ui.welcome.what')} {content.t('ui.welcome.how')}" in shown
    valid(window)


def test_a_late_result_does_not_bring_a_removed_journey_back(home):
    window, held = home
    assert MOMENT in labels(window.visible_page())
    running(window, held)
    remove(window)
    assert_gone(window)
    let_it_end(window, held)
    assert_gone(window)


def test_a_late_first_result_is_dropped_when_a_sync_removed_the_journey(home):
    """The records go with the dataset (a sync, an import), not through the
    model, and while there is no view yet."""
    window, held = home
    window.journeys.view = None
    running(window, held)
    records.write(window.ds, {key: "" for key in window.journeys.records()})
    window.changed()
    iterate()
    let_it_end(window, held)
    assert_gone(window)


def test_an_evaluation_still_waiting_does_not_run_after_the_removal(home):
    """Removed within the delay after a change: without records the engine
    does not run."""
    window, held = home
    window.changed()
    assert window.journeys._source is not None
    remove(window)
    over = []
    GLib.timeout_add(journey_model.DELAY_MS * 2, lambda: over.append(1))
    held.release()
    wait_for(lambda: over)
    wait_for(lambda: not window.journeys._running)
    assert held.calls == 0
    assert_gone(window)


def test_a_journey_that_comes_back_is_shown_although_a_late_result_is_dropped(home):
    window, held = home
    kept = copy.deepcopy(window.journeys.records())
    running(window, held)
    remove(window)
    records.write(window.ds, kept)
    window.changed()
    let_it_end(window, held)
    wait_for(lambda: window.journeys.view is not None)
    wait_for(lambda: window.journeys._source is None and not window.journeys._running)
    iterate()
    assert window.journeys.active()["runId"] == "r"
    assert MOMENT in labels(window.visible_page())
    valid(window)

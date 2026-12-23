"""The milestone sentence of the weekly look back (#165, QuestArc game
rules §10): said for the running journey's station and for the habit a
finished journey left, only in the seven days it was reached in. The
completions are counted back from today; the engine does the counting.
Needs a display and the engine (PENSUM_QUESTARC_DIR, PENSUM_GJS)."""
import os

import pytest

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    pytest.skip("needs a display", allow_module_level=True)

from gi.repository import Gtk  # noqa: E402

from pensum import demo_journey  # noqa: E402
from pensum.game.content import t  # noqa: E402
from journey_support import (buttons, fresh, iterate, labels, needs_engine,  # noqa: E402
                             valid, window_with)

pytestmark = needs_engine


def look_back(app, tmp_path, ds, run_id=None):
    """The texts of the look back page and of the journey page below it."""
    window = window_with(app, tmp_path, ds)
    window.show_run()
    iterate()
    below = labels(window.visible_page())
    window.visible_page().show_checkin(run_id)
    iterate()
    page = window.visible_page()
    assert page.get_tag() == "journey-checkin"
    shown = labels(page)
    valid(window)
    window.close()
    return shown, below


def said(texts):
    start = t("ui.checkin.milestone", n="|", habit="").split("|")[0]
    return [text for text in texts if text.startswith(start)]


def walked(done_days, accepted):
    ds = fresh()
    demo_journey.walk(ds, ds.today(), "walk", [(accepted, done_days, None)])
    return ds


def left_habit(ended):
    """A finished journey; its habit was done daily `ended` + 11 times up
    to yesterday."""
    ds = fresh()
    demo_journey.finished(ds, ds.today(), ended=ended)
    return ds


def test_the_tenth_time_this_week_is_said_once_and_only_there(app, tmp_path):
    # Done 12 to 3 days ago: the 10th time was 3 days ago.
    shown, below = look_back(app, tmp_path, walked(range(3, 13), 12))
    assert said(shown) == ['This week was your 10th time: '
                           '"Drink a glass of water after getting up".']
    assert said(below) == []


def test_a_tenth_time_before_the_last_seven_days_is_not_said(app, tmp_path):
    # Done 17 to 8 days ago: the 10th time was 8 days ago.
    shown, _below = look_back(app, tmp_path, walked(range(8, 18), 17))
    assert t("ui.checkin.low") in shown
    assert said(shown) == []


def test_a_habits_milestone_is_said_on_its_own_look_back(app, tmp_path):
    # 27 times up to yesterday: the 25th was 3 days ago.
    shown, below = look_back(app, tmp_path, left_habit(16), "walk")
    assert len(said(shown)) == 1
    assert "25th" in said(shown)[0]
    assert said(below) == []


def test_a_habits_earlier_milestone_is_not_said(app, tmp_path):
    # 41 times up to yesterday: the 25th was 17 days ago, the 50th is to come.
    shown, _below = look_back(app, tmp_path, left_habit(30), "walk")
    assert t("ui.checkin.low") in shown
    assert said(shown) == []


def test_the_sentence_is_german_in_a_german_locale(app, tmp_path, monkeypatch):
    monkeypatch.setenv("LANG", "de_DE.UTF-8")
    shown, _below = look_back(app, tmp_path, walked(range(3, 13), 12))
    assert len(said(shown)) == 1
    assert said(shown)[0].startswith("Diese Woche war dein 10. Mal: „")


@pytest.mark.parametrize("lang", ["C.UTF-8", "de_DE.UTF-8"])
def test_the_page_fits_the_phones_width(app, tmp_path, monkeypatch, lang):
    """The seven scores needed 398 px, so "7" and the texts were cut off."""
    monkeypatch.setenv("LANG", lang)
    window = window_with(app, tmp_path, walked(range(3, 13), 12))
    window.show_run()
    iterate()
    window.visible_page().show_checkin()
    iterate()
    page = window.visible_page()
    assert page.measure(Gtk.Orientation.HORIZONTAL, -1)[0] <= 360
    scores = [b for b in buttons(page) if (b.get_label() or "").isdigit()]
    assert len(scores) == 7
    assert all(b.measure(Gtk.Orientation.HORIZONTAL, -1)[0] >= 44 for b in scores)
    window.close()

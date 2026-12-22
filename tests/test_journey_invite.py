"""The way into the journeys on Today while there are none (#119): shown on
a fresh start, opens Choose a Journey, closed for good with its ✕ (with
Undo), gone once a journey is started. Needs a display and QuestArc's
engine."""
from test_ui import iterate, needs_engine, new_window

from pensum import settings
from pensum.game import content
from pensum.store import backup, validate
from pensum.store.dataset import Context


def _visible(window):
    return window.nav.get_visible_page()


@needs_engine
def test_fresh_today_offers_the_journeys(app, tmp_path):
    window = new_window(app, tmp_path)
    invite = window.list_page.invite
    assert window.list_page.context.kind == "today"
    assert not window.journeys.in_use()
    assert invite.get_visible() and not window.list_page.strip.get_visible()
    assert invite.choose.get_label() == content.t("ui.home.choose")
    # Choose a Journey opens the same page as on the Journeys home, and
    # back leads to Today.
    invite.choose.emit("clicked")
    iterate()
    assert type(_visible(window)).__name__ == "ChoosePage"
    window.nav.pop()
    iterate()
    assert _visible(window) is window.main_page
    # Only on Today.
    window.show_list(Context("project", window.ds.default_project_id()))
    iterate()
    assert not invite.get_visible()
    window.show_list(Context.today())
    iterate()
    assert invite.get_visible()
    window.close()


@needs_engine
def test_closed_for_good_with_undo(app, tmp_path):
    window = new_window(app, tmp_path)
    invite = window.list_page.invite
    toasts = []
    add_toast = window.toasts.add_toast
    window.toasts.add_toast = lambda toast: (toasts.append(toast), add_toast(toast))
    invite.close.emit("clicked")
    iterate()
    assert not invite.get_visible()
    assert settings.Store(tmp_path / "settings.json").load().journey_invite is False
    # The toast's Undo brings it back.
    assert toasts[-1].get_button_label() == "Undo"
    toasts[-1].emit("button-clicked")
    iterate()
    assert invite.get_visible()
    assert settings.Store(tmp_path / "settings.json").load().journey_invite is True
    invite.close.emit("clicked")
    window.close()
    # Kept over a restart; the dataset is not touched.
    window = new_window(app, tmp_path)
    assert not window.list_page.invite.get_visible()
    window.flush()
    assert validate.problems(backup.read(window.files.path)) == []
    window.close()


@needs_engine
def test_gone_once_a_journey_is_started(app, tmp_path):
    from journey_support import started
    window = new_window(app, tmp_path)
    invite = window.list_page.invite
    assert invite.get_visible()
    started(window.ds)
    window.changed()
    window.journeys.refresh_now()
    iterate()
    assert window.journeys.in_use()
    assert not invite.get_visible()
    window.flush()
    assert validate.problems(backup.read(window.files.path)) == []
    window.close()

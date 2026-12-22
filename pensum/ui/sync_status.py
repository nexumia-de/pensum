"""The sync page's status line (#130), like the Domus apps' sync status:
one row whose title is the state (not imported yet, all changes sent,
how many changes are not sent, pensum.sync.pending, or that Git Sync's
desktop did not get the last send) and whose subtitle
says when the folder was last read and last written to."""
import time

from gi.repository import Adw, GLib

from pensum.i18n import _
from pensum.sync import base, pending


def build(page):
    group = Adw.PreferencesGroup()
    page.status_row = Adw.ActionRow(title=_("Not imported yet"))
    group.add(page.status_row)
    return group


def ago(ms, now_ms=None):
    """"just now", "5 min ago", "3 h ago", then the date; "never" for 0."""
    if not ms:
        return _("never")
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    minutes = (now_ms - ms) // 60_000
    if minutes < 1:
        return _("just now")
    if minutes < 60:
        return _("{minutes} min ago").format(minutes=minutes)
    if minutes < 24 * 60:
        return _("{hours} h ago").format(hours=minutes // 60)
    return GLib.DateTime.new_from_unix_local(ms // 1000).format("%x")


def unsent(window, key):
    """Changes Day Planner holds that the folder named `key` has not, or
    None before the first import from it."""
    found = base.load(window.files, key) if key else None
    if found is None or not isinstance(found[1], dict):
        return None
    return pending.count(found[1], window.ds.data)


def state_text(count):
    if count is None:
        return _("Not imported yet")
    if count == 0:
        return _("All changes sent")
    if count == 1:
        return _("1 change not sent")
    return _("{count} changes not sent").format(count=count)


def update(page):
    s = page.settings
    page.status_row.set_title(_("Last sent changes did not arrive") if page.stale else
                              state_text(unsent(page.window, s.sync_seen_source)))
    page.status_row.set_subtitle(_("Read {read}, sent {sent}").format(
        read=ago(s.sync_read_at), sent=ago(s.sync_sent_at)))

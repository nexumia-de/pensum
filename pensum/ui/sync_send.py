"""Sending Day Planner's task edits to the sync folder from the sync page
(#30, pensum.sync.writer): **Send Changes** works in a thread and then
takes the folder's data as Day Planner's, so both show the same; the
base for the next send is kept (pensum.sync.base). An edit of a task
Super Productivity changed too is not sent; a toast says so and its
Undo puts the edit back (#153). Changes that can't be sent one by one
lead to Replace Sync Folder (pensum.ui.sync_replace, #130). With Git
Sync a send that did not reach the desktop is sent again
(pensum.sync.github). Logs counts only."""
import copy
import logging
import threading

from gi.repository import GLib

from pensum.i18n import _
from pensum.store.dataset import Dataset
from pensum.sync import SyncError, base, reader, writer

log = logging.getLogger("pensum.sync")


def keep_base(window, key, sync_version):
    """After an import or a send: what Day Planner holds now is the base."""
    try:
        base.save(window.files, key, sync_version, window.ds.data)
    except OSError as error:
        log.warning("sync base not saved: %s", error)


def sent_now(page, key, sync_version, wrote=True):
    """Day Planner took the folder's data after writing to it: the
    version seen and, when it wrote, the time for the status line
    (pensum.ui.sync_status)."""
    s = page.settings
    s.sync_seen_source, s.sync_seen_version = key, sync_version
    if wrote:
        s.sync_sent_at = GLib.get_real_time() // 1000
    page.window.save_settings()


def send(page, wait=False):
    window, s = page.window, page.settings
    try:
        source, key = page._source()
        password = page._encryption_password(key)
    except SyncError as error:
        page._show_error(str(error))
        return
    found = base.load(window.files, key)
    if found is None:
        page._show_error(_("Read the folder and import it once before sending changes."))
        return
    if not s.sync_client_id:
        s.sync_client_id = writer.new_client_id()
        window.save_settings()
    window.flush()
    version, base_data = found
    local = copy.deepcopy(window.ds.data)
    page.send_button.set_sensitive(False)
    page.spinner.set_visible(True)

    def work():
        try:
            base_version, base_dataset = _stale_base(source, password) or (version, base_data)
            result = writer.send(source, password, local, base_dataset, base_version,
                                 s.sync_client_id)
        except SyncError as error:
            result = error
        if wait:
            _done(page, key, result)
        else:
            GLib.idle_add(_done, page, key, result)

    if wait:
        work()
    else:
        threading.Thread(target=work, daemon=True).start()


def _stale_base(source, password):
    """Git Sync (pensum.sync.github): when Day Planner's last send did not
    reach the desktop, the data it was built on is the base again, so the
    edits of that send go out once more with the new ones."""
    stale = getattr(source, "stale_base", None)
    at = stale() if stale else None
    if at is None:
        return None
    snapshot = reader.read(at, password)
    log.info("last send not delivered; sending again from syncVersion %d",
             snapshot.sync_version)
    return snapshot.sync_version, snapshot.data


def _done(page, key, result):
    window = page.window
    page.send_button.set_sensitive(True)
    page.spinner.set_visible(False)
    if isinstance(result, writer.Blocked) and result.reasons:
        from pensum.ui import sync_replace
        sync_replace.offer(page, result.reasons)
        return GLib.SOURCE_REMOVE
    if isinstance(result, SyncError):
        page._show_error(str(result))
        return GLib.SOURCE_REMOVE
    if result.count or result.dropped:
        window.ds.data.clear()
        window.ds.data.update(Dataset(result.data).data)
        window.changed()
        window.flush()
        sent_now(page, key, result.sync_version, bool(result.count))
        keep_base(window, key, result.sync_version)
    page.update_status()
    if result.dropped:
        _toast_dropped(window, result)
    else:
        window.toast(_("No changes to send") if not result.count else
                     _("1 change sent") if result.count == 1 else
                     _("{count} changes sent").format(count=result.count))
    log.info("sent %d changes, dropped %d, syncVersion %d", result.count,
             len(result.dropped), result.sync_version)
    return GLib.SOURCE_REMOVE


def _conflict_text(dropped):
    """Short enough for a toast with Undo at 360 px (HIG: short toasts);
    the other edits were sent as usual."""
    return _("1 conflict not sent") if dropped == 1 else \
        _("{dropped} conflicts not sent").format(dropped=dropped)


def _toast_dropped(window, result):
    """#153: edits of tasks Super Productivity changed too were not sent;
    Undo puts them back as new edits (writer.restore) for the next send."""
    message = _conflict_text(len(result.dropped))
    if not any(task_id in window.ds.tasks for task_id, _c in result.dropped):
        window.toast(message)
        return

    def undo():
        restored = writer.restore(window.ds.data, result.dropped)
        window.ds.data.clear()
        window.ds.data.update(restored)
        window.changed()
        window.flush()

    window.toast(message, (_("Undo"), undo))

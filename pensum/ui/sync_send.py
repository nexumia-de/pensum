"""Sending Day Planner's task edits to the sync folder from the sync page
(#30, pensum.sync.writer): **Send Changes** works in a thread and then
takes the folder's data as Day Planner's, so both show the same; edits
made meanwhile and the running timer stay (#160, pensum.sync.merge). The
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

from pensum import after_close
from pensum.i18n import _
from pensum.sync import SyncError, base, merge, reader, replace, writer

log = logging.getLogger("pensum.sync")


def keep_base(window, key, sync_version, clock, data=None):
    """After an import or a send: what Day Planner holds now is the base."""
    try:
        base.save(window.files, key, sync_version, data or window.ds.data, clock)
    except OSError as error:
        log.warning("sync base not saved: %s", error)


def sent_now(page, window, key, sync_version, wrote=True):
    """Day Planner took the folder's data after writing to it (`window`
    has it now, Window.holder): the version seen and, when it wrote, the
    time for the status line (pensum.ui.sync_status). What the page read
    before is outdated."""
    s = window.settings
    s.sync_seen_source, s.sync_seen_version = key, sync_version
    if wrote:
        s.sync_sent_at = GLib.get_real_time() // 1000
    window.save_settings()
    page.forget_read()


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
    local = copy.deepcopy(window.ds.data)
    page.set_busy(True)

    def work():
        try:
            start = _stale_base(source, password, found) or found
            result = writer.send(source, password, local, start.data, start.sync_version,
                                 s.sync_client_id, base_clock=start.clock)
        except writer.Blocked as error:
            result = _replaceable(error, source, password, found)
        except SyncError as error:
            result = error
        if wait:
            _done(page, key, result, local)
        else:
            GLib.idle_add(_done, page, key, result, local)

    if wait:
        work()
    else:
        threading.Thread(target=work, daemon=True).start()


def _replaceable(blocked, source, password, found):
    """`blocked`, saying whether the folder could be replaced instead
    (pensum.ui.sync_replace), or why the folder can't be read."""
    if blocked.reasons:
        try:
            replace.check(source, password, found)
        except writer.Blocked:
            blocked.import_first = True
        except SyncError as error:
            return error
    return blocked


def _stale_base(source, password, found=None):
    """Git Sync (pensum.sync.github): when Day Planner's last send did not
    reach the desktop, the data it was built on is the base again, so the
    edits of that send go out once more with the new ones. Not when Day
    Planner took the desktop's data since (`found`, its base): that send
    is superseded, though the branches stay apart until the next (#158)."""
    stale = getattr(source, "stale_base", None)
    at = stale() if stale else None
    if at is None or (found and found.is_at(reader.read(source, password).clock)):
        return None
    snapshot = reader.read(at, password)
    log.info("last send not delivered; sending again from syncVersion %d",
             snapshot.sync_version)
    return base.of(snapshot)


def _done(page, key, result, local):
    """Back in the main loop; `local` is Day Planner's data as sent. The
    page's window may be closed by now."""
    window = page.window.holder()
    page.set_busy(False)
    if isinstance(result, writer.Blocked) and result.reasons:
        if page.window.closed:
            return GLib.SOURCE_REMOVE  # nothing was sent; nobody to ask
        from pensum.ui import sync_replace
        if result.import_first:
            sync_replace.import_first(page, result.reasons)
        else:
            sync_replace.offer(page, result.reasons)
        return GLib.SOURCE_REMOVE
    if isinstance(result, SyncError):
        page._show_error(str(result))
        return GLib.SOURCE_REMOVE
    if result.count or result.dropped:
        live = dict(window.ds.data)
        merged, gone = merge.onto_folder(local, result.data, live)
        result.dropped = _still_dropped(result.dropped, gone, local, live)
        window.ds.data.clear()
        window.ds.data.update(merged)
        window.folder_taken(local, result.data)
        window.changed()
        window.flush()
        sent_now(page, window, key, result.sync_version, bool(result.count))
        # The folder's data, not Day Planner's: edits made meanwhile are unsent.
        keep_base(window, key, result.sync_version, result.clock, result.data)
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


def _still_dropped(dropped, gone, local, live):
    """The edits not sent, with those made meanwhile to tasks the folder no
    longer has (`gone`). A field edited again meanwhile already has its
    newer value: Undo must not put the older one back."""
    before, now = local["task"]["entities"], live["task"]["entities"]
    found = []
    for task_id, change in dropped:
        old, new = before.get(task_id) or {}, now.get(task_id) or {}
        found.append((task_id, {k: v for k, v in change.items() if old.get(k) == new.get(k)}))
    known = {task_id for task_id, _change in dropped}
    return found + [(task_id, {}) for task_id in gone if task_id not in known]


def _conflict_text(dropped):
    """Short enough for a toast with Undo at 360 px (HIG: short toasts);
    the other edits were sent as usual."""
    return _("1 conflict not sent") if dropped == 1 else \
        _("{dropped} conflicts not sent").format(dropped=dropped)


def _toast_dropped(window, result):
    """#153: edits of tasks Super Productivity changed too were not sent;
    Undo puts them back as new edits (writer.restore) for the next send.
    Without a window the next one says so."""
    if isinstance(window, after_close.Stored):
        window.tell_later(lambda opened: _toast_dropped(opened, result))
        return
    message = _conflict_text(len(result.dropped))
    dropped = [(task_id, change) for task_id, change in result.dropped if change]
    if not any(task_id in window.ds.tasks for task_id, _c in dropped):
        window.toast(message)
        return

    def undo():
        restored = writer.restore(window.ds.data, dropped)
        window.ds.data.clear()
        window.ds.data.update(restored)
        window.changed()
        window.flush()

    window.toast(message, (_("Undo"), undo))

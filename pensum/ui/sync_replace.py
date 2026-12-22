"""Replace Sync Folder from the sync page (#130, pensum.sync.replace):
offered when Send Changes can't send some changes one by one. A dialog
names them and says what the replacement costs; confirmed, it writes
Day Planner's whole data to the folder in a thread, keeps the folder's
previous data in the backups folder, and makes what Day Planner holds
the base for the next send. Logs counts only."""
import copy
import logging
import threading
from datetime import datetime, timedelta

from gi.repository import Adw, GLib

from pensum.i18n import _
from pensum.store import autobackup
from pensum.store.dataset import Dataset
from pensum.sync import SyncError, base, replace

log = logging.getLogger("pensum.sync")


def offer(page, reasons):
    """The dialog after a blocked send; `reasons` in the user's words."""
    dialog = Adw.AlertDialog(
        heading=_("Replace Sync Folder?"),
        body=_("Day Planner can't send these changes one by one yet: {reasons}.\n\n"
               "Replace Sync Folder writes all of Day Planner's data to the folder; "
               "Super Productivity takes it on its next sync. Changes on the desktop "
               "that Super Productivity has not synced yet are lost. A copy of the "
               "folder's data is kept in the backups folder.").format(
                   reasons=", ".join(reasons)))
    dialog.add_response("cancel", _("Cancel"))
    dialog.add_response("replace", _("Replace Sync Folder"))
    dialog.set_response_appearance("replace", Adw.ResponseAppearance.DESTRUCTIVE)
    dialog.set_default_response("cancel")
    dialog.set_close_response("cancel")
    dialog.connect("response", lambda d, r: run(page) if r == "replace" else None)
    dialog.present(page.window)
    page.replace_dialog = dialog
    return dialog


def run(page, wait=False):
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
        from pensum.sync import writer
        s.sync_client_id = writer.new_client_id()
        window.save_settings()
    window.flush()
    local = copy.deepcopy(window.ds.data)
    page.send_button.set_sensitive(False)
    page.spinner.set_visible(True)

    def work():
        try:
            result = replace.replace(source, password, local, found[0], s.sync_client_id)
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


def _back_up(directory, data):
    """A backup that does not overwrite one of the same second (the
    import's copy of Day Planner's data may be that young)."""
    moment = datetime.now()
    while (directory / autobackup.backup_name(moment)).exists():
        moment += timedelta(seconds=1)
    return autobackup.write(directory, data, moment)


def _done(page, key, result):
    from pensum.ui.sync_send import keep_base, sent_now
    window = page.window
    page.send_button.set_sensitive(True)
    page.spinner.set_visible(False)
    if isinstance(result, SyncError):
        page._show_error(str(result))
        return GLib.SOURCE_REMOVE
    try:
        _back_up(window.files.backups, result.previous)
    except OSError as error:
        log.warning("folder's previous data not backed up: %s", error)
    window.ds.data.clear()
    window.ds.data.update(Dataset(result.data).data)
    window.changed()
    window.flush()
    sent_now(page, key, result.sync_version)
    keep_base(window, key, result.sync_version)
    page.update_status()
    window.toast(_("Sync folder replaced"))
    log.info("replaced sync folder: %d tasks", len(window.ds.data["task"]["ids"]))
    return GLib.SOURCE_REMOVE

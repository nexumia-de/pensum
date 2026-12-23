"""Replace Sync Folder from the sync page (#130, pensum.sync.replace):
offered when Send Changes can't send some changes one by one. A dialog
names them and says what the replacement costs, or, when the folder has
changes not imported, that they come first; confirmed, it keeps the
folder's data in the backups folder and writes Day Planner's whole data
to it in a thread. What was written is the base for the next send; edits
made meanwhile stay as unsent changes. Logs counts only."""
import copy
import logging
import threading
from datetime import datetime, timedelta

from gi.repository import Adw, GLib

from pensum.i18n import _
from pensum.store import autobackup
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


def import_first(page, reasons):
    """The dialog after a blocked send when a replacement would lose the
    folder's changes too; the sync page's banner would cut this off."""
    dialog = Adw.AlertDialog(
        heading=_("Import the Sync Folder First"),
        body=_("Day Planner can't send these changes one by one yet: {reasons}.\n\n"
               "The sync folder has changes Day Planner has not imported, so it can't "
               "be replaced either. Read and import the folder, then make your changes "
               "again. The import keeps a copy of Day Planner's data in the backups "
               "folder.").format(reasons=", ".join(reasons)))
    dialog.add_response("close", _("Close"))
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
    page.set_busy(True)

    def work():
        try:
            result = replace.replace(source, password, local, found, s.sync_client_id,
                                     keep=lambda data: _back_up(window.files.backups, data))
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
    window = page.window.holder()  # it may be closed by now
    page.set_busy(False)
    if isinstance(result, SyncError):
        page._show_error(str(result))
        return GLib.SOURCE_REMOVE
    # The folder has Day Planner's data; only its sync settings stayed.
    config = window.ds.data["globalConfig"]
    config.pop("sync", None)
    if "sync" in result.data["globalConfig"]:
        config["sync"] = copy.deepcopy(result.data["globalConfig"]["sync"])
    window.changed()
    window.flush()
    sent_now(page, window, key, result.sync_version)
    keep_base(window, key, result.sync_version, result.clock, result.data)
    page.update_status()
    window.toast(_("Sync folder replaced"))
    log.info("replaced sync folder: %d tasks", len(result.data["task"]["ids"]))
    return GLib.SOURCE_REMOVE

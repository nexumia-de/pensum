"""Replace the data in a Super Productivity sync folder with Day Planner's
(#130, docs/decisions/sync-writing.md): for changes Send Changes can't
send one by one yet (finished days, planned days, new tasks, tracked
time, …). Written as Super Productivity writes a full-state replacement
itself (`_uploadSnapshot` / `_uploadSnapshotSplit` in
file-based-sync-adapter.service.ts, read at 20.3.2), e.g. when the user
picks "use local" in its conflict dialog:

- v2 (`sync-data.json`): `syncVersion` 1, no `recentOps`, `state` the
  whole dataset with the archives (also next to it), `vectorClock` and
  `snapshotBaseClock` the folder's clock with Day Planner's counter
  raised, so every client sees a base it has not loaded and takes the
  snapshot.
- v3 split files: a new snapshot `sync-state__1__<random>.json`, then
  `sync-ops.json` naming it (the commit point); the old snapshot stays
  until Super Productivity prunes it.
- Refused while the folder holds data Day Planner has not imported (its
  `syncVersion` or vector clock is not the base's; every replacement
  starts again at 1, so the number alone does not tell), or when Day
  Planner's data has a problem the folder's has not
  (pensum.store.validate). The file is replaced only if it is still the
  version read, as for Send Changes.
- The folder's previous data is handed to `keep` before anything is
  written; when it can't be kept, nothing is.
- The folder's sync settings stay as they are; Day Planner's device-only
  ones are never written (`stripLocalOnlySyncSettingsFromAppData`), nor
  is its running timer.
Compression and encryption stay as found. No GTK."""
import copy
import secrets
import time
from dataclasses import dataclass

from pensum.i18n import _
from pensum.store import validate
from pensum.sync import SyncError, envelope, pending, reader, writer
from pensum.sync.webdav import Changed

# Kept on each device, never uploaded (local-only-sync-settings.util.ts).
SYNC_DEVICE_ONLY = ("syncInterval", "isManualSyncOnly")
SPLIT_STATE_PREFIX = "sync-state__"


@dataclass
class Replaced:
    sync_version: int
    clock: dict  # the folder's vector clock after the replacement
    data: dict  # the folder's dataset after it, as Day Planner reads it


@dataclass
class _Folder:
    name: str  # the file replaced last, and its text, version and content
    text: str
    version: tuple
    head: dict
    data: dict  # the folder's dataset


def _sync_config(local, folder):
    """The folder's sync settings, or Day Planner's without device-only
    keys, login forms and the encryption key."""
    found = (folder.get("globalConfig") or {}).get("sync")
    if isinstance(found, dict):
        return copy.deepcopy(found)
    own = (local.get("globalConfig") or {}).get("sync")
    if not isinstance(own, dict):
        return None
    return {k: v for k, v in own.items() if k not in SYNC_DEVICE_ONLY
            and k != "encryptKey" and not isinstance(v, dict)} | {"syncProvider": None}


def snapshot_state(local, folder):
    """Day Planner's dataset as the `state` of a full-state replacement."""
    state = copy.deepcopy(local)
    sync = _sync_config(local, folder)
    if sync is not None:
        state.setdefault("globalConfig", {})["sync"] = sync
    for name, fields in pending.LOCAL_ONLY.items():
        state[name].update(dict.fromkeys(fields))
    return state


def _archived(data):
    return {i for name in ("archiveYoung", "archiveOld")
            for i in ((data.get(name) or {}).get("task") or {}).get("ids") or []}


def _is_imported(source, folder, base):
    """Whether Day Planner's base (pensum.sync.base.Base) is what the
    folder holds now."""
    if int(folder.head.get("syncVersion") or 0) != base.sync_version:
        return False
    if base.clock is not None:
        return base.is_at(folder.head.get("vectorClock"))
    # Saved before #130: with Git Sync the number may be an undelivered
    # send's, and the reader of then could miss the folder's archive.
    stale = getattr(source, "is_stale", None)
    if stale and stale():
        return False
    return _archived(folder.data) <= _archived(base.data)


def check(source, password, base):
    """Read the folder and raise writer.Blocked when a replacement would
    lose data Day Planner has not imported."""
    name = reader.OPS_FILE
    text, version = source.read_versioned(name)
    if text is None:
        name = reader.SYNC_FILE
        text, version = source.read_versioned(name)
    if text is None:
        raise SyncError(_("No Super Productivity sync files in this folder."))
    head, _version = envelope.decode(text, password)
    if name == reader.SYNC_FILE and head.get("version") == 3 and head.get("format") == "split":
        raise SyncError(_("The folder was moved to split sync files; read it again."))
    folder = _Folder(name, text, version, head, reader.read(source, password).data)
    if not _is_imported(source, folder, base):
        raise writer.Blocked(_("The sync folder has changes Day Planner has not "
                               "imported. Replacing it would lose them."))
    return folder


def replace(source, password, local, base, client_id, now_ms=None, keep=None):
    """Write `local` as the folder's whole data, after `keep(data)` saved
    the folder's present one. Returns Replaced; raises writer.Blocked when
    the folder is not at `base`, or SyncError when it can't be read, kept
    or written."""
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    folder = check(source, password, base)
    name = folder.name
    compressed, encrypted, model = envelope.flags(folder.text)
    clock = writer.next_clock(folder.head.get("vectorClock"), client_id)
    state = snapshot_state(local, folder.data)
    if set(validate.problems(state)) - set(validate.problems(folder.data)):
        raise SyncError(_("Day Planner's data has a problem Super Productivity would "
                          "not accept. The sync folder was not replaced."))
    if keep:
        try:
            keep(folder.data)
        except OSError as error:
            raise SyncError(_("The folder's data can't be copied to the backups folder, "
                              "so it was not replaced: {reason}").format(
                                  reason=error)) from error
    common = {"syncVersion": 1, "schemaVersion": folder.head.get("schemaVersion") or 1,
              "vectorClock": clock, "snapshotBaseClock": clock, "lastModified": now_ms,
              "clientId": client_id}
    archives = {k: state[k] for k in ("archiveYoung", "archiveOld") if k in state}

    def encode(payload):
        return envelope.encode(payload, model, compressed, encrypted, password)

    if name == reader.SYNC_FILE:
        source.write(name, encode({"version": 2, **common, "state": state, **archives,
                                   "recentOps": []}), folder.version)
    else:
        state_name = f"{SPLIT_STATE_PREFIX}1__{secrets.token_hex(8)}.json"
        _missing, state_version = source.read_versioned(state_name)
        snapshot = {k: v for k, v in common.items() if k != "snapshotBaseClock"}
        source.write(state_name, encode({"version": 3, **snapshot, "state": state,
                                         **archives}), state_version)
        # The ops file is the commit point: written only if it is still the
        # one read (a source that versions the whole folder, like Git Sync,
        # moved on with the snapshot, so its version is taken again).
        again, version = source.read_versioned(name)
        if again != folder.text:
            raise Changed(_("The sync folder changed while sending. Try again."))
        ref = {"syncVersion": 1, "vectorClock": clock, "file": state_name}
        source.write(name, encode({"version": 3, **common, "recentOps": [],
                                   "snapshotRef": ref}), version)
    # `state` is what a read gives now; reading it again could fail after
    # the folder was written.
    return Replaced(1, clock, state)

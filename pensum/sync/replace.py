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
- Refused while the folder holds changes Day Planner has not imported
  (its `syncVersion` is not the base's): they would be lost. The file is
  replaced only if it is still the version read, as for Send Changes.
- The folder's sync settings stay as they are; Day Planner's device-only
  ones are never written (`stripLocalOnlySyncSettingsFromAppData`).
Compression and encryption stay as found. No GTK."""
import copy
import secrets
import time
from dataclasses import dataclass

from pensum.i18n import _
from pensum.sync import SyncError, envelope, reader, writer
from pensum.sync.webdav import Changed

# Kept on each device, never uploaded (local-only-sync-settings.util.ts).
SYNC_DEVICE_ONLY = ("syncInterval", "isManualSyncOnly")
SPLIT_STATE_PREFIX = "sync-state__"


@dataclass
class Replaced:
    sync_version: int
    data: dict  # the folder's dataset after the replacement, as Day Planner reads it
    previous: dict  # the folder's dataset before it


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
    return state


def replace(source, password, local, base_version, client_id, now_ms=None):
    """Write `local` as the folder's whole data. Returns Replaced; raises
    writer.Blocked when the folder changed since `base_version`, or
    SyncError when it can't be read or written."""
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    name = reader.OPS_FILE
    text, version = source.read_versioned(name)
    if text is None:
        name = reader.SYNC_FILE
        text, version = source.read_versioned(name)
    if text is None:
        raise SyncError(_("No Super Productivity sync files in this folder."))
    compressed, encrypted, model = envelope.flags(text)
    head, _version = envelope.decode(text, password)
    if head.get("version") == 3 and head.get("format") == "split":
        raise SyncError(_("The folder was moved to split sync files; read it again."))
    if int(head.get("syncVersion") or 0) != base_version:
        raise writer.Blocked(_("The sync folder has changes Day Planner has not "
                               "imported. Replacing it would lose them."))
    previous = reader.read(source, password).data
    clock = writer.next_clock(head.get("vectorClock"), client_id)
    state = snapshot_state(local, previous)
    common = {"syncVersion": 1, "schemaVersion": head.get("schemaVersion") or 1,
              "vectorClock": clock, "snapshotBaseClock": clock, "lastModified": now_ms,
              "clientId": client_id}
    archives = {k: state[k] for k in ("archiveYoung", "archiveOld") if k in state}

    def encode(payload):
        return envelope.encode(payload, model, compressed, encrypted, password)

    if name == reader.SYNC_FILE:
        source.write(name, encode({"version": 2, **common, "state": state, **archives,
                                   "recentOps": []}), version)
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
        if again != text:
            raise Changed(_("The sync folder changed while sending. Try again."))
        ref = {"syncVersion": 1, "vectorClock": clock, "file": state_name}
        source.write(name, encode({"version": 3, **common, "recentOps": [],
                                   "snapshotRef": ref}), version)
    return Replaced(1, reader.read(source, password).data, previous)

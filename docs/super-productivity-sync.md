---
type: Reference
title: Super Productivity's sync files
description: The remote files Super Productivity writes to WebDAV, Nextcloud, Dropbox, OneDrive or a local folder (v2 sync-data.json, v3 split files), their prefix, compression and encryption, the operation log inside, and what Pensum needs to read them and to join as a sync client.
tags: [super-productivity, sync, webdav, format, encryption]
sources:
  - id: sp
    title: Super Productivity 19.3.1, commit 590178d7 (2026-11-04)
    url: https://github.com/johannesjo/super-productivity/tree/590178d7b9f1214385457625efb9f6abbbe9f980
  - id: sp20
    title: Super Productivity 20.0.0, commit 4db0e112 (2026-11-06)
    url: https://github.com/johannesjo/super-productivity/tree/4db0e11236bc784d3184a9e252930b4bd53df823
  - id: sp2032
    title: Super Productivity 20.3.2, commit 6b023e11 (2026-12-06), the version the real-app test pins
    url: https://github.com/johannesjo/super-productivity/tree/6b023e11b87c2e5087950ac203eea941e4d79ade
  - id: syncdocs
    title: Super Productivity, docs/sync-and-op-log/
    url: https://github.com/johannesjo/super-productivity/tree/590178d7b9f1214385457625efb9f6abbbe9f980/docs/sync-and-op-log
generated: { by: claude-code/2.1.318, at: 2026-11-12T17:00:00Z }
---

Analysis for milestone M4 (sync with Super Productivity). Facts from
version 19.3.1[^sp] and its sync documentation[^syncdocs], checked
again at 20.0.0[^sp20] where marked. Pensum **reads** a sync folder
since #28 ([below](#what-pensum-reads-28)); it does not write to one.

# Architecture in one paragraph

Since version 17 every change in Super Productivity is an **operation**
(op) in a local operation log. One user intent is one op; ops carry a
vector clock and are replayed through the same reducers on other
devices. Sync providers move ops: SuperSync (Super Productivity's own
server) through an ordered op API, all file providers (WebDAV,
Nextcloud, Dropbox, OneDrive, local folder) through one shared file
format that holds a **full state snapshot plus the recent ops**.

# File envelope

Every remote file is text: `pf_` + `C` if gzip-compressed + `E` if
encrypted + a model version + `__`, then the payload
(`packages/sync-core/src/sync-file-prefix.ts`, prefix constant in
`src/app/op-log/sync-providers/provider.const.ts`). For the sync files
the version is the file format version (`2`), e.g. `pf_C2__H4sIA…`.

- Compression: gzip, then base64 (`packages/sync-core/src/compression.ts`).
  Off by default (`globalConfig.sync.isCompressionEnabled`).
- Encryption: AES-256-GCM with a key from Argon2id (memory 64 MiB,
  3 iterations, parallelism 1); binary layout
  `[salt 16][iv 12][ciphertext + tag]`, base64. Files of older versions
  use PBKDF2 without a salt prefix (`packages/sync-core/src/encryption.ts`,
  `encryption/argon2.ts`, `encryption/legacy.ts`). Compression is applied
  before encryption.

Checked at 20.0.0 (`compression.ts`, `encryption.ts`,
`encryption/argon2.ts`, `encryption/legacy.ts`, `encryption/web-crypto.ts`):
compressed text is base64 of gzip; the encrypted part is the compressed
(or plain) text; the Argon2id key uses the UTF-8 password, a 32-byte
output and no secret or associated data; AES-GCM has no associated
data. The older layout is `[iv 12][ciphertext + tag]` with
PBKDF2-SHA256, salt = the password, 1000 rounds; Super Productivity
falls back to it when the Argon2id layout fails, and so does Pensum.
Pensum (`pensum/sync/crypto.py`, #29) takes Argon2id from the bundled
`argon2-cffi-bindings` (built from source) and AES-GCM from the
runtime's OpenSSL through ctypes; PBKDF2 from Python's `hashlib`.

# v2: one file, `sync-data.json`

Default for an empty folder (`EMPTY_FOLDER_SYNC_FORMAT = 'v2'`), in the
folder `super-productivity` (WebDAV/Nextcloud) or `Super Productivity`
(OneDrive). Shape `FileBasedSyncData`
(`packages/sync-providers/src/file-based-sync-data.ts`):

| Field | Meaning |
|---|---|
| `version` | `2` |
| `syncVersion` | counter, +1 per upload; optimistic lock |
| `schemaVersion` | app data schema version |
| `vectorClock` | causal state after all ops in this file |
| `snapshotBaseClock` | clock of the last full replacement (optional) |
| `lastModified`, `clientId` | last writer |
| `state` | full `AppDataComplete` without the archives |
| `archiveYoung`, `archiveOld` | the archives (optional) |
| `recentOps` | up to 2000 compact ops, each with `sv` (the `syncVersion` it arrived in) |
| `oldestOpSyncVersion`, `oldestBatchComplete` | how far back `recentOps` reaches |

`sync-data.json.bak` is the previous version; `migration.lock` guards a
migration. A folder with only the old v16 `__meta_` file is refused.

# v3: split files (opt-in "Surgical sync")

`sync-ops.json` (small, the commit point: the same fields without
`state`/archives, plus `snapshotRef {syncVersion, vectorClock, rev?,
file?}`) and an immutable snapshot `sync-state__<syncVersion>__<random>.json`
(or the fixed `sync-state.json`) with `state` and archives. After the
migration `sync-data.json` is overwritten with a tombstone
`{version: 3, format: "split"}` so v2 clients stop.

# Compact operations

`src/app/op-log/persistence/compact/compact-operation.types.ts`:
`id` (uuid v7), `a` action type (short code), `o` op type (`CRT`, `UPD`,
`DEL`, `MOV`, `BATCH`, `SYNC_IMPORT`, `BACKUP_IMPORT`, `REPAIR`), `e`
entity type (`TASK`, `PROJECT`, `TAG`, …), `d` entity id or `ds` ids,
`p` payload (the NgRx action's payload), `c` client id, `v` vector clock
(`{clientId: counter}`, at most 20 entries), `t` timestamp, `s` schema
version. The short codes are mapped in `operation-codec.service.ts` and
`core/action-types.enum.ts`.

A generic op exists for every entity type: `[<ENTITY>] LWW Update`
(`packages/sync-core/src/lww-update-action-types.ts`) carries the
changed fields of one entity and resolves conflicts last-writer-wins.

# How a client syncs with a v2 file

1. Download `sync-data.json` and remember its revision (ETag).
2. Apply the ops of `recentOps` with `sv` above the last `syncVersion`
   it saw; if it missed more than `recentOps` holds, replace the local
   state with `state` (a gap).
3. Concurrent ops (by vector clock) go through conflict resolution:
   field-level patches, then last-writer-wins.
4. Upload: own ops appended to `recentOps`, `state` replaced by the
   merged state, `syncVersion` + 1, written with the revision as
   condition (CAS where the provider supports it; WebDAV only with
   strong ETags).

# What this means for Pensum

- **Reading** (show a synced Super Productivity dataset, read-only) needs
  only the envelope, gzip and decryption, and `state`: small and safe.
- **Writing as a client** means producing ops that Super Productivity's
  reducers replay to exactly the state Pensum shows. Plain field edits
  of one entity map to LWW Update ops; creating and deleting tasks and
  moving them between lists are multi-entity actions with their own
  reducers (`src/app/root-store/meta/task-shared-meta-reducers/`) whose
  payloads Pensum would have to match exactly. Super Productivity's own
  rules call sync changes high-risk and require reproductions for every
  conflict path. M4 therefore starts read-only and writes only after an
  end-to-end test against a real Super Productivity on a test folder.
- A **full-state write** (a `SYNC_IMPORT` op with a new `state`) is
  simpler but replaces the data on every device and drops their
  concurrent changes by design; acceptable only as an explicit
  "Replace remote data" action, never for routine edits.

# What Pensum reads (#28)

`pensum/sync/` (no GTK), page "Read Sync Folder…" in the main menu
(`pensum/ui/sync_page.py`):

- **Sources**: a WebDAV server (also Nextcloud: the WebDAV address,
  e.g. `https://cloud.example.org/remote.php/dav/files/<user>/`, plus
  the folder, default `super-productivity`) read with **GET only**
  (`webdav.py`; a test checks that no other module opens connections),
  password in the keyring (libsecret, Secret portal in the Flatpak); or
  a folder on the device chosen through the file chooser portal.
- **v2**: `sync-data.json`, envelope without `C`/`E`. At 20.0.0 every
  upload rewrites `state` with the uploader's full state after its ops
  (`_buildMergedSyncData` in `file-based-sync-adapter.service.ts`), so
  `state` is the current dataset; `recentOps` only says what changed.
  At 20.0.0 the archives are inside `state` (19.x: next to it). At
  20.3.2 an upload writes them next to `state` from its archive store
  and leaves an empty copy inside; Super Productivity reads the ones next
  to `state` first (`snapshotStateWithArchives`), and so does Pensum
  since #130 (before, it lost the archive of such a file). Login settings are stripped from `state` before upload.
- **v3**: `sync-ops.json` and the snapshot its `snapshotRef` names
  (then `sync-state.json`, `.bak`, each checked against `syncVersion`
  and vector clock). At 20.0.0 the snapshot is rewritten only on
  compaction; the ops after it are replayed ([below](#replaying-operations-30)),
  and a folder with an op Pensum can't apply yet is refused with the
  action's name.
- Compressed and encrypted files (#29): the encryption password is a
  field on the page, kept in the keyring per folder; a missing or wrong
  password is said as such.
- Refused with a message: a v16 `__meta_` folder, a v3 tombstone
  without ops file, an unknown version.
- **Changes since the last read**: the ops with `sv` above the
  `syncVersion` read last from the same source (remembered in
  settings); task ids from `d`/`ds`, plus the subtasks a `DEL` op's
  payload carries (deleting a parent sends one op naming only the
  parent). If `oldestOpSyncVersion` is past that version the count is
  "more than the folder keeps".
- **Import** replaces Pensum's data like a backup import (backup of the
  current data first, `Files.import_data`); `validate.problems()` stays
  empty (unit, UI and real-app tests).

## Checked against a real Super Productivity

`tests/real_app/run_sync.sh` (CI job `real-app`, [how to run
it](dev-environment.md#sync-test)): a WebDAV test server (wsgidav, with
CORS, since the web app calls WebDAV from the browser), Super
Productivity set up through its own sync dialog ("Other options" →
WebDAV) by Playwright. Round 1 adds four tasks, completes one, adds a
subtask; round 2 renames, completes, deletes the parent with its
subtask and adds a task; each round syncs. Pensum then reads the folder
over WebDAV and from disk and the test checks: every file byte-identical
before and after; ids of tasks, projects, tags and archived tasks and
the task fields (title, done, project, tags, parent, subtasks,
estimate, time spent, doneOn, notes, dueDay, created) equal Super
Productivity's own export; the tasks it shows open/done in Today are
open/done in the read data; `validate.problems()` empty, also after an
import; in round 2 the ops since round 1 name every task Super
Productivity changed. Three wrong decodes must fail these checks and
do: keeping the first snapshot, ignoring `recentOps`, and reading the
previous file `sync-data.json.bak`. The whole run is done twice: with
plain files, and with compression and encryption switched on in Super
Productivity's own settings (#29; there a wrong or missing password
must fail too). First runs on 2026-11-12 against the live web app
(20.0.0), green; CI runs the pinned image.

Found on the way: Super Productivity 20 itself moved a done task's
`doneOn` by a few milliseconds between the export after round 1 and
round 2 with no op (the op carried the later value), so "changed" in
the test means user-visible fields, not timestamps.

## Replaying operations (#30)

`pensum/sync/replay/` applies ops the way Super Productivity's reducers
do on a device that receives them (20.0.0: `task-shared-crud.reducer.ts`,
`section-shared.reducer.ts`, `task-shared-deadline.reducer.ts`,
`task.reducer.ts`, `task.reducer.util.ts`, `task-shared-helpers.ts`,
`global-config.reducer.ts`; meta-reducer order from
`meta-reducer-registry.ts`). It takes compact ops (`a` short code,
`action-type-codes.ts`) and SuperSync's full ops. Supported, read-only:

| Action | Code | Rules |
|---|---|---|
| `[Task Shared] addTask` | `HA` | default task fields, Today never in `tagIds`, top or bottom of the project list or backlog (backlog only if enabled), above the previous repeat instance if there is one, Today's order when due today, a planner day when due later |
| `[Task] Add SubTask` | `TA` | parent's project, no tags; the first subtask takes the parent's time spent and estimate; parent's `subTaskIds`, estimate (open time left of the subtasks) and time spent (per-day sums) recalculated |
| `[Task Shared] updateTask` | `HU` | a completion-day `dueDay` dropped for scheduled tasks and subtasks; the in-progress tag dropped on completion; tag lists (out of left tags, on top of joined ones); time spent with the difference passed to the parent; estimate recalculated on the parent; `doneOn` from the change or now, removed when undone; `modified` = now; Today's order and planner days follow `dueDay` |
| `[Task Shared] deleteTask` | `HD` | the task and all its subtasks out of tasks, the project's lists, every tag and every section; a last subtask gives its time spent and estimate to the parent |
| `[Global Config] Update Global Config Section` | `CU` | only `sync`, which stays local (stripped from synced data): no change |

Refused for now: every other action; `updateTask` with `projectId`
(project moves touch sections); `addTask` with a deadline (auto
planning); deleting a calendar (`ICAL`) task; other settings sections.
"Today" is the replaying device's logical day, as in Super
Productivity. JavaScript's truthiness is kept where the reducers rely
on it (an empty `tagIds` list or `timeSpentOnDay` object counts as
given).

The real-app sync test checks it: in round 2 the data read in round 1
plus the ops since must equal what Super Productivity holds (tasks with
all fields, task order, project, tag and section lists, planner days),
and the same replay without the deletes, updates or adds must fail. A
third scenario uses Surgical sync (v3), where reading itself needs the
replay. Not compared: `modified` (the time of replay) and `doneOn`
within a second, because the device that completes a task keeps its own
clock's value in its state while the op carries a value a few ms later,
which every other device applies (and Super Productivity itself after a
reload).

## What Pensum writes (#30)

**Send Changes** on the sync page ([decision](decisions/sync-writing.md),
`pensum/sync/writer.py`, `base.py`, `pensum/ui/sync_send.py`):

- **Base**: the dataset as it was imported from (or last sent to) the
  folder, kept as `sync-base.json` next to the data file with the
  folder's key and `syncVersion`. Sending needs one import first.
- **Sendable**: per task, a new `title`, `notes`, `isDone` (with
  `doneOn`) and `timeEstimate`; `modified` follows. Each changed task is
  one op as Super Productivity 20.0.0 writes it for the same edit (seen
  in its own sync files): `{id: <UUID v7>, a: "HU", o: "UPD", e: "TASK",
  d, ds: [d], p: {actionPayload: {task: {id, changes}}, entityChanges:
  []}, c, v, t, s}`. Any other difference to the base (tasks added or
  deleted, tracked time, other task fields, other slices; the timer's
  `currentTaskId` aside) blocks the send; nothing is written, and a
  dialog names the changes in the user's words (`pending.py`) and offers
  [Replace Sync Folder](#replacing-the-folders-data-130).
- **Clock**: Day Planner has its own 8-character client id (settings);
  each op's vector clock is the folder's clock with Day Planner's counter
  raised (at most 20 entries), so it follows everything the folder had.
- **File**: the ops go to the end of `recentOps` with `sv` = the new
  `syncVersion` (old + 1); at more than 2000 ops whole batches are
  dropped from the front (`oldestOpSyncVersion`, `oldestBatchComplete`);
  `vectorClock`, `lastModified`, `clientId` updated. In v2 `state`
  becomes the old state with the ops applied by `pensum.sync.replay`,
  as `_buildMergedSyncData` keeps `state` current. In split folders
  (v3, #31) only `sync-ops.json` changes, the commit point: the
  snapshot it names stays as it is, and readers replay the ops after it
  (as Super Productivity 20 rewrites the snapshot only on compaction).
  Compression and
  encryption stay as found (a new random salt and IV, Argon2id key).
- **Safety**: written only if the file is still the version read
  (WebDAV `PUT` with `If-Match` on its ETag; without an ETag, and in a
  local folder, the content is compared first). When the folder moved
  on since the base, its ops since are in `recentOps`; if
  `recentOps` no longer reaches the base, nothing is written ("import
  first").
- **Conflicts** (#153): Day Planner's edit of a task one of those ops
  changes or removes (edited or deleted in Super Productivity), or of a
  task no longer in the folder (v2 `state`, v3 snapshot plus ops), is
  dropped, the folder's task wins; the other edits are sent. Which
  tasks an op touches is one rule, `changes.task_ids`, shared with the
  sync page's change count (#149): its `d`/`ds`, and for removals also
  what they do not name, the tasks of a deleted project (`allTaskIds`
  of `deleteProject`, else the base's tasks of that project), the
  subtasks of a deleted task (`task.subTaskIds` of `deleteTask`) and of
  the tasks of a `moveToArchive` (older logs name only the top-level
  ones), plus the base's `subTaskIds` of every removed task for ops
  that carry ids only. The toast says how many were not sent ("1 conflict not sent");
  while a dropped task still exists, its **Undo** applies the edit
  again with the `updateTask` rules (`writer.restore`), as a new edit
  for the next send. With only conflicting edits nothing is written,
  but Day Planner still takes the folder's data, so the next send
  starts from it. Before, the send was blocked and the import it asked
  for lost every other unsent edit.
- Afterwards Day Planner reads the folder and takes its data, so both
  show the same; that data is the new base.
- **Closing or quitting while it runs** (#188): Day Planner ends only
  after the answer was stored
  ([closed windows](closed-pages.md#closed-windows)).
- **Edits made while it runs** (#160): the window stays usable, so
  Day Planner's data may have moved on since the send began.
  `pensum/sync/merge.py` applies what changed since on top of the
  folder's data (three-way: data at the start of the send, folder, data
  now): what one side changed is taken from it, changed on both the
  phone's newer value wins, lists of ids are merged entry by entry,
  tracked time and breaks are added up, a day's work runs from the
  earlier start to the later end, and a task planned on both sides keeps
  the phone's plan whole (day, time, reminder). Finished on both sides it
  is archived once. Deleted on either side stays deleted; an
  edit of a task the folder no longer has counts as a conflict in the
  toast. What was added stays: a task whose list is gone goes to the
  default list, a subtask whose parent is gone becomes a task. The
  running timer (`currentTaskId`) is this device's and stays, unless its
  task is gone, done or a parent now. The base is the folder's data
  without these edits, so they count as not sent. What the folder's data
  already had wrong (a stale id in Today's order) is left as it is: a
  repair would be a change that can't be sent and would block the next
  send.
- **Undo after a sync** (#162): the Undo of a deletion or Finish Day used
  to put back a copy of the whole dataset, and with it took back what a
  send had brought in meanwhile. Now `merge.take_back` runs the same
  merge the other way round: start is the data right after the change,
  one side the data from before it, the other the data now, which wins
  where both changed something. While the toast is shown, both copies
  get the folder's data like Day Planner's own (`onto_folder`), so a
  task deleted during a send comes back with the desktop's newer edits
  and does not count as a change to send. Replace Sync Folder changes
  only the folder's sync settings here, which stay too. An import
  replaces the change as well, so its toast goes; the backup made before
  the import is the way back.
- **One place** (`pensum/sync/merge_places.py`, review of #164): a menu
  folder's lists and a section's tasks are merged entry by entry, so a
  list or task moved on both sides, or moved after its folder or section
  was deleted and then put back by Undo, was in both places. Now it is
  only where it was moved here (for Undo: where it is now), and not in a
  section of a list or of Today it has left. What one side's data
  already had wrong stays, as above.

Checked against a real Super Productivity (`run_sync.sh`, round 3,
plain, compressed and encrypted, and split files): Pensum renames a
task, sets its estimate and marks another done; Super Productivity
adds a task without having synced (so its upload is concurrent), syncs
with no sync error, and its export and Today show Pensum's three edits
and its own task. Unit tests: `tests/test_sync_write.py` and, for edits
made during a send, `tests/test_sync_merge.py`, for Undo
`tests/test_undo.py` (a local folder; edits during a send are not part
of the real-app round).

## Replacing the folder's data (#130)

**Replace Sync Folder** ([decision](decisions/sync-writing.md),
`pensum/sync/replace.py`, `pensum/ui/sync_replace.py`) writes Day
Planner's whole dataset as Super Productivity 20.3.2[^sp2032] writes a
full-state replacement itself (`_uploadSnapshot` and
`_uploadSnapshotSplit` in `file-based-sync-adapter.service.ts`; the
same when its user picks "use local" in a conflict):

- v2: `sync-data.json` with `syncVersion` 1, `recentOps` empty, `state`
  the dataset with the archives, the archives also next to it, and
  `vectorClock` = `snapshotBaseClock` = the folder's clock with Day
  Planner's counter raised. Super Productivity's gap detection
  (`file-based-sync-gap.util.ts`) sees a replacement whose base it has
  not loaded, downloads from 0 and takes `state`; with unsynced local
  edits it asks in its conflict dialog instead.
- v3: a new snapshot `sync-state__1__<random>.json`, then
  `sync-ops.json` (no ops, `snapshotRef` with `file`) as the commit
  point, written only if it is still the one read; the old snapshot
  stays (Super Productivity prunes it).
- The folder's own sync settings stay in `state`; without them Day
  Planner's go without the device-only keys, login forms and key
  (`stripLocalOnlySyncSettingsFromAppData`).
- Refused while the folder is not at the base: another `syncVersion` or
  another vector clock (every replacement starts again at 1, Super
  Productivity's too, so the number alone does not tell; the clock is in
  `sync-base.json` since #130). A base saved before has no clock; it
  counts only when it knows the folder's whole archive, which the older
  reader could miss, and Git Sync's last send reached the desktop. Then
  Send Changes does not offer the replacement but says to import first.
- Refused when Day Planner's data has a problem
  (`validate.problems()`) the folder's has not.
- The folder's previous data is copied to Day Planner's backups folder
  before anything is written; without the copy nothing is. The running
  timer is not written. Day Planner keeps its own data and only takes the
  folder's sync settings; what was written is the base, so an edit made
  during the write stays an unsent change.

**Send Changes** refuses a folder whose data was replaced since the base
(its `snapshotBaseClock` is not covered by the base's clock, as in Super
Productivity's `isSnapshotBaseUnseen`): its ops don't tell what changed.

The sync page has a status line on top (`pensum/ui/sync_status.py`,
like the Domus apps): "Not imported yet", "All changes sent" or "3
changes not sent" (tasks added, deleted or changed and other parts
changed since the base, `pending.count`), and "Read 5 min ago, sent
never". An edit taken back (only `modified` differs) does not count.
After a read that finds Git Sync's last send undelivered it says "Last
sent changes did not arrive". Import warns with the same count, and of an
undelivered send, before it replaces them. After a write to the folder
the page forgets what it read before, so that it can't be imported.

Checked against a real Super Productivity (`run_sync.sh`, round 4, all
four scenarios): Pensum finishes the day (three done tasks into the
archive), adds a task and tracks time; Send Changes refuses with the
changes named; Replace Sync Folder writes. Super Productivity syncs
with no conflict dialog and no sync error, shows the new task, then
adds its own and syncs on top; its export and the folder read by Pensum
agree (archive, tracked time, the new tasks). Unit tests:
`tests/test_sync_replace.py`.

## Through a Git repository

The same files, kept in a GitHub repository by the Super Productivity
plugin Git Sync: [Git Sync](git-sync.md).

## SuperSync

Super Productivity 20 offers SuperSync first in its sync dialog; WebDAV,
Dropbox and the local folder are behind "Other options" and a code
comment calls them "legacy sync providers", but they are neither
deprecated nor removed.

Probed on 2026-11-12 with a test account on `sync.super-productivity.com`
(live web app 20.0.0, [how](dev-environment.md#supersync-probe), #34):

- The API answers `GET /api/sync/ops?sinceSeq=<n>&limit=<m>` with a
  bearer token: `{ops: [{serverSeq, receivedAt, op}], hasMore,
  latestSeq, serverTime, capabilities}`. Each `op` has `id`,
  `clientId`, `actionType`, `opType`, `entityType`, `entityId`,
  `payload`, `vectorClock`, `schemaVersion`, `timestamp`,
  `isPayloadEncrypted`.
- Encryption is mandatory (Super Productivity asks for the password on
  setup). `payload` is encrypted exactly like an encrypted sync file
  (`pensum.sync.crypto.decrypt` reads it) and decrypts to JSON.
- Setting up SuperSync uploads one full-state op (`SYNC_IMPORT`, action
  `[SP_ALL] Load(import) all data`) whose payload is the whole dataset:
  read into Pensum it has `validate.problems()` empty. Every later change
  is a single op with the NgRx action's payload, e.g. `CRT [Task Shared]
  addTask` (`{actionPayload: {task, workContextId, …}}`) and `UPD [Task
  Shared] updateTask` (`{actionPayload: {task: {id, changes}},
  entityChanges}`).
- So the current data = the newest full-state op + every later op
  replayed through Super Productivity's reducers. The server cannot do
  that (it cannot decrypt). Reading SuperSync therefore needs the op
  replay of #30; without it Pensum could only show the data as of the
  last full-state op, which would silently miss later changes.
- The WebSocket (`/api/sync/ws?token=…`) carries the token in the URL;
  it is only a push trigger and not needed for reading.

# Not yet checked

- Replace Sync Folder with the owner's folder
  ([owner checks](owner-checks.md#sending-changes-to-the-sync-folder-30)).

- Sending to the owner's own server and folder
  ([owner checks](owner-checks.md#sending-changes-to-the-sync-folder-30)).

- WebDAV from the Flatpak on the phone (`--share=network` is set), and
  the Secret portal on Phosh.
- A real Nextcloud (the test server is wsgidav).
- Argon2id speed on the phone (64 MiB, 3 passes; 0.14 s on the cloud host), and that the GNOME runtime's libcrypto loads as `libcrypto.so.3` in the Flatpak.
- Which ETag strength the owner's WebDAV server gives.

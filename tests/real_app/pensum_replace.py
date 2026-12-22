"""The sync test's replacing step (#130, docs/super-productivity-sync.md):
after round 3, Pensum takes the folder's data as its base and makes the
changes Send Changes can't send one by one, the way its UI does: Finish
Day (the done tasks into the archive), a new task in Today and tracked
time. Send Changes must refuse them with their names; Replace Sync
Folder (pensum.sync.replace) then writes the whole data over WebDAV (or
GitHub, test_source.py). Super Productivity's round 4 must take it
without asking and keep syncing on top of it (check_sync.py round 4).

    python3 tests/real_app/pensum_replace.py DIR

Same environment as check_sync.py. Prints ids and counts, never titles.
Exits 1 on a difference."""
import copy
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
for toolkit in (ROOT.parent / "phosh-toolkit", ROOT / ".phosh-toolkit"):
    sys.path.insert(0, str(toolkit / "lib"))

from pensum.store import archive, tasks, tracking, validate  # noqa: E402
from pensum.store.dataset import Context, Dataset  # noqa: E402
from pensum.sync import base as sync_base, reader, replace, writer  # noqa: E402
from test_source import sync_source  # noqa: E402

PASSWORD = os.environ.get("PENSUM_SYNC_PASSWORD") or None
FENCE = "Sync test: paint the fence"
DOOR = "Sync test: oil the door"
TRACKED = 25 * 60 * 1000


def by_title(data):
    return {t["title"]: t for t in data["task"]["entities"].values()}


def main(directory):
    directory = Path(directory)
    snapshot = reader.read(sync_source()[0], PASSWORD)
    base = copy.deepcopy(snapshot.data)
    ds = Dataset(copy.deepcopy(snapshot.data))
    done = [t["id"] for t in ds.tasks.values() if t.get("isDone") and not t.get("parentId")]
    archive.archive_tasks(ds, done)
    tasks.add_task(ds, FENCE, Context.today())
    tracking.add_time(ds, by_title(ds.data)[DOOR]["id"], TRACKED)
    problems = []
    client = writer.new_client_id()
    try:
        writer.send(sync_source()[0], PASSWORD, ds.data, base, snapshot.sync_version, client)
        problems.append("Send Changes sent what it can't send one by one")
    except writer.Blocked as blocked:
        print(f"send refused: {', '.join(blocked.reasons)}")
        if not blocked.reasons:
            problems.append("the refusal names no changes")
    kept = []
    result = replace.replace(sync_source()[0], PASSWORD, ds.data, sync_base.of(snapshot), client,
                             keep=kept.append)
    after = reader.read(sync_source()[0], PASSWORD)
    print(f"replaced: syncVersion {snapshot.sync_version} -> {after.sync_version}, "
          f"{len(done)} tasks archived, {len(after.data['task']['ids'])} tasks")
    now = by_title(after.data)
    archived = set(after.data["archiveYoung"]["task"]["ids"]) | set(
        after.data["archiveOld"]["task"]["ids"])
    if result.sync_version != 1 or after.sync_version != 1 or after.ops:
        problems.append("syncVersion or recentOps of a replacement")
    if FENCE not in now or now.get(DOOR, {}).get("timeSpent") != TRACKED:
        problems.append("the new task or the tracked time")
    if not done or not set(done) <= archived or set(done) & set(after.data["task"]["ids"]):
        problems.append("the finished day's tasks in the archive")
    if [data["task"]["ids"] for data in kept] != [snapshot.data["task"]["ids"]]:
        problems.append("the folder's previous data")
    problems += validate.problems(after.data)
    for p in problems:
        print(f"FAIL: {p}")
    if not problems:
        print("ok: Pensum's replacement written and read back")
    (directory / "replaced.pensum.json").write_text(json.dumps({"archived": done,
                                                                "client": client}))
    return 1 if problems else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))

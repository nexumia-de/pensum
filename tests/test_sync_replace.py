"""Replace Sync Folder (#130, pensum.sync.replace): the file written is
Super Productivity's own full-state replacement, v2 and split, plain and
encrypted, through a folder and Git Sync; refused while the folder has
changes Day Planner has not imported; the unsent-change count
(pensum.sync.pending) and the sync page's dialog, status line and import
warning. Super Productivity taking the replacement is checked by
tests/real_app (run_sync.sh, round 4)."""
import copy
import json
import os
import shutil

import pytest

from pensum import settings
from pensum.store import archive, tasks, tracking, validate
from pensum.store.dataset import Context, Dataset
from pensum.sync import envelope, pending, reader, replace, writer
from pensum.sync.local import LocalFolder
from pensum.sync.webdav import Changed

from conftest import FIXTURES

NOW = 1_795_400_000_000
CLIENT = "PensumT1"


@pytest.fixture
def folder(tmp_path):
    shutil.copy(FIXTURES / "sync" / "sync-data.json", tmp_path / "sync-data.json")
    return LocalFolder(tmp_path)


def unsendable(snapshot):
    """The base and a copy with what Send Changes can't send: a new task,
    tracked time and a finished day (the archive)."""
    base = copy.deepcopy(snapshot.data)
    ds = Dataset(copy.deepcopy(snapshot.data))
    open_ = [t["id"] for t in ds.tasks.values() if not t.get("isDone") and not t.get("parentId")]
    done = [t["id"] for t in ds.tasks.values() if t.get("isDone") and not t.get("parentId")]
    new = tasks.add_task(ds, "Added on the phone", Context.today())
    tracking.add_time(ds, open_[0], 60_000)
    archive.archive_tasks(ds, done[:1])
    return base, ds, new["id"] if isinstance(new, dict) else new, done[0]


def archived(data):
    """Finishing a day may move the archive on to archiveOld."""
    return data["archiveYoung"]["task"]["ids"] + data["archiveOld"]["task"]["ids"]


def test_unsendable_changes_are_named_in_the_users_words(folder):
    snapshot = reader.read(folder)
    base, ds, _new, _done = unsendable(snapshot)
    changes, blocked = writer.local_changes(base, ds.data)
    assert "finished days" in blocked and "new or deleted tasks" in blocked
    assert "tracked time" in blocked
    assert not any(name in " ".join(blocked) for name in ("archiveYoung", "timeSpentOnDay"))
    with pytest.raises(writer.Blocked) as found:
        writer.send(folder, None, ds.data, base, snapshot.sync_version, CLIENT, NOW)
    assert found.value.reasons == blocked
    assert pending.count(base, ds.data) >= 3
    assert pending.count(base, base) == 0
    # The running timer is this device's only.
    timer = copy.deepcopy(base)
    timer["task"]["currentTaskId"] = next(iter(timer["task"]["ids"]))
    assert pending.count(base, timer) == 0


def test_replace_writes_super_productivitys_full_state_file(folder):
    snapshot = reader.read(folder)
    base, ds, new, done = unsendable(snapshot)
    before = envelope.decode(folder.read("sync-data.json"))[0]
    result = replace.replace(folder, None, ds.data, snapshot.sync_version, CLIENT, NOW)
    after = envelope.decode(folder.read("sync-data.json"))[0]
    assert (after["version"], after["syncVersion"], after["recentOps"]) == (2, 1, [])
    assert after["clientId"] == CLIENT and after["lastModified"] == NOW
    assert after["schemaVersion"] == before["schemaVersion"]
    clock = dict(before["vectorClock"], **{CLIENT: 1})
    assert after["vectorClock"] == after["snapshotBaseClock"] == clock
    assert after["archiveYoung"] == after["state"]["archiveYoung"]
    assert result.sync_version == 1 and result.previous == snapshot.data
    read = reader.read(folder)
    assert new in read.data["task"]["entities"]
    assert done in archived(read.data)
    assert read.data["task"]["entities"] == ds.data["task"]["entities"]
    assert result.data == read.data
    assert validate.problems(read.data) == []


def test_replace_keeps_the_folders_sync_settings(folder):
    snapshot = reader.read(folder)
    ds = copy.deepcopy(snapshot.data)
    ds["globalConfig"]["sync"].update(syncInterval=60_000, isManualSyncOnly=True,
                                      encryptKey="phone secret")
    replace.replace(folder, None, ds, snapshot.sync_version, CLIENT, NOW)
    state = envelope.decode(folder.read("sync-data.json"))[0]["state"]
    assert state["globalConfig"]["sync"] == snapshot.data["globalConfig"]["sync"]
    # Without the folder's own: Day Planner's, without device-only keys.
    del snapshot.data["globalConfig"]["sync"]
    found = replace.snapshot_state(ds, snapshot.data)["globalConfig"]["sync"]
    assert "syncInterval" not in found and "isManualSyncOnly" not in found
    assert "encryptKey" not in found and "webDav" not in found
    assert found["syncProvider"] is None


def test_replace_is_refused_while_the_folder_has_unimported_changes(folder):
    snapshot = reader.read(folder)
    _base, ds, _new, _done = unsendable(snapshot)
    text = folder.read("sync-data.json")
    with pytest.raises(writer.Blocked, match="not imported"):
        replace.replace(folder, None, ds.data, snapshot.sync_version - 1, CLIENT, NOW)
    assert folder.read("sync-data.json") == text


def test_replace_of_an_encrypted_folder_stays_encrypted(tmp_path):
    payload = envelope.decode((FIXTURES / "sync" / "sync-data.json").read_text())[0]
    (tmp_path / "sync-data.json").write_text(
        envelope.encode(payload, "2", compressed=True, encrypted=True, password="pw"))
    folder = LocalFolder(tmp_path)
    snapshot = reader.read(folder, "pw")
    _base, ds, new, _done = unsendable(snapshot)
    replace.replace(folder, "pw", ds.data, snapshot.sync_version, CLIENT, NOW)
    assert folder.read("sync-data.json").startswith("pf_CE2__")
    assert new in reader.read(folder, "pw").data["task"]["entities"]


def _split(tmp_path):
    payload = envelope.decode((FIXTURES / "sync" / "sync-data.json").read_text())[0]
    ref = {"syncVersion": payload["syncVersion"], "vectorClock": payload["vectorClock"],
           "file": "sync-state__3__abc.json"}
    ops_file = {key: value for key, value in payload.items() if key != "state"}
    ops_file.update(version=3, snapshotRef=ref)
    state_file = {**{k: v for k, v in payload.items() if k != "recentOps"}, "version": 3}
    (tmp_path / "sync-ops.json").write_text("pf_3__" + json.dumps(ops_file))
    (tmp_path / ref["file"]).write_text("pf_3__" + json.dumps(state_file))
    (tmp_path / "sync-data.json").write_text('pf_2__{"version": 3, "format": "split"}')
    return LocalFolder(tmp_path)


def test_replace_of_split_files_writes_a_new_snapshot_then_the_ops_file(tmp_path):
    folder = _split(tmp_path)
    snapshot = reader.read(folder)
    _base, ds, new, _done = unsendable(snapshot)
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    replace.replace(folder, None, ds.data, snapshot.sync_version, CLIENT, NOW)
    now = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    added = sorted(set(now) - set(before))
    assert len(added) == 1 and added[0].startswith("sync-state__1__")
    assert {k: v for k, v in now.items() if k not in added and k != "sync-ops.json"} == {
        k: v for k, v in before.items() if k != "sync-ops.json"}
    ops = envelope.decode(folder.read("sync-ops.json"))[0]
    state = envelope.decode(folder.read(added[0]))[0]
    assert (ops["version"], ops["syncVersion"], ops["recentOps"]) == (3, 1, [])
    assert ops["snapshotRef"] == {"syncVersion": 1, "vectorClock": ops["vectorClock"],
                                  "file": added[0]}
    assert ops["snapshotBaseClock"] == ops["vectorClock"] == state["vectorClock"]
    assert "snapshotBaseClock" not in state and state["syncVersion"] == 1
    read = reader.read(folder)
    assert read.format == "v3" and new in read.data["task"]["entities"]
    assert validate.problems(read.data) == []


def test_split_ops_file_changed_meanwhile_is_not_overwritten(tmp_path):
    folder = _split(tmp_path)
    snapshot = reader.read(folder)
    _base, ds, _new, _done = unsendable(snapshot)
    write = folder.write

    def desktop_meanwhile(name, text, version):
        write(name, text, version)
        if name.startswith("sync-state__1__"):
            (tmp_path / "sync-ops.json").write_text(
                folder.read("sync-ops.json").replace('"version"', '"version" ', 1))

    folder.write = desktop_meanwhile
    with pytest.raises(Changed):
        replace.replace(folder, None, ds.data, snapshot.sync_version, CLIENT, NOW)
    ops = envelope.decode(folder.read("sync-ops.json"))[0]
    assert ops["syncVersion"] == snapshot.sync_version  # the old commit point stays
    assert reader.read(folder).data == snapshot.data


def test_replace_through_git_sync_hands_over_on_day_planner(tmp_path):
    from github_fake import serve
    from test_sync_github import Desktop, git
    from pensum.sync.github import GitHub
    desktop = Desktop(tmp_path)
    server, api = serve(desktop.origin, token="test", repository="test/sync")
    try:
        snapshot = reader.read(GitHub("test/sync", "test", api=api))
        _base, ds, new, _done = unsendable(snapshot)
        main = desktop.ref("main")
        replace.replace(GitHub("test/sync", "test", api=api), None, ds.data,
                        snapshot.sync_version, CLIENT, NOW)
        assert desktop.ref("main") == main
        assert git(desktop.origin, "rev-parse", "day-planner^") == main
        desktop.take_handoff()
        read = reader.read(LocalFolder(desktop.folder))
        assert read.sync_version == 1 and new in read.data["task"]["entities"]
    finally:
        server.shutdown()


def test_old_settings_get_no_sync_times(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"version": 1, "account": {
        "sync_seen_source": "local:/x", "sync_seen_version": 4}}))
    found = settings.Store(path).load()
    assert (found.sync_seen_version, found.sync_read_at, found.sync_sent_at) == (4, 0, 0)


# --- the sync page --------------------------------------------------------

def test_sync_page_offers_replace_and_replaces(app, tmp_path):
    """Finish a day on the phone and add a task: Send Changes can't send
    them, the dialog offers Replace Sync Folder; confirmed, the folder has
    Day Planner's data, its old data is in the backups folder, the status
    line says all is sent."""
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        pytest.skip("needs a display")
    from journey_support import fresh, iterate, window_with
    from pensum.store import autobackup
    from pensum.sync import base
    from pensum.ui import sync_replace
    folder = tmp_path / "sync"
    shutil.copytree(FIXTURES / "sync", folder)
    window = window_with(app, tmp_path, fresh())
    window.settings.sync_kind = "local"
    window.settings.sync_local_path = str(folder)
    window.show_sync()
    iterate()
    page = window.nav.get_visible_page()
    assert page.status_row.get_title() == "Not imported yet"
    page.read(wait=True)
    page.import_now()
    assert page.status_row.get_title() == "All changes sent"
    assert page.status_row.get_subtitle() == "Read just now, sent never"
    previous = reader.read(LocalFolder(folder)).data
    done = next(t["id"] for t in window.ds.tasks.values()
                if t.get("isDone") and not t.get("parentId"))
    archive.archive_tasks(window.ds, [done])
    new = tasks.add_task(window.ds, "Added on the phone", Context.today())
    new = new["id"] if isinstance(new, dict) else new
    window.changed()
    page.update_status()
    assert page.status_row.get_title().endswith("changes not sent")
    offered = []
    sync_replace.offer = lambda p, reasons: offered.append(reasons)
    try:
        page.send(wait=True)
    finally:
        del sync_replace.offer
    assert offered and "finished days" in offered[0] and not page.banner.get_revealed()
    backups = len(autobackup.listing(window.files.backups))
    sync_replace.run(page, wait=True)
    iterate()
    read = reader.read(LocalFolder(folder))
    assert read.sync_version == 1 and new in read.data["task"]["entities"]
    assert done in archived(read.data)
    assert base.load(window.files, page.source_key)[0] == 1
    newest = json.loads(autobackup.listing(window.files.backups)[0].read_text())
    assert len(autobackup.listing(window.files.backups)) == backups + 1
    assert newest["task"]["ids"] == previous["task"]["ids"]
    assert page.status_row.get_title() == "All changes sent"
    assert page.status_row.get_subtitle() == "Read just now, sent just now"
    assert validate.problems(window.ds.data) == []
    window.close()
    iterate()


def test_import_warns_about_unsent_changes(app, tmp_path):
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        pytest.skip("needs a display")
    from journey_support import fresh, iterate, window_with
    folder = tmp_path / "sync"
    shutil.copytree(FIXTURES / "sync", folder)
    window = window_with(app, tmp_path, fresh())
    window.settings.sync_kind = "local"
    window.settings.sync_local_path = str(folder)
    window.show_sync()
    iterate()
    page = window.nav.get_visible_page()
    page.read(wait=True)
    page._on_import()
    assert "not sent" not in page.import_dialog.get_body()
    page.import_dialog.close()
    page.import_now()
    task = next(t for t in window.ds.tasks.values() if not t.get("isDone"))
    tasks.update(window.ds, task["id"], title="Edited on the phone")
    page.read(wait=True)
    page._on_import()
    assert page.import_dialog.get_body().startswith(
        "1 change in Day Planner was not sent to the sync folder and is lost.")
    page.import_dialog.close()
    window.close()
    iterate()

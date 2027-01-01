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
from pensum.sync import SyncError, base as sync_base, envelope, pending, reader, replace, writer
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
    kept = []
    result = replace.replace(folder, None, ds.data, sync_base.of(snapshot), CLIENT, NOW,
                             keep=kept.append)
    after = envelope.decode(folder.read("sync-data.json"))[0]
    assert (after["version"], after["syncVersion"], after["recentOps"]) == (2, 1, [])
    assert after["clientId"] == CLIENT and after["lastModified"] == NOW
    assert after["schemaVersion"] == before["schemaVersion"]
    clock = dict(before["vectorClock"], **{CLIENT: 1})
    assert after["vectorClock"] == after["snapshotBaseClock"] == clock
    assert after["archiveYoung"] == after["state"]["archiveYoung"]
    assert result.sync_version == 1 and kept == [snapshot.data]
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
    replace.replace(folder, None, ds, sync_base.of(snapshot), CLIENT, NOW)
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
        replace.replace(folder, None, ds.data, sync_base.Base(
            snapshot.sync_version - 1, snapshot.data, {}), CLIENT, NOW)
    assert folder.read("sync-data.json") == text


def _desktop_replaces(folder, title):
    """Super Productivity's user picks "use local": a new full state,
    `syncVersion` 1 again, the desktop's counter raised."""
    payload = envelope.decode(folder.read("sync-data.json"))[0]
    clock = dict(payload["vectorClock"], desktop=payload["vectorClock"].get("desktop", 0) + 1)
    task = next(iter(payload["state"]["task"]["entities"].values()))
    task["title"] = title
    payload.update(syncVersion=1, recentOps=[], vectorClock=clock, snapshotBaseClock=clock)
    payload.pop("oldestOpSyncVersion", None)
    (folder.path / "sync-data.json").write_text(envelope.encode(payload, "2"))
    return task["id"]


def test_a_second_replacement_with_the_same_version_is_noticed(folder):
    snapshot = reader.read(folder)
    first = replace.replace(folder, None, snapshot.data, sync_base.of(snapshot), CLIENT, NOW)
    known = sync_base.Base(first.sync_version, first.data, first.clock)
    task = _desktop_replaces(folder, "From the desktop")
    text = folder.read("sync-data.json")
    assert reader.read(folder).sync_version == known.sync_version == 1
    with pytest.raises(writer.Blocked, match="not imported"):
        replace.replace(folder, None, first.data, known, CLIENT, NOW)
    # Send Changes: no ops tell what changed, so nothing is sent over it.
    ds = Dataset(copy.deepcopy(first.data))
    tasks.update(ds, task, title="From the phone")
    with pytest.raises(writer.Blocked, match="was replaced") as found:
        writer.send(folder, None, ds.data, known.data, 1, CLIENT, NOW, known.clock)
    assert found.value.reasons == []
    assert folder.read("sync-data.json") == text


def test_a_replacement_with_ops_on_top_is_noticed_by_send(folder):
    snapshot = reader.read(folder)
    first = replace.replace(folder, None, snapshot.data, sync_base.of(snapshot), CLIENT, NOW)
    task = _desktop_replaces(folder, "From the desktop")
    payload = envelope.decode(folder.read("sync-data.json"))[0]
    payload["syncVersion"] = 3  # synced twice since; the base clock stays
    payload["vectorClock"]["desktop"] += 2
    (folder.path / "sync-data.json").write_text(envelope.encode(payload, "2"))
    ds = Dataset(copy.deepcopy(first.data))
    tasks.update(ds, task, title="From the phone")
    with pytest.raises(writer.Blocked, match="was replaced"):
        writer.send(folder, None, ds.data, first.data, 1, CLIENT, NOW, first.clock)


def test_a_base_without_the_folders_archive_is_not_enough(folder):
    """Bases saved before #130 have no clock, and the reader of then could
    miss the archive: replacing would delete it on the desktop."""
    snapshot = reader.read(folder)
    old = copy.deepcopy(snapshot.data)
    replace.check(folder, None, sync_base.Base(snapshot.sync_version, old))
    payload = envelope.decode(folder.read("sync-data.json"))[0]
    young = copy.deepcopy(payload["state"]["archiveYoung"])
    young["task"] = {"ids": ["long-ago"], "entities": {"long-ago": {"id": "long-ago"}}}
    payload["archiveYoung"] = young
    (folder.path / "sync-data.json").write_text(envelope.encode(payload, "2"))
    with pytest.raises(writer.Blocked, match="not imported"):
        replace.replace(folder, None, old, sync_base.Base(snapshot.sync_version, old), CLIENT, NOW)


def test_nothing_is_replaced_when_the_copy_fails(folder):
    snapshot = reader.read(folder)
    text = folder.read("sync-data.json")

    def full(_data):
        raise OSError("No space left on device")

    with pytest.raises(SyncError, match="No space left"):
        replace.replace(folder, None, snapshot.data, sync_base.of(snapshot), CLIENT, NOW, full)
    assert folder.read("sync-data.json") == text


def test_replace_needs_no_read_after_the_write(folder):
    """The connection may drop right after the folder was written."""
    snapshot = reader.read(folder)
    write, read = folder.write, folder.read

    def offline(_name):
        raise SyncError("offline")

    def last_write(name, text, version):
        write(name, text, version)
        folder.read = offline

    folder.write = last_write
    result = replace.replace(folder, None, snapshot.data, sync_base.of(snapshot), CLIENT, NOW)
    folder.read = read
    now = reader.read(folder)
    assert (now.data, now.clock) == (result.data, result.clock)


def test_the_running_timer_stays_on_this_device(folder):
    snapshot = reader.read(folder)
    ds = copy.deepcopy(snapshot.data)
    ds["task"].update(currentTaskId=ds["task"]["ids"][0], lastCurrentTaskId=ds["task"]["ids"][0])
    replace.replace(folder, None, ds, sync_base.of(snapshot), CLIENT, NOW)
    state = envelope.decode(folder.read("sync-data.json"))[0]["state"]["task"]
    assert state["currentTaskId"] is None and state["lastCurrentTaskId"] is None


def test_damaged_data_does_not_replace_the_folder(folder):
    snapshot = reader.read(folder)
    text = folder.read("sync-data.json")
    ds = copy.deepcopy(snapshot.data)
    next(iter(ds["project"]["entities"].values()))["taskIds"].append("missing")
    with pytest.raises(SyncError, match="would not accept"):
        replace.replace(folder, None, ds, sync_base.of(snapshot), CLIENT, NOW)
    assert folder.read("sync-data.json") == text


def test_an_edit_taken_back_is_no_unsent_change(folder):
    base = reader.read(folder).data
    ds = Dataset(copy.deepcopy(base))
    task = next(t for t in ds.tasks.values() if not t.get("isDone"))
    title = task["title"]
    tasks.update(ds, task["id"], title="Other")
    assert pending.count(base, ds.data) == 1
    tasks.update(ds, task["id"], title=title)
    ds.tasks[task["id"]]["modified"] = NOW
    assert pending.count(base, ds.data) == 0
    assert writer.local_changes(base, ds.data) == ([], [])


def test_replace_of_an_encrypted_folder_stays_encrypted(tmp_path):
    payload = envelope.decode((FIXTURES / "sync" / "sync-data.json").read_text())[0]
    (tmp_path / "sync-data.json").write_text(
        envelope.encode(payload, "2", compressed=True, encrypted=True, password="pw"))
    folder = LocalFolder(tmp_path)
    snapshot = reader.read(folder, "pw")
    _base, ds, new, _done = unsendable(snapshot)
    replace.replace(folder, "pw", ds.data, sync_base.of(snapshot), CLIENT, NOW)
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
    replace.replace(folder, None, ds.data, sync_base.of(snapshot), CLIENT, NOW)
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
        replace.replace(folder, None, ds.data, sync_base.of(snapshot), CLIENT, NOW)
    ops = envelope.decode(folder.read("sync-ops.json"))[0]
    assert ops["syncVersion"] == snapshot.sync_version  # the old commit point stays
    assert reader.read(folder).data == snapshot.data


def test_replace_through_git_sync_hands_over_on_day_planner(tmp_path, needs_git):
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
                        sync_base.of(snapshot), CLIENT, NOW)
        assert desktop.ref("main") == main
        assert git(desktop.origin, "rev-parse", "day-planner^") == main
        desktop.take_handoff()
        read = reader.read(LocalFolder(desktop.folder))
        assert read.sync_version == 1 and new in read.data["task"]["entities"]
    finally:
        server.shutdown()


def test_git_sync_stale_send_is_not_replaced_over(tmp_path, needs_git):
    """The desktop synced before it took the phone's send: main and the
    base have the same syncVersion, main's change is not imported."""
    from github_fake import serve
    from test_sync_github import Desktop, edit
    from pensum.sync.github import GitHub
    desktop = Desktop(tmp_path)
    server, api = serve(desktop.origin, token="test", repository="test/sync")
    try:
        snapshot = reader.read(GitHub("test/sync", "test", api=api))
        base, ds, _task = edit(snapshot)
        sent = writer.send(GitHub("test/sync", "test", api=api), None, ds.data, base,
                           snapshot.sync_version, CLIENT, NOW)
        sp = reader.read(LocalFolder(desktop.folder))
        sp_base, sp_ds, _task = edit(sp, "Changed on the desktop", which=2)
        writer.send(LocalFolder(desktop.folder), None, sp_ds.data, sp_base, sp.sync_version,
                    "SuperPr1", NOW + 5)
        desktop.push("Super Productivity sync (outside Git Sync)")
        assert reader.read(GitHub("test/sync", "test", api=api)).sync_version == sent.sync_version
        for clock in (sent.clock, None):  # None: a base saved before #130
            with pytest.raises(writer.Blocked, match="not imported"):
                replace.replace(GitHub("test/sync", "test", api=api), None, sent.data,
                                sync_base.Base(sent.sync_version, sent.data, clock), CLIENT, NOW)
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
    from journey_support import fresh, iterate, kept_page, window_with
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
    page = kept_page(window)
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
    from journey_support import fresh, iterate, kept_page, window_with
    folder = tmp_path / "sync"
    shutil.copytree(FIXTURES / "sync", folder)
    window = window_with(app, tmp_path, fresh())
    window.settings.sync_kind = "local"
    window.settings.sync_local_path = str(folder)
    window.show_sync()
    iterate()
    page = kept_page(window)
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


@pytest.fixture
def page(app, tmp_path):
    """The sync page after an import from a local folder (tmp_path/sync)."""
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        pytest.skip("needs a display")
    from journey_support import fresh, iterate, kept_page, window_with
    shutil.copytree(FIXTURES / "sync", tmp_path / "sync")
    window = window_with(app, tmp_path, fresh())
    window.settings.sync_kind = "local"
    window.settings.sync_local_path = str(tmp_path / "sync")
    window.show_sync()
    iterate()
    page = kept_page(window)
    page.read(wait=True)
    page.import_now()
    yield page
    window.close()
    iterate()


def test_edits_made_during_the_replacement_stay(page, tmp_path, monkeypatch):
    from pensum.ui import sync_replace
    window = page.window
    tasks.add_task(window.ds, "Before", Context.today())
    page.read(wait=True)
    write = replace.replace

    def slow(*args, **kwargs):
        assert not page.import_button.get_sensitive() and not page.read_button.get_sensitive()
        result = write(*args, **kwargs)
        tasks.add_task(window.ds, "Meanwhile", Context.today())
        return result

    monkeypatch.setattr(sync_replace.replace, "replace", slow)
    sync_replace.run(page, wait=True)
    assert not page.banner.get_revealed(), page.banner.get_title()
    titles = {t["title"] for t in window.ds.tasks.values()}
    assert {"Before", "Meanwhile"} <= titles
    sent = {t["title"] for t in reader.read(
        LocalFolder(tmp_path / "sync")).data["task"]["entities"].values()}
    assert "Before" in sent and "Meanwhile" not in sent
    assert page.status_row.get_title().endswith("not sent")
    # What was read before the replacement can't be imported over it.
    assert page.snapshot is None and not page.import_button.get_sensitive()
    assert not page.result.get_visible() and page.read_button.get_sensitive()


def test_replace_is_not_offered_when_the_folder_moved_on(page, tmp_path):
    window = page.window
    _desktop_replaces(LocalFolder(tmp_path / "sync"), "From the desktop")
    tasks.add_task(window.ds, "Added on the phone", Context.today())
    page.send(wait=True)
    assert page.replace_dialog.get_heading() == "Import the Sync Folder First"
    assert "new or deleted tasks" in page.replace_dialog.get_body()
    page.replace_dialog.close()


def test_status_and_import_tell_a_send_that_did_not_arrive(page):
    page._done(page.source_key, reader.read(page._source()[0]), stale=True)
    assert page.status_row.get_title() == "Last sent changes did not arrive"
    page._on_import()
    assert "did not reach Super Productivity and are lost" in page.import_dialog.get_body()
    page.import_dialog.close()
    page.import_now()
    assert page.status_row.get_title() == "All changes sent"


def test_a_new_folder_was_never_sent_to(page, tmp_path):
    page.settings.sync_sent_at = NOW
    shutil.copytree(FIXTURES / "sync", tmp_path / "other")
    page._done("local:other", reader.read(LocalFolder(tmp_path / "other")))
    assert page.status_row.get_title() == "Not imported yet"
    assert page.status_row.get_subtitle().endswith("sent never")

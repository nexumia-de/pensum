"""Sending Day Planner's task edits to a sync folder (#30,
pensum.sync.writer): what counts as sendable, the ops and the file
written, refusals, encryption, WebDAV's conditional PUT, and the sync
page's Send Changes. Super Productivity reading what Pensum wrote is
checked by tests/real_app (run_sync.sh, round 3)."""
import copy
import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from pensum.store import tasks, tracking, validate
from pensum.store.dataset import Dataset
from pensum.sync import crypto, envelope, reader, replay, writer
from pensum.sync.local import LocalFolder
from pensum.sync.webdav import Changed, WebDav

from conftest import FIXTURES

NOW = 1_795_400_000_000
CLIENT = "PensumT1"


@pytest.fixture
def folder(tmp_path):
    shutil.copy(FIXTURES / "sync" / "sync-data.json", tmp_path / "sync-data.json")
    return LocalFolder(tmp_path)


def edited(snapshot):
    """The base and a copy with a new title, an estimate and a task done."""
    base = copy.deepcopy(snapshot.data)
    ds = Dataset(copy.deepcopy(snapshot.data))
    first, second = [t for t in ds.tasks.values()
                     if not t.get("isDone") and not t.get("parentId")][:2]
    tasks.update(ds, first["id"], title="Renamed in Pensum")
    tasks.set_estimate(ds, first["id"], 3_600_000)
    tasks.set_done(ds, second["id"], True)
    return base, ds, first["id"], second["id"]


def test_encrypt_and_compress_round_trip():
    text = envelope.encode({"x": "ü"}, "2", compressed=True, encrypted=True, password="pw")
    assert text.startswith("pf_CE2__")
    assert envelope.decode(text, "pw")[0] == {"x": "ü"}
    with pytest.raises(crypto.WrongPassword):
        envelope.decode(text, "other")
    assert envelope.encode({"x": 1}, "2") == 'pf_2__{"x":1}'


def test_only_title_notes_done_and_estimate_are_sendable(folder):
    snapshot = reader.read(folder)
    base, ds, first, second = edited(snapshot)
    changes, blocked = writer.local_changes(base, ds.data)
    assert blocked == []
    assert dict(changes) == {first: {"title": "Renamed in Pensum", "timeEstimate": 3_600_000},
                             second: {"isDone": True,
                                      "doneOn": ds.tasks[second]["doneOn"]}}
    tracking.add_time(ds, first, 60_000)
    assert writer.local_changes(base, ds.data)[1]  # time tracked: not sendable yet
    added = Dataset(copy.deepcopy(base))
    from pensum.store.dataset import Context
    tasks.add_task(added, "New", Context.today())
    assert writer.local_changes(base, added.data)[1]


def test_send_writes_ops_after_the_folders_clock(folder):
    snapshot = reader.read(folder)
    base, ds, first, second = edited(snapshot)
    before = envelope.decode(folder.read("sync-data.json"))[0]
    sent = writer.send(folder, None, ds.data, base, snapshot.sync_version, CLIENT, NOW)
    assert (sent.count, sent.sync_version) == (2, before["syncVersion"] + 1)
    after = envelope.decode(folder.read("sync-data.json"))[0]
    assert after["syncVersion"] == before["syncVersion"] + 1
    assert after["clientId"] == CLIENT and after["lastModified"] == NOW
    ops = after["recentOps"][-2:]
    assert after["recentOps"][:-2] == before["recentOps"]
    for op in ops:
        assert (op["a"], op["o"], op["e"], op["c"], op["sv"], op["s"]) == (
            "HU", "UPD", "TASK", CLIENT, after["syncVersion"], before["schemaVersion"])
        assert op["ds"] == [op["d"]] and op["p"]["entityChanges"] == []
        assert op["id"][14] == "7"  # UUID version 7
        for client, count in before["vectorClock"].items():
            assert op["v"][client] == count  # after everything the folder had
    assert [op["v"][CLIENT] for op in ops] == [1, 2]
    assert after["vectorClock"] == ops[-1]["v"]
    # `state` is what Super Productivity's reducers make of the ops.
    assert after["state"] == replay.apply(before["state"], ops, NOW)
    read = reader.read(folder)
    assert read.data["task"]["entities"][first]["title"] == "Renamed in Pensum"
    assert read.data["task"]["entities"][second]["isDone"] is True
    assert validate.problems(read.data) == []
    assert sent.data == read.data


def test_nothing_to_send_writes_nothing(folder):
    snapshot = reader.read(folder)
    text = folder.read("sync-data.json")
    sent = writer.send(folder, None, snapshot.data, snapshot.data, snapshot.sync_version, CLIENT)
    assert sent.count == 0 and folder.read("sync-data.json") == text


def test_blocked_changes_write_nothing(folder):
    snapshot = reader.read(folder)
    base, ds, first, _second = edited(snapshot)
    tracking.add_time(ds, first, 60_000)
    text = folder.read("sync-data.json")
    with pytest.raises(writer.Blocked, match="Not sendable"):
        writer.send(folder, None, ds.data, base, snapshot.sync_version, CLIENT)
    assert folder.read("sync-data.json") == text


def _folder_op(folder, op, gone=None):
    """The desktop's op, written to the folder after Day Planner's base.
    The folder's tasks follow by replay, or, for `gone` given, by dropping
    those tasks as Super Productivity's reducer would."""
    payload = envelope.decode(folder.read("sync-data.json"))[0]
    payload["syncVersion"] += 1
    op = {"id": "x", "o": "UPD", "e": "TASK", "c": "B_other", "v": {"B_other": 99},
          "t": 1, "s": 4, "sv": payload["syncVersion"], **op}
    if gone is None:
        payload["state"] = replay.apply(payload["state"], [op], NOW)
    else:
        state = payload["state"]["task"]
        for task_id in gone:
            state["ids"].remove(task_id)
            del state["entities"][task_id]
    payload["recentOps"].append(op)
    (folder.path / "sync-data.json").write_text(envelope.encode(payload, "2"))
    return payload


def test_a_conflicting_edit_is_dropped_and_the_others_are_sent(folder):
    snapshot = reader.read(folder)
    base, ds, first, second = edited(snapshot)
    # The folder moved on since the base and changed the same task.
    payload = _folder_op(folder, {"a": "HU", "d": first, "ds": [first], "p": {
        "actionPayload": {"task": {"id": first, "changes": {"title": "Desktop"}}},
        "entityChanges": []}})
    sent = writer.send(folder, None, ds.data, base, snapshot.sync_version, CLIENT, NOW)
    assert sent.count == 1 and sent.sync_version == payload["syncVersion"] + 1
    assert [task_id for task_id, _c in sent.dropped] == [first]
    entities = reader.read(folder).data["task"]["entities"]
    assert entities[first]["title"] == "Desktop" and entities[second]["isDone"]
    assert sent.data["task"]["entities"][first]["title"] == "Desktop"
    # Undo puts the dropped edit back as a new local edit: sendable now.
    undone = writer.restore(sent.data, sent.dropped, NOW)
    assert undone["task"]["entities"][first]["title"] == "Renamed in Pensum"
    assert undone["task"]["entities"][first]["timeEstimate"] == 3_600_000
    assert validate.problems(undone) == []
    again = writer.send(folder, None, undone, sent.data, sent.sync_version, CLIENT, NOW)
    assert again.count == 1 and not again.dropped
    assert reader.read(folder).data["task"]["entities"][first]["title"] == "Renamed in Pensum"


def test_an_edit_of_a_task_deleted_on_the_desktop_does_not_block_the_others(folder):
    """#153: the desktop deleted a task the phone edited; the phone's
    other edits are still sent, the conflicting one is dropped."""
    snapshot = reader.read(folder)
    base, ds, first, second = edited(snapshot)
    task = copy.deepcopy(base["task"]["entities"][first])
    _folder_op(folder, {"a": "HD", "o": "DEL", "d": first, "ds": [first], "p": {
        "actionPayload": {"task": task}, "entityChanges": []}})
    sent = writer.send(folder, None, ds.data, base, snapshot.sync_version, CLIENT, NOW)
    assert sent.count == 1 and [task_id for task_id, _c in sent.dropped] == [first]
    entities = reader.read(folder).data["task"]["entities"]
    assert first not in entities and entities[second]["isDone"]
    assert validate.problems(sent.data) == []
    # Nothing to put back: the task is gone.
    assert writer.restore(sent.data, sent.dropped, NOW) == sent.data


def test_only_conflicting_edits_write_nothing_but_give_the_folder(folder):
    snapshot = reader.read(folder)
    base, ds, first, second = edited(snapshot)
    tasks.set_done(ds, second, False)  # only `first` is edited now
    _folder_op(folder, {"a": "HU", "d": first, "ds": [first], "p": {
        "actionPayload": {"task": {"id": first, "changes": {"title": "Desktop"}}},
        "entityChanges": []}})
    text = folder.read("sync-data.json")
    sent = writer.send(folder, None, ds.data, base, snapshot.sync_version, CLIENT, NOW)
    assert folder.read("sync-data.json") == text
    assert sent.count == 0 and [task_id for task_id, _c in sent.dropped] == [first]
    assert sent.sync_version == snapshot.sync_version + 1
    assert sent.data["task"]["entities"][first]["title"] == "Desktop"


def test_another_task_changed_in_the_folder_does_not_stop_a_send(folder):
    snapshot = reader.read(folder)
    base, ds, _first, _second = edited(snapshot)
    payload = _folder_op(folder, {"a": "HU", "d": "someone-else", "ds": ["someone-else"],
                                  "p": {"actionPayload": {"task": {
                                      "id": "someone-else", "changes": {}}},
                                      "entityChanges": []}}, gone=())
    sent = writer.send(folder, None, ds.data, base, snapshot.sync_version, CLIENT)
    assert sent.sync_version == payload["syncVersion"] + 1 and sent.count == 2
    assert not sent.dropped


def _with_subtask(folder):
    """Make the fixture's first two open tasks a parent and its subtask."""
    payload = envelope.decode(folder.read("sync-data.json"))[0]
    entities = payload["state"]["task"]["entities"]
    parent, child = [i for i, t in entities.items() if not t.get("isDone")][:2]
    entities[parent]["subTaskIds"] = [child]
    entities[child]["parentId"] = parent
    (folder.path / "sync-data.json").write_text(envelope.encode(payload, "2"))
    return parent, child


def _rename(snapshot, task_id):
    base = copy.deepcopy(snapshot.data)
    ds = Dataset(copy.deepcopy(snapshot.data))
    tasks.update(ds, task_id, title="Renamed in Pensum")
    return base, ds


def _dropped(folder, ds, base, snapshot):
    """Send Day Planner's single edit; the ids of the edits not sent (#153).
    With nothing else to send, the folder stays as it is."""
    text = folder.read("sync-data.json")
    sent = writer.send(folder, None, ds.data, base, snapshot.sync_version, CLIENT)
    assert sent.count == 0 and folder.read("sync-data.json") == text
    return [task_id for task_id, _c in sent.dropped]


def test_edit_of_task_in_project_deleted_by_desktop(folder):
    # #149: a project delete names the project; its tasks are in allTaskIds.
    snapshot = reader.read(folder)
    task = next(t for t in snapshot.data["task"]["entities"].values()
                if not t.get("parentId") and t.get("projectId"))
    base, ds = _rename(snapshot, task["id"])
    _folder_op(folder, {"a": "PD", "o": "DEL", "e": "PROJECT", "d": task["projectId"],
                        "ds": [task["projectId"]],
                        "p": {"actionPayload": {"projectId": task["projectId"],
                                                "allTaskIds": [task["id"]]}}},
               gone=[task["id"]])
    assert _dropped(folder, ds, base, snapshot) == [task["id"]]


@pytest.mark.parametrize("carried", [True, False])
def test_edit_of_subtask_whose_parent_the_desktop_deleted(folder, carried):
    # #149: deleteTask names the parent only; the subtasks are in its
    # payload, or (older ops) only in the base.
    parent, child = _with_subtask(folder)
    snapshot = reader.read(folder)
    base, ds = _rename(snapshot, child)
    task = {"id": parent} | ({"subTaskIds": [child]} if carried else {})
    _folder_op(folder, {"a": "HD", "o": "DEL", "e": "TASK", "d": parent, "ds": [parent],
                        "p": {"actionPayload": {"task": task}}}, gone=())
    assert _dropped(folder, ds, base, snapshot) == [child]


def test_edit_of_subtask_whose_parent_an_older_archive_op_moved(folder):
    # #149: moveToArchive in older logs names the top-level tasks only.
    parent, child = _with_subtask(folder)
    snapshot = reader.read(folder)
    base, ds = _rename(snapshot, child)
    _folder_op(folder, {"a": "HX", "o": "UPD", "e": "TASK", "d": parent, "ds": [parent],
                        "p": {"actionPayload": {"tasks": [{"id": parent}]}}}, gone=())
    assert _dropped(folder, ds, base, snapshot) == [child]


def test_edit_of_task_the_folder_no_longer_has(folder):
    # #149 backstop: whatever op removed it, an edit of a task that is gone
    # from the folder is dropped (#153).
    snapshot = reader.read(folder)
    task_id = next(iter(snapshot.data["task"]["entities"]))
    base, ds = _rename(snapshot, task_id)
    _folder_op(folder, {"a": "ZZ", "o": "UPD", "e": "UNKNOWN", "d": "z", "ds": ["z"],
                        "p": {}}, gone=[task_id])
    assert _dropped(folder, ds, base, snapshot) == [task_id]


def test_a_file_changed_after_reading_is_not_overwritten(folder):
    text, version = folder.read_versioned("sync-data.json")
    (folder.path / "sync-data.json").write_text(text + " ")
    with pytest.raises(Changed):
        folder.write("sync-data.json", text, version)


def test_encrypted_folder_stays_encrypted(tmp_path):
    shutil.copy(FIXTURES / "sync-encrypted" / "sync-data.json", tmp_path / "sync-data.json")
    folder = LocalFolder(tmp_path)
    snapshot = reader.read(folder, "test password")
    base, ds, first, _second = edited(snapshot)
    writer.send(folder, "test password", ds.data, base, snapshot.sync_version, CLIENT)
    assert folder.read("sync-data.json").startswith("pf_CE2__")
    read = reader.read(folder, "test password")
    assert read.data["task"]["entities"][first]["title"] == "Renamed in Pensum"


# --- WebDAV: PUT only on the ETag read -------------------------------------

class DavStub(BaseHTTPRequestHandler):
    files, etags, methods = {}, {}, []

    def do_GET(self):
        type(self).methods.append(("GET", None))
        body = self.files.get(self.path)
        if body is None:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("ETag", self.etags[self.path])
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_PUT(self):
        type(self).methods.append(("PUT", self.headers.get("If-Match")))
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if self.headers.get("If-Match") != self.etags.get(self.path):
            self.send_response(412)
            self.end_headers()
            return
        self.files[self.path] = body
        self.etags[self.path] = f'"{len(type(self).methods)}"'
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        pass


def test_webdav_puts_on_the_etag_it_read(folder):
    path = "/dav/super-productivity/sync-data.json"
    DavStub.files = {path: (folder.path / "sync-data.json").read_bytes()}
    DavStub.etags, DavStub.methods = {path: '"1"'}, []
    server = ThreadingHTTPServer(("127.0.0.1", 0), DavStub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        source = WebDav(f"http://127.0.0.1:{server.server_port}/dav/", "u", "p")
        snapshot = reader.read(source)
        base, ds, _first, _second = edited(snapshot)
        writer.send(source, None, ds.data, base, snapshot.sync_version, CLIENT)
        assert ("PUT", '"1"') in DavStub.methods
        text, version = source.read_versioned("sync-data.json")
        DavStub.etags[path] = '"changed"'
        with pytest.raises(Changed):
            source.write("sync-data.json", text, version)
    finally:
        server.shutdown()


# --- the sync page --------------------------------------------------------

def test_sync_page_sends_changes(app, tmp_path):
    """Import once, edit a task, Send Changes: the folder has the edit,
    Day Planner shows the folder's data, the base follows."""
    import os
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        pytest.skip("needs a display")
    from journey_support import fresh, iterate, window_with
    from pensum.sync import base
    folder = tmp_path / "sync"
    shutil.copytree(FIXTURES / "sync", folder)
    window = window_with(app, tmp_path, fresh())
    window.settings.sync_kind = "local"
    window.settings.sync_local_path = str(folder)
    window.show_sync()
    iterate()
    page = window.nav.get_visible_page()
    page.send(wait=True)  # nothing imported yet
    assert page.banner.get_revealed() and "import it once" in page.banner.get_title()
    page.read(wait=True)
    page.import_now()
    version = page.settings.sync_seen_version
    assert base.load(window.files, page.source_key)[0] == version
    task = next(t for t in window.ds.tasks.values() if not t.get("isDone"))
    tasks.update(window.ds, task["id"], title="Sent from the page")
    page.send(wait=True)
    iterate()
    read = reader.read(LocalFolder(folder))
    assert read.sync_version == version + 1
    assert read.data["task"]["entities"][task["id"]]["title"] == "Sent from the page"
    assert base.load(window.files, page.source_key)[0] == version + 1
    assert validate.problems(window.ds.data) == []
    window.close()
    iterate()


def test_sync_page_sends_the_other_edits_when_one_conflicts(app, tmp_path):
    """#153: the desktop deleted one task and the phone edited it and
    another: the other edit is sent, the toast says one was not, and the
    send leaves nothing that blocks the next one."""
    import os
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        pytest.skip("needs a display")
    from journey_support import fresh, iterate, window_with
    from pensum.sync import base
    folder = tmp_path / "sync"
    shutil.copytree(FIXTURES / "sync", folder)
    window = window_with(app, tmp_path, fresh())
    window.settings.sync_kind = "local"
    window.settings.sync_local_path = str(folder)
    window.show_sync()
    iterate()
    page = window.nav.get_visible_page()
    page.read(wait=True)
    page.import_now()
    version = page.settings.sync_seen_version
    gone, kept = [t["id"] for t in window.ds.tasks.values()
                  if not t.get("isDone") and not t.get("parentId")][:2]
    deleted = copy.deepcopy(window.ds.tasks[gone])
    tasks.update(window.ds, gone, title="Edited on the phone")
    tasks.update(window.ds, kept, title="Sent from the page")
    _folder_op(LocalFolder(folder), {"a": "HD", "o": "DEL", "d": gone, "ds": [gone], "p": {
        "actionPayload": {"task": deleted}, "entityChanges": []}})
    toasts = []
    window.toast = lambda message, button=None: toasts.append((message, button))
    page.send(wait=True)
    iterate()
    assert not page.banner.get_revealed()
    read = reader.read(LocalFolder(folder))
    assert read.sync_version == version + 2
    assert read.data["task"]["entities"][kept]["title"] == "Sent from the page"
    assert gone not in window.ds.tasks and gone not in read.data["task"]["entities"]
    assert toasts == [("1 conflict not sent", None)]
    assert base.load(window.files, page.source_key)[0] == version + 2
    assert validate.problems(window.ds.data) == []
    # A task changed on both sides: Undo puts the phone's edit back.
    tasks.update(window.ds, kept, title="Phone again")
    _folder_op(LocalFolder(folder), {"a": "HU", "d": kept, "ds": [kept], "p": {
        "actionPayload": {"task": {"id": kept, "changes": {"title": "Desktop"}}},
        "entityChanges": []}})
    toasts.clear()
    page.send(wait=True)
    iterate()
    (message, (label, undo)), = toasts
    assert message == "1 conflict not sent" and label == "Undo"
    assert window.ds.tasks[kept]["title"] == "Desktop"
    undo()
    assert window.ds.tasks[kept]["title"] == "Phone again"
    assert validate.problems(window.ds.data) == []
    window.close()
    iterate()


def test_split_folder_gets_its_ops_file_only(tmp_path):
    """v3 (#31): the ops go to sync-ops.json, the snapshot stays."""
    import json
    snapshot_payload = envelope.decode((FIXTURES / "sync" / "sync-data.json").read_text())[0]
    ref = {"syncVersion": snapshot_payload["syncVersion"],
           "vectorClock": snapshot_payload["vectorClock"], "file": "sync-state__3__abc.json"}
    ops_file = {key: value for key, value in snapshot_payload.items() if key != "state"}
    ops_file.update(version=3, snapshotRef=ref)
    state_file = {**{k: v for k, v in snapshot_payload.items() if k != "recentOps"},
                  "version": 3}
    (tmp_path / "sync-ops.json").write_text("pf_3__" + json.dumps(ops_file))
    (tmp_path / ref["file"]).write_text("pf_3__" + json.dumps(state_file))
    (tmp_path / "sync-data.json").write_text('pf_2__{"version": 3, "format": "split"}')
    folder = LocalFolder(tmp_path)
    snapshot = reader.read(folder)
    assert snapshot.format == "v3"
    base, ds, first, _second = edited(snapshot)
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir() if p.name != "sync-ops.json"}
    sent = writer.send(folder, None, ds.data, base, snapshot.sync_version, CLIENT)
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()
            if p.name != "sync-ops.json"} == before
    after = envelope.decode(folder.read("sync-ops.json"))[0]
    assert after["snapshotRef"] == ref and "state" not in after
    assert after["syncVersion"] == sent.sync_version == snapshot.sync_version + 1
    read = reader.read(folder)
    assert read.format == "v3"
    assert read.data["task"]["entities"][first]["title"] == "Renamed in Pensum"
    assert validate.problems(read.data) == []

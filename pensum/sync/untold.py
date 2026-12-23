"""Conflicts of a send that was answered without a window (#188): the edits
not sent are gone from the data, and Day Planner may end before anybody
could be told. They wait next to the data file as `sync-untold.json` until
the next window says so, with its Undo (pensum.ui.sync_send). No GTK."""
import json
import logging
import os

log = logging.getLogger("pensum.sync")
NAME = "sync-untold.json"


def add(files, dropped):
    """`dropped`: [(task id, {field: value})], as writer.Sent has it."""
    path = files.directory / NAME
    temporary = path.with_name(NAME + ".tmp")
    try:
        temporary.write_text(json.dumps(_load(path) + list(dropped), ensure_ascii=False),
                             encoding="utf-8")
        os.replace(temporary, path)
    except OSError as error:
        log.warning("conflicts not kept for the next window: %s", error)


def take(files):
    """What waits, once; empty when nothing does."""
    path = files.directory / NAME
    found = _load(path)
    try:
        path.unlink(missing_ok=True)
    except OSError as error:
        log.warning("told conflicts not removed: %s", error)
    return found


def _load(path):
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
        return [(str(task_id), dict(change)) for task_id, change in found]
    except (OSError, ValueError, TypeError):
        return []

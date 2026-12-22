"""The dataset as it was read from a sync folder into Day Planner, the
base that Day Planner's own edits are measured against when it sends
them (#30, pensum.sync.writer). Kept next to the data file as
`sync-base.json` with the folder's key, syncVersion and vector clock; a
base of another folder does not count. The clock tells two states with
the same syncVersion apart: every full-state replacement starts again
at 1 (#130). Bases saved before #130 have none. No GTK."""
import json
import os
from typing import NamedTuple

NAME = "sync-base.json"


class Base(NamedTuple):
    sync_version: int
    data: dict
    clock: dict | None = None  # the folder's vector clock at sync_version

    def is_at(self, clock):
        """Whether the folder at `clock` is this base (unknown: no)."""
        return self.clock is not None and self.clock == (clock or {})


def of(snapshot):
    """The base an import of a pensum.sync.reader.Snapshot leaves."""
    return Base(snapshot.sync_version, snapshot.data, snapshot.clock)


def _path(files):
    return files.directory / NAME


def save(files, key, sync_version, data, clock=None):
    path = _path(files)
    temporary = path.with_name(NAME + ".tmp")
    temporary.write_text(json.dumps({"source": key, "syncVersion": sync_version,
                                     "vectorClock": clock,
                                     "data": data}, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


def load(files, key):
    """The Base for this folder, or None."""
    try:
        found = json.loads(_path(files).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(found, dict) or found.get("source") != key:
        return None
    return Base(int(found.get("syncVersion") or 0), found.get("data"), found.get("vectorClock"))

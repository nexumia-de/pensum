"""What changed in a sync folder since Pensum last read it, from the
operations in `recentOps` (compact ops: `o` op type, `e` entity type,
`d`/`ds` entity ids, `sv` the syncVersion an op arrived in;
compact-operation.types.ts in Super Productivity 20.0.0)."""
from collections import Counter
from dataclasses import dataclass, field


@dataclass
class Changes:
    count: int = 0
    # False when the file no longer holds every op since that version.
    complete: bool = True
    by_entity: Counter = field(default_factory=Counter)
    task_ids: set = field(default_factory=set)


def since(snapshot, sync_version):
    """The operations that arrived after `sync_version`."""
    changes = Changes()
    if sync_version is None or sync_version >= snapshot.sync_version:
        return changes
    oldest = snapshot.oldest_op_sync_version
    if oldest is not None and oldest > sync_version + 1:
        changes.complete = False
    for op in snapshot.ops:
        if (op.get("sv") or 0) <= sync_version:
            continue
        changes.count += 1
        entity = op.get("e") or "?"
        changes.by_entity[entity] += 1
        changes.task_ids |= task_ids(op)
    return changes


def task_ids(op, base_tasks=None):
    """Ids of the tasks one op changes or removes (#149). An op names only
    the entities it is about: deleting a project names the project (its
    tasks are in the payload's `allTaskIds`), deleting a task names the
    parent (its subtasks go too; the payload carries them), and
    `moveToArchive` in older logs names only the top-level tasks. The
    subtasks of a removed task also come from `base_tasks` (task
    entities by id), for ops that carry ids only."""
    entity, fields = op.get("e"), _fields(op)
    named = list(op.get("ds") or ([op["d"]] if op.get("d") else []))
    if entity == "PROJECT":
        if op.get("o") != "DEL":
            return set()
        removed = _list(fields.get("allTaskIds"))
        removed += [i for i, t in (base_tasks or {}).items()
                    if isinstance(t, dict) and t.get("projectId") in named]
        found = []
    elif entity == "TASK":
        carried = [fields.get("task")] + _list(fields.get("tasks"))
        if op.get("o") != "DEL" and not _list(fields.get("tasks")):
            return {i for i in named if isinstance(i, str)}
        removed = named + [t.get("id") for t in carried if isinstance(t, dict)]
        for task in carried:
            if isinstance(task, dict):
                removed += _list(task.get("subTaskIds"))
                removed += [s.get("id") for s in _list(task.get("subTasks"))
                            if isinstance(s, dict)]
        found = named
    else:
        return set()
    for task_id in list(removed):
        base = (base_tasks or {}).get(task_id)
        if isinstance(base, dict):
            removed += _list(base.get("subTaskIds"))
    return {i for i in found + removed if isinstance(i, str)}


def _fields(op):
    payload = op.get("p")
    fields = payload.get("actionPayload", payload) if isinstance(payload, dict) else None
    return fields if isinstance(fields, dict) else {}


def _list(value):
    return value if isinstance(value, list) else []

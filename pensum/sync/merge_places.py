"""Where a list is in the menu's folders and a task in the sections, after
pensum.sync.merge merged both entry by entry: moved on one side and put
back or moved on the other, it would be in two places (#162). No GTK."""
from pensum.store import menu_tree
from pensum.store.defaults import TODAY_ID


def _places(data):
    """(group, place, entries) of every menu folder and section: an entry
    has one place in its group (a menu tree, the sections of a list)."""
    def walk(group, place, nodes):
        yield group, place, nodes
        for node in nodes:
            if node.get("k") == "f":
                yield from walk(group, node.get("id"), node.get("children") or [])

    for kind, (name, _letter) in menu_tree.TREES.items():
        yield from walk(kind, None, data.get("menuTree", {}).get(name) or [])
    for section in data["section"]["entities"].values():
        yield ((section.get("contextType"), section.get("contextId")), section["id"],
               section.get("taskIds") or [])


def _item(entry):
    """The id of a list or task in a place; None for a folder."""
    if isinstance(entry, dict):
        return entry.get("id") if entry.get("k") != "f" else None
    return entry


def placed(data):
    """{(group, item): [its places]}"""
    found = {}
    for group, place, entries in _places(data):
        for entry in entries:
            if _item(entry) is not None:
                found.setdefault((group, _item(entry)), []).append(place)
    return found


def keep(merged, start, live, present):
    """A list or task moved on both sides is only where `live` has it, and
    nowhere once the list was deleted or the task left Today. What
    `present` already had wrong stays."""
    found, mine, known = placed(merged), placed(live), placed(present)
    left_today = _today(start) - _today(merged)

    def stays(group, place, item):
        places, had = found[group, item], known.get((group, item), ())
        if place not in had and (
                group in menu_tree.TREES and item not in merged[group]["entities"]
                or group == ("TAG", TODAY_ID) and item in left_today):
            return False
        if len(places) == 1 or len(had) > 1:
            return True
        wanted = next((p for p in mine.get((group, item), ()) if p in places), places[0])
        return place == wanted

    for group, place, entries in list(_places(merged)):
        entries[:] = [e for e in entries if _item(e) is None or stays(group, place, _item(e))]


def _today(data):
    return set((data["tag"]["entities"].get(TODAY_ID) or {}).get("taskIds") or ())

"""Work that belongs to the start of a logical day: once at start, after
an import and whenever the day changes (checked every minute), the due
repeat instances are created, as Super Productivity does on day change
(task-due.effects, createRepeatableTasksAndAddDueToday$), or open ones
moved with the preference "Move Open Task" (#125)."""
import logging

from gi.repository import GLib

from pensum.store.repeat import instances

log = logging.getLogger(__name__)
CHECK_SECONDS = 60


class DayWatch:
    def __init__(self, ds_getter, changed, move_open=lambda: False):
        self._ds = ds_getter
        self._changed = changed
        self._move_open = move_open
        self._day = None
        self._source = GLib.timeout_add_seconds(CHECK_SECONDS, self._check)

    def stop(self):
        """The window is closed: its dataset is no longer the current one."""
        if self._source is not None:
            GLib.source_remove(self._source)
            self._source = None

    def start_day(self):
        """Create today's instances now; True when something changed."""
        ds = self._ds()
        self._day = ds.today()
        created = instances.create_due(ds, move_open=self._move_open())
        if created:
            log.info("created or moved %d repeat instances", len(created))
        return bool(created)

    def _check(self):
        if self._ds().today() != self._day:
            self.start_day()
            self._changed()
        return GLib.SOURCE_CONTINUE

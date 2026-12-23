"""Writing to the sync folder goes on when the last window closes (#188,
docs/closed-pages.md): the application ends only once the answer was
stored, or the next send would start from an old base. Quit waits for it
too, without a window. A request that gets no answer ends by its own
timeout (pensum.sync.webdav, pensum.sync.github); LIMIT_SECONDS is for a
folder that hangs in another way, so that Day Planner does not run on
unseen for ever."""
import logging
import threading

from gi.repository import GLib

log = logging.getLogger(__name__)
LIMIT_SECONDS = 300


class UnderWay:
    def __init__(self, app):
        self._app = app
        self._held = set()      # one source id of the limit per hold
        self._quitting = False

    def run(self, work, done):
        """`done(work())`: `work` in a thread, `done` back in the main loop;
        the application lives until then, whatever fails."""
        release = self._hold()

        def answer(result):
            try:
                done(result)
            finally:
                release()
            return GLib.SOURCE_REMOVE

        def in_thread():
            try:
                result = work()
            except Exception:
                # First the log: the application may end with the release.
                log.exception("writing to the sync folder failed")
                GLib.idle_add(release)
                return
            GLib.idle_add(answer, result)
        threading.Thread(target=in_thread, daemon=True).start()

    def quit(self):
        """Quit now, or without a window as soon as nothing is under way."""
        if not self._held:
            self._app.quit()
            return
        self._quitting = True
        if window := self._app.reminders.window():
            window.close_now()

    def stay(self):
        """The user opened Day Planner again: a quit does not count any more."""
        self._quitting = False

    def _hold(self):
        """Keep the application alive; returns what ends that, once."""
        self._app.hold()

        def too_long():
            log.warning("no answer from the sync folder after %d s", LIMIT_SECONDS)
            self._release(limit)
            return GLib.SOURCE_REMOVE
        limit = GLib.timeout_add_seconds(LIMIT_SECONDS, too_long)
        self._held.add(limit)

        def release():
            if limit in self._held:
                GLib.source_remove(limit)
                self._release(limit)
            return GLib.SOURCE_REMOVE
        return release

    def _release(self, limit):
        self._held.discard(limit)
        self._app.release()
        if self._quitting and not self._held:
            self._app.quit()

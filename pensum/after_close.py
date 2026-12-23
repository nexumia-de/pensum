"""Where an answer belongs that comes after its window was closed (#186,
docs/closed-pages.md): Day Planner may run on without a window, for its
reminders, and a send to the sync folder or a file chooser may still be
under way. The closed window's data is no longer the current one: another
window may be open by then, or the reminder watcher has changed the file."""
import logging

log = logging.getLogger(__name__)


def holder(app, files, settings_store):
    """The open window, or the stored data while none is open."""
    return app.reminders.window() or Stored(app, files, settings_store)


class Stored:
    """The data on the disk, used like a window by a late answer: every
    change is saved at once, and nobody is there to see a toast."""

    def __init__(self, app, files, settings_store):
        self._app = app
        self.files = files
        self.ds = files.load()
        self.settings_store = settings_store
        self.settings = settings_store.load()

    def changed(self):
        try:
            self.files.save(self.ds)
        except OSError as error:
            log.warning("saving without a window failed: %s", error)
        self._app.reminders.check()

    def flush(self):
        """Nothing waits to be saved."""

    def save_settings(self):
        self.settings_store.save(self.settings)

    def folder_taken(self, start, folder):
        """No Undo is waiting (pensum.ui.undo)."""

    def tell_later(self, show):
        """`show(window)` once the next window is open: for what the user
        has to know and can still take back."""
        self._app.untold.append(show)

    def toast(self, message, button=None):
        """Nobody sees it."""

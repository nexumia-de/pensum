"""The Undo of a change made at once (delete, archive): takes back only
that change and keeps what a sync or the user changed since (#162,
pensum.sync.merge.take_back). While its toast is there, the data from
before and right after the change follows what Send Changes brings in."""
import copy

from gi.repository import Adw, GLib

from pensum.i18n import _
from pensum.sync import merge


class Undos:
    def __init__(self, window):
        self.window = window
        self._open = {}  # toast: (the data before its change, right after it)

    def make(self, message, change):
        """Make a change now and show a toast with Undo."""
        window = self.window
        window.timer.book()
        before = copy.deepcopy(window.ds.data)
        change()
        after = copy.deepcopy(window.ds.data)
        window.changed()
        toast = Adw.Toast(title=GLib.markup_escape_text(message), button_label=_("Undo"),
                          priority=Adw.ToastPriority.HIGH)
        self._open[toast] = before, after
        toast.connect("button-clicked", self._undo)
        toast.connect("dismissed", lambda t: self._open.pop(t, None))
        window.toasts.add_toast(toast)
        return toast

    def _undo(self, toast):
        change = self._open.pop(toast, None)
        if change is None:
            return
        data = self.window.ds.data
        found = merge.take_back(*change, data)
        data.clear()
        data.update(found)
        self.window.timer.resume()
        self.window.changed()

    def folder_taken(self, start, folder):
        """Send Changes put the folder's data below the edits made since
        `start`: the same for both copies, so that Undo brings a deleted
        task back as the folder has it now."""
        for toast, copies in self._open.items():
            self._open[toast] = tuple(merge.onto_folder(start, folder, data)[0]
                                      for data in copies)

    def forget(self):
        """An import replaced everything, the changes too: nothing left to
        undo (the backup made before it has the old data)."""
        for toast in list(self._open):
            self._open.pop(toast, None)
            toast.dismiss()

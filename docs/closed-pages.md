---
type: Concept
title: Closed pages and windows are freed
description: How Day Planner lets go of closed pages, dialogs, windows and replaced task rows with the toolkit's closing.Closer, what a new page has to observe, what keeps the sync page until its answer came, and where an answer goes that comes after the window was closed.
tags: [memory, navigation, gtk, pygobject]
resource: ../pensum/window.py
generated: { by: claude-code, at: 2026-12-23T22:30:00Z }
sources:
  - id: pensum-176
    resource: https://github.com/nexumia-de/pensum/issues/176
    title: Pensum, free closed pages and dialogs
  - id: pensum-186
    resource: https://github.com/nexumia-de/pensum/issues/186
    title: Pensum, a closed window stays in memory while the app runs on
  - id: pensum-188
    resource: https://github.com/nexumia-de/pensum/issues/188
    title: Pensum, closing the window during a send ends the app
  - id: pensum-190
    resource: https://github.com/nexumia-de/pensum/issues/190
    title: Pensum, closing a phone-sized window can crash the app
  - id: pensum-214
    resource: https://github.com/nexumia-de/pensum/issues/214
    title: "Pensum, weakref.ref on a widget may be dead while the widget is shown"
---

# How they go

Why closed pages stayed in memory until the app quit, and how
`phosh_toolkit.closing` frees them, is in phosh-toolkit's
[closed pages](../../phosh-toolkit/docs/closed-pages.md). Here:

* The window builds one `closing.Closer("pensum")` (`window.closer`) and
  follows its navigation view and dialogs. `nav.replace()` goes through
  `window.closer.replace()` (Keep This Journey).
* **Widgets whose own children, controllers or actions call them** connect
  those with `widgets.weakly()` or, where the signal's arguments are not
  wanted, `pensum.ui.handlers.calls(method, *args)`: the task row and its
  drag handles, the notes, the attachments, a list's section, the Valley's
  picture, the planner's and the journey page's actions, the sidebar, the
  add field, the strip and the invitation on Today, the pinned notes. The rows and
  sections of a list go the same way each time a change builds them anew.
* **The task row's menu** is on the row only while it is open: GTK crashes
  when a row is freed with a popover still on it.
* **The game view's listeners** (`pensum.ui.journey.base.listen`) hold
  their page weakly and remove themselves once it is closed.

# Closed windows

Day Planner runs on without a window for its reminders, so each window
closed is freed too (`closer.free_window()`).[^pensum-186] What held it
besides the widgets above: the day's timer, the application's
`break_watch`, the journeys' listeners, and the actions of the window and
the list. The list or the Valley, whichever is not shown at the moment, is
not in the window; `Window._on_close` hands it to the closer.

**The split view goes a moment later than the rest.** On the phone,
libadwaita still writes into it after a switch between the lists and a
list; freed before that, the app could crash later, anywhere. The closer
holds it that long since toolkit `v0.26.2`
([why](../../phosh-toolkit/docs/closed-pages.md)); nothing to do
here.[^pensum-190]

**On closing** the window records a pause of the bound rule that no
evaluation has seen yet (`JourneyModel.stop`), takes the notes typed last,
books the time and saves. From then on `window.closed` is true and an
evaluation still running is dropped.

**Its data is not the current one any more**: the reminder watcher works on
the file, and another window may be open. An answer that may come after the
close (a send, a replacement, a file chooser) therefore writes to
`window.holder()`: the window itself while it is open, else the one opened
since, else the file (`pensum/after_close.py`). What only a user could go
on with is dropped: what a read of the folder found, a blocked send's
question, an import. An edit that was not sent because of a conflict is
gone from the data, so the next window says it, with the Undo; until then
it waits in `sync-untold.json` next to the data file
(`pensum/sync/untold.py`), also when the app ends before.
`Window.changed()` still saves what a click right before closing had to do,
until the watcher takes over a moment later.
**Take a Break** in a notification that outlived its window stops the
stored task.

**The app waits for a write to the sync folder** (`pensum/under_way.py`):[^pensum-188]
Send Changes and Replace Sync Folder run through `app.under_way.run()`,
which holds the application until the answer was stored, whatever fails.
Without it an app that no reminder keeps ended with its window; the
folder had the changes and the next send started from an old base. **Quit**
closes the window at once and ends the app after the answer; opening Day
Planner again before that takes the quit back. A request without an answer
ends by its own timeout (30 s); a folder that hangs in another way is given
up after 5 minutes. Reading the folder is not waited for, it changes
nothing.

# For a new page

* A late answer (a thread, a timer, an idle callback) asks
  `closing.closed(self)` before it touches the page.
* A handler of an event controller, a gesture or a menu's action must not
  hold the page or its own widget, nor may a handler inside a part the
  page keeps as a plain object (`TaskPart`, `BuildPart`): Python's
  collector does not see those cycles.
* Never watch a widget with Python's `weakref.ref(widget)`; use
  `widget.weak_ref()` or `weakly()`. The GNOME 51 runtime's PyGObject drops
  a widget's Python object as soon as no Python code refers to it, and the
  reference is dead while the widget is still shown. The drag handlers and
  `listen()` did that until #214 and worked only because something else
  held each row and page (`page.rows`, a button's lambda).[^pensum-214]
* An answer that writes data or settings takes `window.holder()`, not the
  window. If losing the answer would do harm, the work goes through
  `app.under_way.run()`.
* Add the page to `tests/test_closed_pages_ui.py`.

# The sync page waits

`SyncPage.waiting` is true while the folder is read or written to and
while a dialog that acts on the page is open; the page is kept until then.
A send that is answered after the user went back still has to take the
folder's data and keep the new base ([sync files](super-productivity-sync.md)),
and Replace and Import read the form. Found repositories are dropped once
the page is gone.

# Tests

They run on Ubuntu and, in CI, inside the built app
([tests in the shipped runtime](dev-environment.md#tests-in-the-shipped-runtime)).

`tests/test_closed_pages_ui.py` opens and closes every page and dialog
class twice and finds no weak reference (`widget.weak_ref()`, see above) to
it or to a part with Python data alive; the dataset is the same before and
after, so taking a page apart writes nothing. It also covers a page closed while it opens, notes
typed right before going back, a send answered late, the row menu that
moves its own row, and rows replaced while their menu is open.[^pensum-176]

A test that goes on with a page after an import takes it from
`journey_support.kept_page()`: the import leads back to the start, and the
page would lose its content.

`tests/test_closed_windows_ui.py` opens and closes the application's window
twice in ten uses (lists, Valley, pages, phone width, a running focus
session, an Undo) and finds nothing left; the answers above come late, with
no window and with another one.[^pensum-186] A phone-sized window closed
right after a switch between the lists and a list checks only the order,
libadwaita's callback before the split view is freed; the write into freed
memory itself would show only in valgrind.[^pensum-190]

`tests/test_widget_references_ui.py` takes away what holds a shown row,
section or page and then drags it or changes the game view; with
`weakref.ref()` it fails in the runtime and passes on Ubuntu. It emits the
drag's signals, no pointer moves.[^pensum-214]

`tests/test_send_while_closing_ui.py` runs the application in a process of
its own (`tests/closing_app.py`), closes or quits it during a slow send or
replacement of a local folder and reads the disk after it ended.[^pensum-188]

Memory of the process from the 5th to the 30th time, demo data, Ubuntu
24.04, one run each, all in one process one after another:

| What | Before | After |
|---|---|---|
| A task's page opened and closed | 260 → 330 MB | 248 → 254 MB |
| A place's page opened and closed | 338 → 352 MB | 255 → 260 MB |
| Today built anew after a change | 355 → 362 MB | 262 → 262 MB |
| The window opened and closed (#186, measured apart) | 263 → 361 MB | 248 → 251 MB |

Not shown: the sync page's Replace and Choose the Repository dialogs (plain
dialogs as the tested ones), the memory on the phone, the file choosers of the
portal, a send to a real server while the app closes, and whether the phone
lets the app finish it in the background.

[^pensum-176]: nexumia-de/pensum#176.
[^pensum-186]: nexumia-de/pensum#186.
[^pensum-188]: nexumia-de/pensum#188.
[^pensum-190]: nexumia-de/pensum#190 and nexumia-de/phosh-toolkit#256.
[^pensum-214]: nexumia-de/pensum#214, found in nexumia-de/nauta#247.

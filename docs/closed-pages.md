---
type: Concept
title: Closed pages are freed
description: How Day Planner lets go of closed pages, dialogs and replaced task rows with the toolkit's closing.Closer, what a new page has to observe, and what keeps the sync page until its answer came.
tags: [memory, navigation, gtk, pygobject]
resource: ../pensum/window.py
generated: { by: claude-code, at: 2026-12-23T15:45:00Z }
sources:
  - id: pensum-176
    resource: https://github.com/nexumia-de/pensum/issues/176
    title: Pensum, free closed pages and dialogs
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
  picture, the planner's and the journey page's actions. The rows and
  sections of a list go the same way each time a change builds them anew.
* **The task row's menu** is on the row only while it is open: GTK crashes
  when a row is freed with a popover still on it.
* **The game view's listeners** (`pensum.ui.journey.base.listen`) hold
  their page weakly and remove themselves once it is closed.

# For a new page

* A late answer (a thread, a timer, an idle callback) asks
  `closing.closed(self)` before it touches the page.
* A handler of an event controller, a gesture or a menu's action must not
  hold the page or its own widget, nor may a handler inside a part the
  page keeps as a plain object (`TaskPart`, `BuildPart`): Python's
  collector does not see those cycles.
* Add the page to `tests/test_closed_pages_ui.py`.

# The sync page waits

`SyncPage.waiting` is true while the folder is read or written to and
while a dialog that acts on the page is open; the page is kept until then.
A send that is answered after the user went back still has to take the
folder's data and keep the new base ([sync files](super-productivity-sync.md)),
and Replace and Import read the form. Found repositories are dropped once
the page is gone.

# Tests

`tests/test_closed_pages_ui.py` opens and closes every page and dialog
class twice and finds no weak reference to it or to a part with Python
data alive; the dataset is the same before and after, so taking a page
apart writes nothing. It also covers a page closed while it opens, notes
typed right before going back, a send answered late, the row menu that
moves its own row, and rows replaced while their menu is open.[^pensum-176]

A test that goes on with a page after an import takes it from
`journey_support.kept_page()`: the import leads back to the start, and the
page would lose its content.

Memory of the process from the 5th to the 30th time, demo data, Ubuntu
24.04, one run each, all in one process one after another:

| What | Before | After |
|---|---|---|
| A task's page opened and closed | 260 → 330 MB | 248 → 254 MB |
| A place's page opened and closed | 338 → 352 MB | 255 → 260 MB |
| Today built anew after a change | 355 → 362 MB | 262 → 262 MB |

Not shown: the sync page's Replace and Choose the Repository dialogs (plain
dialogs as the tested ones), the memory on the phone, the GTK of the GNOME runtime (the
tests ran with GTK 4.14.5 and libadwaita 1.5.0), the file choosers of the
portal.

[^pensum-176]: nexumia-de/pensum#176.

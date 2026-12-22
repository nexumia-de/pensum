---
type: Concept
title: Visual design
description: Stock libadwaita with Pensum's indigo accent, the screens at 360 px and on the desktop.
tags: [design, accent, adaptive, libadwaita]
resource: ../pensum/style.css
generated: { by: claude-code/2.1.318, at: 2026-12-17T12:00:00Z }
---

Pensum follows the toolkit's [visual design](../../phosh-toolkit/docs/design.md)
and [adaptive UI](../../phosh-toolkit/docs/adaptive-libadwaita.md) rules.

# Accent

Indigo `#5b4fc7` with white text (contrast 6.2:1), set only through
`--accent-bg-color`/`--accent-fg-color` in `style.css` (plus
`@define-color` for libadwaita 1.5 hosts)
([one accent per app](../../phosh-toolkit/docs/decisions/app-accent-colours.md)).
Light and dark follow the system; Preferences → Appearance → Style
offers Follow System / Light / Dark. Drawings (the journey's day marks,
QuestArc's pictures) take the accent from a widget with the style class
`.accent` (`drawing.accent()`), never from
`Adw.StyleManager.get_accent_color_rgba()`, which since libadwaita 1.6
is the system's accent, not the app's (#52). Metainfo branding colours:
`#cdc8f2` (light), `#2e2666` (dark).

# Screens

Frequent actions sit in bottom bars, within thumb reach; header bars
keep the title, back and the menu ([adaptive rule 10](../../phosh-toolkit/docs/adaptive-libadwaita.md)).

- **Lists** (on the phone the first page, on wide windows the sidebar):
  Today, the projects and the tags with their open task counts; main
  menu (import, export, archived projects, preferences, about) in the
  header; Search and Add List in a bottom bar.
- **List**: overdue, open and done tasks, backlog; the add field with
  its button in a bottom bar (new tasks go to the top, as in Super
  Productivity). Each row: check button, title, a subtitle with time,
  estimate, deadline, planned day and project, and a play button on the
  right. An open task's subtasks follow its row in the same boxed list,
  their check button indented by 24 px (`SUBTASK_INDENT`), so they can be
  ticked off without opening the task (#126); done and backlog tasks stay
  one row each. A subtask the list shows as its own row (on Today, planned
  for today while its parent is not) is not repeated under its parent.
- **Add field** (#122, `pensum/ui/quick_add.py`): the placeholder stays
  short ("Add Task to Today"); while the empty field has the focus, a
  caption line under it shows the short syntax that is switched on
  (`+project  #tag  30m  p1  @tomorrow  @14:30`, also the field's
  accessible description). A new task the list shows is scrolled into
  view, the focus staying in the field. One the list does not show (a
  later day from Today, another project from a project) gives a toast
  "Added to Tomorrow" / "Added to Friday, 12.12." / "Added to Garden"
  whose **Show** opens the task: its page names the day and the list and
  lets a mistyped token be fixed. The planner was not the target because
  it shows only seven days and `@mon` can be further away. A new add
  dismisses the last such toast, so quick adds in a row do not queue one
  toast each.
- **Task** (pushed, swipe back): title, time spent (opens the time
  editor), estimate, Today, planned day and time, deadline, priority,
  project, tags, notes, subtasks, and Delete at the end (out of easy
  reach on purpose). Mark as Done and Start/Stop Timer in a bottom bar, as normal buttons at least 44 px high (`.pensum-bar-button`); `pill` buttons there made gtk4-broadwayd crash in about half of the CI screenshots (checked locally with the GNOME 51 Flatpak, 2026-11-05).
- **Notes** (`pensum/ui/notes_box.py`): a task's note is shown formatted
  on the view's ground (headings, lists, checkboxes at 44 px, a bar for
  quotes, a tinted block for code; colours only from the text colour).
  Edit / Done in the group's header switches to the text field and back
  with one tap ([Markdown in notes](markdown-notes.md)).
- **Time of day** (`pensum/ui/time_picker.py`): the task page's Time row
  opens a dialog (a bottom sheet on the phone) with hours and minutes as
  vertical spin buttons, plus and minus at least 44 px
  (`.pensum-time-spin`), minutes in steps of five, and Set Time below.
  Set Time has the focus when it opens, so the on-screen keyboard only
  comes when a number is tapped to type it; the content scrolls then.
  It starts at the task's time, else at the next full hour. Remove Time
  on the row keeps the day. 24-hour clock, as in the rows ("At 14:30").
- **Today's order**: open tasks with a time come first, in the order of
  their times; the tasks without a time follow in the stored order and
  only they are moved (menu, dragging). Super Productivity's own Today
  list does not sort by time, so the stored order (`TODAY.taskIds`) is
  never changed for it.
- **Sections** (`pensum/ui/section_group.py`): a project's list and
  Today show the tasks in no section first, then each section: a header
  (arrow, title, number of open tasks; a tap collapses or expands it,
  44 px high) with a menu button (Rename…, Delete) and the section's
  open tasks as a boxed list. Add Section… is in the list's menu
  (`pensum/ui/list_menu.py`). Deleting acts at once with Undo; the tasks
  stay in the list. A task moves by the row menu's Move to Section (the
  sections and No Section; the accessible way) or by dragging it onto a
  row of another section, onto a row in no section, or onto a section's
  header, which also works for an empty or collapsed section. Done tasks
  stay in one Done list. Tag lists have no sections, as in Super
  Productivity.
- **Reorder by dragging** (`pensum/ui/row_drag.py`): a task row dropped
  on another row of the same list takes its place; a line in the accent
  colour shows where it lands (above the row when moving up, below when
  moving down), the dragged row is dimmed. A pointer drags at once. A
  finger drags after a long press (the row is tinted when it is ready),
  because until then a drag scrolls the list. Near the upper or lower
  edge the list scrolls. Open tasks, done tasks, the backlog and a
  task's subtasks each reorder among themselves; overdue tasks have no
  order. Checked with a real pointer (Xvfb) and with real touch events
  in a headless Mutter on 2026-11-21; the feel on the phone is still to
  be checked there.
- **Row menu**: a long press let go without moving, a right click or the
  Menu key (Shift+F10) on a task row opens Move to Top / Up / Down / to
  Bottom, the accessible way to reorder; Alt+↑/↓ moves the focused row.
  The list stays where it is scrolled and the moved row keeps the focus
  (`pensum/ui/scroll.py`).
- **No keyboard after a tap** (#121): opening a task leaves nothing
  focused and the Title not selected (the push focused the Title field
  with its text selected, and the on-screen keyboard covered Mark as
  Done). Ticking a task gives the focus to the row that took its place,
  the next one or the previous one at the end, or the task's own row
  when it stays in place (a subtask). When its list is left empty (the
  only overdue task), the focus goes to the nearest row on the page
  (next first, then previous, without collapsed sections), then to the
  task's own row in its new list; with no row left nothing keeps it,
  dropped after the next frame, because GTK moves the focus off a
  destroyed widget only then, to the add field (`pensum/ui/row_focus.py`).
- **Timer bar** at the very bottom while a task runs: title, time today,
  stop button; tapping it opens the task. Hidden on that task's own
  page, without the reveal animation (animating it while the page slid
  in crashed gtk4-broadwayd). Bar, row and task page show
  time worked the same way (`duration.format_spent`: "1h 30m", "45m",
  seconds in the first minute) and the running timer's button is the
  same stop square everywhere (#123).
- **Dates** (`pensum/day_text.py`, #123): one format everywhere,
  "Sun, 6 Dec" (rows, planner headings, time editor, worklog days) and
  "6 Dec" (journey sentences, the worklog's range), with the year only
  when it is not this year's. Names and order come from the app's
  language (`{day} {month}`, German "6. Dez.").
- **Focus** in the task page's header is an hourglass
  (`pensum-focus-symbolic`, Day Planner's own icon); the alarm clock read
  as a reminder next to the Reminder row (#123).
- **Undo**: deleting a task or a list and Finish Day act at once and
  show a toast with Undo (GNOME HIG: undo instead of confirmation).
  Undo takes back only that change (`pensum/ui/undo.py`, #162): what a
  sync or the user changed since stays, a deleted task comes back as the
  sync folder has it now, and the timer goes on (one the change itself
  stopped runs again, unless another was started since). An import
  replaces everything, so it closes such a toast.
  Import still asks first; it replaces everything. When the current data
  has changes the file lacks, the question becomes a warning with counts
  ("Import Older Data?", "3 tasks and 1 journey entry would be lost",
  the journey's lost completions by day) and **Import Anyway** /
  **Cancel**; the automatic backup before the import stays the undo
  (#47).

# Navigation

The layout is Ephyra's, which swipes back correctly on the phone (owner,
2026-11-06; phosh-toolkit adaptive rule 9): one `AdwNavigationView`
whose first page holds an `AdwNavigationSplitView` with the lists as
sidebar and the shown list (or Journeys) as content. Below 600 sp the
split view collapses: the list lies above the lists, so a swipe from a
list goes back to them, and its header has a back button. Task, search,
archived projects and the journey's own pages are pushed on the
navigation view and swipe back to where they were opened.

Day Planner opens on Journeys once the dataset holds a QuestArc record,
and Journeys is then the first row of the sidebar; without one it opens
on the list shown last, with Today first (#78,
[decision](decisions/habits-first.md)). An import opens the same way.
Until then Today starts with a card that offers the journeys (**Choose a
journey**, closed for good with its ✕), so a new user finds them without
guessing that the back arrow of the first screen leads to them (#119,
[journeys](journeys.md)).

While a journey grows a step, Today starts with one strip of fixed
height (72 × 48 px picture, two lines that never wrap) that opens the
journey; the first task stays in view at 360 × 720 (#57,
[journeys](journeys.md)).

History: v0.1.0 nested a second navigation view in the split view's
content, and the back swipe did not work on the phone. The next layout
(one navigation view with the lists as its first page, moved into an
`AdwOverlaySplitView` on wide windows) was the owner's report on
2026-11-06 ("back to the overview is missing", compared with Ephyra and
Nauta). The Ephyra layout was checked with real touch events (headless
Mutter at 360 × 720, touch through its remote-desktop API): a swipe from
Today, from Journeys and from a task goes back, also when the window
starts wide and is maximised later. To be confirmed on the phone (#5).

# The Valley

The home of the journeys is one picture, the Valley ([Valley](valley.md)):
the pictures' colours come from libadwaita's roles and each place's hue
from QuestArc's palette, so light and dark follow the system, and the
only colour of the app's own is the accent in `style.css`. Names stand on
tinted ground in the text colour (QuestArc checks 4.5 : 1 for every hue,
light and dark, on libadwaita's cards). The growing place's name is bold:
shape, not colour, says which one grows. Every place is a 44 px button;
nothing scrolls sideways at 360 px.

# Page composition

After the toolkit's [page composition](../../phosh-toolkit/docs/design.md#page-composition)
rules: every bottom bar uses normal buttons at least 44 px high
(`.pensum-bar-button`), the Sync Folder page's **Read Folder** and
**Import…** too, never `pill` ([adaptive rule 10](../../phosh-toolkit/docs/adaptive-libadwaita.md)).
Single-sentence descriptions, subtitles and toasts have no trailing
period (P8). Secondary text uses `.dimmed`, not the deprecated
`.dim-label`; on libadwaita 1.5 (the Ubuntu host) `.dimmed` has no
effect, the Flatpak's runtime shows it.

# Not yet done

Swipe actions on rows.

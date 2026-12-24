---
type: Reference
title: Super Productivity's data model
description: Every slice of Super Productivity's dataset (AppDataComplete, crossModelVersion 4.5) with its fields and the rules that keep it consistent, the backup files that carry it, and how Pensum reads and writes them.
tags: [super-productivity, data, backup, format, compatibility]
resource: ../pensum/store/
sources:
  - id: sp
    title: Super Productivity 19.3.1, commit 590178d7 (2026-11-04)
    url: https://github.com/johannesjo/super-productivity/tree/590178d7b9f1214385457625efb9f6abbbe9f980
  - id: sp204
    title: Super Productivity 20.4.0, commit a675fd10 (2026-12-18), pausing a repeat rule until a day
    url: https://github.com/super-productivity/super-productivity/tree/a675fd10
generated: { by: claude-code/2.1.318, at: 2026-11-12T15:00:00Z }
---

Read from Super Productivity's source at version 19.3.1[^sp] (MIT,
Johannes Millan). Paths below are in that repository. Re-check them
before relying on a detail for a newer version; the model grows by
optional fields (its rule 11: new persisted fields are optional with a
runtime default), so a newer file usually only adds keys, which Pensum
keeps untouched.

# Files that carry the data

| File | Shape | Written by |
|---|---|---|
| "Export data" in Settings → Sync & Backup | `CompleteBackup`: `{timestamp, lastUpdate, crossModelVersion: 4.5, data: AppDataComplete}` | `BackupService.loadCompleteBackup` (`src/app/op-log/backup/backup.service.ts`) |
| Automatic desktop backups | bare `AppDataComplete`, `<userData>/backups/YYYY-MM-DD_HHMMSS.json`, newest 30 plus one per day for 21 days | `electron/backup.ts`, `electron/shared-with-frontend/backup-file-cleanup.util.ts` |
| Android/iOS automatic backup | bare `AppDataComplete` in a native key-value slot (two-slot ring) | `src/app/imex/local-backup/local-backup.service.ts` |
| Sync (WebDAV, Nextcloud, Dropbox, OneDrive, local folder) | `sync-data.json` (v2) or `sync-ops.json` + `sync-state.json` (v3), `state` is `AppDataComplete` minus the archives | [Super Productivity's sync](super-productivity-sync.md) |

Import (`BackupService.importCompleteBackup`) accepts both shapes: a
file with `crossModelVersion`, `timestamp` and `data` is unwrapped,
anything else is taken as the bare dataset. It then migrates pre-v14
backups, refuses a file without `task` or `project`
(`isDataRepairPossible`), fills missing slices with their defaults
(`withDefaultModelSlices` in `src/app/op-log/model/model-config.ts`),
validates every type with typia and runs the cross-model checks of
`src/app/op-log/validation/is-related-model-data-valid.ts`; a failed
check starts an automatic repair (`data-repair.ts`).

# Slices of `AppDataComplete`

`CROSS_MODEL_VERSION = 4.5`. Entity slices use NgRx entity state:
`{ids: string[], entities: {id: entity}}`. Ids are nanoids (21
characters). Days are local `YYYY-MM-DD` strings (`getDbDateStr`),
moments are epoch milliseconds, durations milliseconds.

| Slice | Content | Pensum M1 |
|---|---|---|
| `task` | open (not archived) tasks, plus `currentTaskId`, `selectedTaskId`, `lastCurrentTaskId`, `taskDetailTargetPanel`, `isDataLoaded`, `dismissedCalendarAutoImportEventIdsByProvider` | read and write |
| `project` | projects incl. the Inbox (`INBOX_PROJECT`) | read and write |
| `tag` | tags incl. the virtual `TODAY` tag | read and write |
| `timeTracking` | work start/end per project and tag per day | write `s`/`e` |
| `archiveYoung`, `archiveOld` | finished-day tasks (`task`), their `timeTracking`, `lastTimeTrackingFlush` | read for totals, kept |
| `globalConfig` | all settings, 21 sections | `misc.startOfNextDay*` and `tasks.defaultProjectId` used; rest kept |
| `menuTree` | `projectTree`, `tagTree`: folders (`k: "f"`, `name`, `children`, `isExpanded`), project (`k: "p"`) and tag (`k: "t"`) nodes | order read; new entries appended |
| `section` | sections inside a project's or Today's list (`contextId`, `contextType`, `title`, `taskIds`, `isExpanded`) | read and written, see [Section](#section-sectionmodelts) |
| `note` | notes (`projectId`, `content`, `isPinnedToToday`, `imgUrl`, `isLock`, `backgroundColor`, `created`, `modified`), `todayOrder` | kept |
| `taskRepeatCfg` | repeating task rules (below) | kept |
| `reminders` | `{id, remindAt, title, type: NOTE\|TASK, relatedId, recurringConfig?}` | kept; dropped with their task |
| `planner` | `days: {day: taskIds}` for future days, `addPlannedTasksDialogLastShown` | written when planning a later day |
| `boards` | `boardCfgs` (Kanban/Eisenhower panels) | kept |
| `simpleCounter` | habits/counters: `type` StopWatch, ClickCounter or RepeatedCountdownReminder, `countOnDay`, streak settings | kept |
| `metric` | daily evaluation (mood, productivity, notes) | kept |
| `issueProvider` | Jira, GitHub, GitLab, CalDAV … connections | kept |
| `pluginUserData`, `pluginMetadata` | plugin state | kept |

"Kept" means Pensum neither shows nor changes the slice and writes it
back exactly as read, so nothing is lost on a round trip through Pensum.

## Task (`src/app/features/tasks/task.model.ts`)

Required: `id`, `title`, `projectId` (string; `null` allowed by the
plugin type), `subTaskIds`, `timeSpentOnDay` (`{day: ms}`), `timeSpent`,
`timeEstimate`, `isDone`, `tagIds`, `created`, `attachments`.

Optional: `notes` (Markdown), `parentId`, `doneOn`, `wontDoOn`,
`modified`, `dueDay` (`YYYY-MM-DD` or `null`), `dueWithTime` (ms or
`null`), `hasPlannedTime`, `deadlineDay`, `deadlineWithTime`,
`deadlineRemindAt`, `remindAt`, `reminderId`, `repeatCfgId`, `priority`
(1, 2, 3, or the older `high|medium|low`, or `null`),
`_hideSubTasksMode` (1 hide done, 2 hide all), and the issue fields
`issueId`, `issueProviderId`, `issueType`, `issueWasUpdated`,
`issueLastUpdated`, `issueAttachmentNr`, `issueTimeTracked`,
`issuePoints`, `issueLastSyncedValues`.

Optional non-nullable fields (`doneOn`, `parentId`, `remindAt`,
`repeatCfgId`) must be absent rather than `null`, or typia rejects the
task; Pensum deletes the key (`tasks.update` with `None`).

Rules the reducers keep (`src/app/features/tasks/store/task.reducer.util.ts`):

- `timeSpent` is the sum of `timeSpentOnDay`.
- A parent's `timeSpentOnDay`/`timeSpent` are the sums of its subtasks';
  its `timeEstimate` is the time its open subtasks have left
  (`max(0, estimate − spent)`, done ones count 0). A parent is never
  tracked itself.
- Subtasks inherit the parent's `projectId`, are not in
  `project.taskIds` and usually have no tags.
- `dueWithTime` wins over `dueDay`; new data sets only one of them
  (ARCHITECTURE-DECISIONS #1).
- **Planning at a time** (`scheduleTaskWithTime` and
  `reScheduleTaskWithTime` in `task-shared-scheduling.reducer.ts`,
  `planner.reducer.ts`; read at commit `9980fd76`, 2026-11-21): the task
  gets `dueWithTime`, loses `dueDay`, and gets the `remindAt` the action
  carries or loses it; the task's id leaves every `planner.days` list
  and is not added to one; `TODAY.taskIds` gets the id on top when the
  time is on the logical today and the id is not in it yet (its place
  stays when it is), and loses it when the time is on another day.
  Subtasks are treated the same. Nothing else changes.
  `planning.schedule_time` writes exactly this (plus `modified`, as every
  change of Pensum's does).
- **Unplanning** (`unscheduleTask`): `dueDay`, `dueWithTime` and
  `remindAt` are removed (not null), the id leaves `TODAY.taskIds` and
  the planner's days (`planning.schedule_day(…, None)`). Removing only the
  time plans the task for that day (`planTaskForDay`: `dueDay` set,
  `dueWithTime` and `remindAt` removed, last in Today's order).
- `hasPlannedTime` is only declared in `task.model.ts`; none of the
  files that plan a task (the two reducers above, `task.reducer.ts`,
  `task.service.ts`, the schedule dialog) writes it. Pensum wrote it
  until 2026-11-21 and now keeps it as read. The whole source could not
  be searched (see [development environment](dev-environment.md)).
- Super Productivity's Today list shows the stored order
  (`computeOrderedTaskIdsForToday` in `work-context.selectors.ts`); only
  its schedule view orders by time.
- Marking done sets `isDone` and `doneOn`; undoing removes `doneOn`.

## Project and tag (`project.model.ts`, `tag.model.ts`, `work-context.model.ts`)

Both are "work contexts": `id`, `title`, `icon`, `taskIds` (order of the
top-level tasks), `theme` (colours, background images), `advancedCfg`
(`worklogExportSettings`). Projects add `isArchived`, `isHiddenFromMenu`,
`isDone`, `doneOn`, `isEnableBacklog`, `backlogTaskIds`, `noteIds`,
`issueIntegrationCfgs`; tags add `color` and `created`.

**Order.** A list's order is only these id lists: `project.taskIds`
(and `backlogTaskIds`), `tag.taskIds`, `TODAY.taskIds`, for subtasks the
parent's `subTaskIds`, and inside a [section](#section-sectionmodelts)
its `taskIds`; reordering changes no task. Read at commit `9980fd76`
(2026-11-21): `project.reducer.ts`, `tag.reducer.ts`, `task.reducer.ts`,
`work-context-meta.actions.ts`, `work-context-meta.helper.ts`,
`work-context.selectors.ts`, `util/array-move.ts`, `project.service.ts`
and the task context menu.

- **A drop** (`moveTaskInTodayList`, `moveProjectTaskInBacklogList`,
  `moveSubTask`; `moveItemAfterAnchor`): the id is taken out and put
  right after the task now shown before it, or at the start of the id
  list when it is shown first; ids the list does not show stay where
  they are. An anchor that is gone leaves the id where it is. For a
  drop into first place among the done tasks Super Productivity appends
  the id to the end instead; Pensum, whose Done list shows the stored
  order, uses the start there too.
- **Move Up / Move Down in a list** (`moveTaskUpInTodayList`,
  `moveTaskDownInTodayList`): the action carries the ids of the list's
  tasks that are not done, in list order (an id without a task counts
  as not done). Up: the id goes before the nearest not-done id above
  it, passing the done ones; with none above it goes to the start.
  Down: after the nearest not-done id below; with none below it stays.
  (`moveUndoneTaskUpInList` and its mirror are this move, plus one case
  that only a replay on another device meets: when the not-done
  neighbour of the action is no longer in the list, the id takes its
  slot next to the nearest earlier or later not-done id.) The backlog
  does the same on `backlogTaskIds` with its own not-done ids.
- **Move to Top / to Bottom** (`moveTaskToTopInTodayList` and friends):
  the very start or end of the id list, whatever it holds.
- **Subtasks:** up and down swap with the direct neighbour, done or not
  (`arrayMoveLeft`, `arrayMoveRight`); top and bottom are the start and
  the end of `subTaskIds`.
- **To and from the backlog by the menu**
  (`moveProjectTaskToBacklogListAuto`, `…ToRegularListAuto`): first in
  `backlogTaskIds`, last in `taskIds`; nothing else changes. Super
  Productivity refuses the move into a backlog that is not enabled;
  Pensum enables it (`isEnableBacklog`), as before.
- **Pensum** (`pensum/store/order.py`, the list rules in
  `pensum/store/list_moves.py`): `move_to` writes a drop, `move` the
  menu's steps (also Alt+↑/↓). Pensum shows some tasks elsewhere than
  Super Productivity does (Today's timed tasks by time, sectioned tasks
  in their section), so one step can pass only such tasks and change
  nothing visible; `move` then repeats the step until the task has
  passed one it is shown with, each step being one Super Productivity
  makes, and writes nothing when no step gets it there.

`TODAY` is a **virtual tag** (ARCHITECTURE-DECISIONS #2): a task is in
Today when its `dueDay` is today, or `dueWithTime` falls on today; the
id `TODAY` is never in `task.tagIds`, and `TODAY.taskIds` only orders
the list (stale ids there are harmless). "Today" is the logical day:
it starts at `globalConfig.misc.startOfNextDayTime` (`HH:MM`) or the
older `startOfNextDay` (hours), so work at 1:00 with a 4:00 boundary
counts for the previous day (`DateService`, `isTodayWithOffset`).

## Notes as Markdown

`task.notes` is the Markdown source as typed; what Super Productivity
shows of it and what Pensum shows is in [Markdown in notes](markdown-notes.md).

## Section (`section.model.ts`)

Read at commit `9980fd76` (2026-11-21): `features/section/`
(`section.model.ts`, `section.util.ts`, `section.service.ts`,
`store/section.reducer.ts`, `store/section.actions.ts`),
`root-store/meta/task-shared-meta-reducers/section-shared.reducer.ts`,
the drop handling in `features/tasks/task-list/task-list.component.ts`
and `docs/sync-and-op-log/section-conflict-replay.md`.

- **Shape.** `section.ids` and `section.entities`; a section is `{id,
  contextId, contextType: "PROJECT" | "TAG", title, isExpanded?,
  taskIds}`. Only projects and the Today tag (`TAG`, `TODAY`) have
  sections; other tags are refused (`isValidSectionContext`). A missing
  `isExpanded` reads as open.
- **Membership.** A section's `taskIds` say which top-level tasks are in
  it and their order inside it; subtasks are never listed. The task
  stays in the list's own order (`project.taskIds`, `TODAY.taskIds`) as
  well; no task field names the section. The list shows the tasks in no
  section first, in the list's order, then each section in the order of
  its place in `section.ids`, with its tasks in the order of its
  `taskIds` (`groupTasksBySection`); ids of tasks the list does not show
  are skipped.
- **Add:** a new id, the title trimmed and cut to 200 characters,
  `isExpanded: true`, `taskIds: []`, appended to `section.ids`.
  **Rename, collapse, expand:** only `title` (trimmed and cut again) or
  `isExpanded` change. **Delete:** only the section goes
  (`adapter.removeOne`); its tasks stay in the list and show in no
  section.
- **A task into a section, or to another place in it**
  (`addTaskToSection {sectionId, taskId, afterTaskId, sourceSectionId}`):
  the id leaves the source section when that is another one; in the
  target it is added if missing and put right after `afterTaskId`, or
  first when that is null (`moveItemAfterAnchor`, the rule of
  [Order](#project-and-tag-projectmodelts-tagmodelts-work-contextmodelts)).
  The list's own order does not change.
- **A task out of a section** (`removeTaskFromSection`): the id leaves
  the section, and in the list's own order it is put right after the
  task shown before the drop place among the tasks in no section, or
  first.
- **Move Up, Down, to Top, to Bottom in the menu**
  (`handleSectionTaskReorder`): the section that lists the task makes
  the same step on its `taskIds` (up and down pass the ids that are not
  among the list's not-done ids; top and bottom are the start and the
  end), and the list's own order makes its step as for any task
  ([Order](#project-and-tag-projectmodelts-tagmodelts-work-contextmodelts)).
  The two lists move independently, each past its own neighbour.
- **Tasks that leave** (`section-shared.reducer.ts`). Out of every
  section: a deleted task with its subtasks, an archived one with its
  subtasks, a task that becomes a subtask (`convertToSubTask`; Pensum
  has no such action). Out of the old project's sections: a task moved
  to another project, with its subtasks. Out of Today's sections: an id
  that leaves `TODAY.taskIds`, whatever removed it. A task restored
  from the archive comes back in no section (Pensum has no restore).
  A deleted project takes its sections with it, and its tasks leave
  Today's sections. **No change:** marking a task done or open, and
  moving it to the backlog or back (no handler touches sections; the
  section keeps the id and shows the task again when it is back in the
  list).
- **Import.** `is-related-model-data-valid.ts` has no section check
  ("Section orphans … are repaired by `repairSections`"); typia checks
  the slice's shape (`validation-fn.ts`). The repair, which runs when
  another check fails, removes sections whose context is neither a
  project in `project.ids` nor the Today tag, and ids in `taskIds` that
  are not in `task.ids`; a `taskIds` that is no list becomes empty
  (`_repairSections` in `data-repair.ts`). A task listed in two sections
  is neither checked nor repaired. `validate.problems()` reports what
  the repair would remove.
- Pensum: `pensum/store/sections.py`, the moves in
  `pensum/store/order.py` (`move`, `move_to`, `to_section`). Sections
  of other tags and a task listed in two sections are kept as read (the
  task shows in the first).

## Time tracking (`time-tracking.model.ts`, `archive.model.ts`)

`timeTracking.project[projectId][day]` and `timeTracking.tag[tagId][day]`
hold `s` (start of work, ms), `e` (end), `b` (number of breaks), `bt`
(break time). The time itself is on the tasks (`timeSpentOnDay`).
Super Productivity books the running task's time in ticks
(`addTimeSpent`); `tasks.isAutoAddWorkedOnToToday` (default on) puts a
task worked on into Today.

## Repeating tasks (`task-repeat-cfg.model.ts`)

`repeatCycle` DAILY/WEEKLY/MONTHLY/YEARLY with `repeatEvery`, weekday
flags `monday` … `sunday`, `monthlyWeekOfMonth`/`monthlyWeekday`/
`monthlyLastDay`, `startDate`, `repeatUntilDay`, `startTime`,
`remindAt`, `defaultEstimate`, `priority`, `projectId`, `tagIds`,
`notes`, `subTaskTemplates`, `shouldInheritSubtasks`,
`repeatFromCompletionDate`, `waitForCompletion`, `skipOverdue`,
`deletedInstanceDates`, `isPaused`, `resumeOnDay` (20.4), `order`,
`quickSetting`, and
`lastTaskCreation`/`lastTaskCreationDay` (when an instance was last
made). Instances are normal tasks with `repeatCfgId`.

How Pensum creates and changes them (`pensum/store/repeat/`, written
anew from Super Productivity's behaviour at the recorded commit):

- **When:** at start, after an import and when the logical day changes
  (checked every minute, `pensum/day_watch.py`), for every rule that is
  not paused, whose `lastTaskCreationDay` is before today and whose
  skipped days (`deletedInstanceDates`) do not contain today.
- **Paused** (`pensum/store/repeat/pause.py`, the only reader of the
  pause; `is-repeat-cfg-paused.util.ts` at 20.4.0[^sp204]): `isPaused`
  alone pauses until the user resumes. With `resumeOnDay` (`YYYY-MM-DD`,
  optional) the rule runs again from that logical day on; nothing is
  written then, `isPaused` stays `true`. A fixed schedule drops the
  occurrences before `resumeOnDay` (`lastTaskCreationDay` does not move);
  a `repeatFromCompletionDate` rule keeps its due copy. Pausing or
  resuming in Day Planner deletes `resumeOnDay`, as Super Productivity's
  reducer does (`withPausePair`): an old day would end the new pause at
  once. The Repeat page shows the day; Day Planner cannot set one.
- **Resumed by hand** (`rules.set_paused`;
  `get-resume-cursor-changes.ts` at 20.4.0[^sp204]): the occurrences
  that passed during the pause are dropped. `lastTaskCreationDay` moves
  to the logical yesterday and `lastTaskCreation` to its noon, so
  today's occurrence still comes (the Repeat page makes it at once, as
  Super Productivity does); never backwards, not for a
  `repeatFromCompletionDate` rule (its next day counts from there), and
  only when the rule is paused as of today.
- **Which day:** only the newest occurrence on or before today (or
  `repeatUntilDay`), after `lastTaskCreationDay`; missed occurrences are
  never backfilled. The series starts at `startDate`, or at
  `lastTaskCreationDay` with `repeatFromCompletionDate`. Weekly counts
  whole weeks from the start; monthly uses the start's day (clamped to
  the month's last day, or 31 with `monthlyLastDay`) or the n-th
  weekday (`monthlyWeekOfMonth` 1–4 or -1, `monthlyWeekday` 0 = Sunday);
  yearly the start's month and day (29 February → 28).
- **Skipped:** an instance for that day already exists (id or `created`
  day) → only `lastTaskCreationDay` moves; the day is skipped → nothing;
  `waitForCompletion` and any live or archived instance undone →
  nothing; `skipOverdue` and the day is before today → only
  `lastTaskCreationDay` moves.
- **Move Open Task** (Day Planner's own preference, #125, on by
  default; Super Productivity has nothing like it at the recorded commit
  or on `master` of 2026-12-07): when a day is due and a live instance
  of the rule is still undone, no new instance is made. The newest open
  instance (by `created`) is planned for the day as a new instance would
  be (`planning.schedule_day`, then `dueWithTime` and `remindAt` of a
  timed rule) and `lastTaskCreationDay` moves; an open instance already
  planned for that day or later stays. It keeps its id and `created`, so
  a sync or Super Productivity still sees that day as made. Also for
  `waitForCompletion` rules (they would only wait); `skipOverdue` still
  wins for a day before today. Older open instances stay where they are.
  For a journey's stage task QuestArc reads the day from the id, so the
  moved task ticked off the next day counts for its first day
  (backfill window), a later tick for the day it was ticked off.
- **The instance:** id `rpt_<rule>_<day>`, `created` local noon of the
  day, `dueDay` the day, title, `defaultEstimate`, `notes`, tags (never
  TODAY), `priority` (high/medium/low or 3/2/1), the rule's project or
  the default project; first in the project's order (last when `order`
  > 0). With `startTime` and `remindAt`: `dueWithTime` at that time on
  the logical day (a time before the start of the next day is that
  day's late night) and `remindAt` before it, `dueDay` removed. With
  `shouldInheritSubtasks`: subtasks `<instance>_sub_<n>` from
  `subTaskTemplates`.
- **Done:** ticking off the latest instance of a
  `repeatFromCompletionDate` rule sets `startDate` and
  `lastTaskCreationDay` to today; for `waitForCompletion` the next
  instance is created at once if it is due.
- **Making a task recurring:** the rule takes the task's title,
  project, tags, estimate and subtasks (as templates); `skipOverdue` is
  on only for every single day. The first occurrence from `startDate`
  becomes `lastTaskCreationDay`; when it is not today, the task moves to
  that day (`created` noon, `dueDay`).
- **Stopping:** the rule is removed and `repeatCfgId` is deleted (never
  set to `null`) on live and archived tasks; Undo puts both back.

### Archive (`src/app/features/archive/archive.service.ts`)

"Finish Day" moves done top-level tasks with their subtasks from `task`
into `archiveYoung.task`. On the way it drops `reminderId`, `dueDay`,
`dueWithTime` and `_hideSubTasksMode`, sets `isDone`, and keeps or sets
`doneOn` (subtasks get their parent's). It removes the ids from every
project, tag, section and planner day. Every work span except today's
moves from `timeTracking` into `archiveYoung.timeTracking`, and
`archiveYoung.lastFlush` is set. When `archiveOld.lastTimeTrackingFlush`
is missing or older than 14 days, top-level tasks done more than 21 days
ago move to `archiveOld`, all of `archiveYoung.timeTracking` merges into
`archiveOld`, and both archives get `lastTimeTrackingFlush`. Pensum does
the same (`pensum/store/archive.py`).

# Cross-model checks on import

From `is-related-model-data-valid.ts`, ported to
`pensum/store/validate.py` and run by the tests after every kind of
change (and logged before every save); for sections, which the import
does not check, `validate.py` reports what the repair would remove
([Section](#section-sectionmodelts)):

- every id in `project.taskIds`/`backlogTaskIds` names a task whose
  `projectId` is that project; every note id names a note of it;
- every task's `projectId`, `tagIds` and `repeatCfgId` exist; a
  top-level task has a project or a tag;
- parents and subtasks reference each other, also across the two
  archives;
- every id in a (non-Today) tag's `taskIds` and in `note.todayOrder`
  exists;
- `ids` and `entities` agree; `menuTree` nodes have ids and valid kinds.

# A new dataset

Pensum's first start writes what Super Productivity holds after its own
first start: the Inbox project, the Today tag, every slice empty and
`DEFAULT_GLOBAL_CONFIG`. These values are transcribed as data into
`pensum/store/sp-defaults.json` (MIT, annotated in `REUSE.toml`) from
`default-global-config.const.ts`, `project.const.ts`, `tag.const.ts`,
`work-context.const.ts` and the reducers' initial states. Two values
depend on Super Productivity's build and were taken as the release
build has them: `sync.superSync.baseUrl` is the production server, and
`sync.oneDrive` uses a custom app with no client id. `boards` starts
empty instead of Super Productivity's default boards, as in its own
e2e backups; Super Productivity accepts that.

# How Pensum stores the data

- `$XDG_DATA_HOME/pensum/data.json` (in the Flatpak
  `~/.var/app/de.nexumia.Pensum/data/pensum/`) is a `CompleteBackup`,
  written atomically shortly after every change.
- `backups/` next to it holds bare-dataset backups named and kept like
  the desktop app's, at most one per 15 minutes, and one before every
  import. Any of them can be imported into Super Productivity.
- **Import** reads both shapes, refuses files whose `crossModelVersion`
  is newer (made by a newer Super Productivity) or older than 4.5
  (Super Productivity must migrate them first), and fills missing slices
  like `withDefaultModelSlices`.
- **Import over newer data** (#47, `pensum/store/incoming.py`): before
  replacing anything, the file is compared with the current dataset
  (live and archived tasks by id). A task is lost when the file lacks it
  or holds another version and the current one was made, changed or
  done (`created`, `modified`, `doneOn`) later than the file's version;
  a task the file lacks that is older than the file's newest change was
  deleted on the other side and is not counted. A file that shares no
  task is another dataset: every current task is lost. The dialog warns
  with the counts. QuestArc's records (`questarc:<key>` in
  `pluginUserData`) that only the current dataset has are added to the
  imported one, one entry id each, as Super Productivity merges plugin
  data in sync; a record on both sides takes the file's value, also a
  withdrawn `''`, and counts as lost when it differs and the file is
  older. Tasks are never merged (that is sync, M4). Other plugins' data
  is taken from the file as read. Without a modification time on every
  change this is a heuristic: a change that sets no `modified` (moving
  a task between lists) is not seen.
- **Export** writes a `CompleteBackup` with the full dataset, archives
  included, named `sp-backup-YYYY-MM-DD_HHMMSS.json`.
- The tests read Super Productivity's own fixtures
  (`tests/fixtures/`: `e2e/fixtures/test-backup*.json` and
  `frozen-state-v18.15.json`) and check that a round trip keeps every
  field.

# Checked against a real Super Productivity

CI (job `real-app`, [how to run it](dev-environment.md#real-app-test))
imports Pensum's exports into the Super Productivity release pinned in
`tests/real_app/Dockerfile` (20.4.0 since 2026-12-24; first run by hand
against the live web app, then 20.0.0, on 2026-11-12) through its own
"Import from File", in a fresh profile each:

- Super Productivity's fixture changed in Pensum (tasks added, subtasks,
  done, time spent, tags, a planned later day, a daily repeat rule with
  an archived and a new instance, a deleted project with its tasks,
  Finish Day), a dataset started fresh in Pensum, the demo dataset
  with QuestArc's records, and the changed fixture with a withdrawn
  QuestArc record imported over the demo dataset, keeping the demo's
  records (#47; passed against the live web app, 20.0.0, on
  2026-11-12);
- each passes Super Productivity's typia type check and cross-model
  check with no repair and no dialog: its import logs no validation
  failure or repair. The fixture's own `globalConfig` is older than the
  app and is auto-fixed exactly as when Super Productivity imports the
  unchanged fixture; Pensum keeps that section as read;
- the projects show in its menu; its own export, read back into Pensum,
  has no `validate.problems()`, the task, project, tag and repeat-rule
  counts and the checked fields as written, and no other difference
  than what Super Productivity owns: settings it adds or retires,
  `currentTaskId` (its `loadAllData` stops the timer), its UI state, and
  an empty `menuTree` that its menu fills with every project and tag;
- a broken export (a task in a missing project) fails the job.

What the run found: Super Productivity 20 repairs an import without a
dialog (it logs `Validation failed, attempting repair`), so the test
reads its log instead of waiting for a dialog. Its `addTag` puts a new
tag into the tag tree also when the tree is empty; Pensum did that only
for a non-empty tree, and now does it the same way.

# Not yet checked

- The data model above was read at 19.3.1; CI tests the pinned
  release. A 19.3.x app has not imported Pensum's files.
- The round trip on the owner's own data and devices: a checklist in
  [owner checks](owner-checks.md#round-trip-with-the-owners-data-2) (#2).

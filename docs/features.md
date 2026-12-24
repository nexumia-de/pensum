---
type: Reference
title: Super Productivity's features and Pensum's plan for them
description: Every feature of Super Productivity 19.3.1, the data it uses, and the milestone in which Pensum rebuilds it on the same data (or why it is left out).
tags: [features, plan, super-productivity, parity]
sources:
  - id: sp
    title: Super Productivity 19.3.1, README and src/app/features (commit 590178d7)
    url: https://github.com/johannesjo/super-productivity/tree/590178d7b9f1214385457625efb9f6abbbe9f980
generated: { by: claude-code/2.1.318, at: 2026-11-05T00:30:00Z }
---

Inventory from Super Productivity's README and its feature folders
(`src/app/features/*`)[^sp]. Each line names the data
([data model](super-productivity-data.md)) and Pensum's milestone; the
work items are the GitHub issues of those milestones
([roadmap](roadmap.md)). Pensum stays light: it rebuilds what helps on
a phone and keeps everything else in the data untouched, so nothing is
lost when the same backup goes back to Super Productivity.

# Tasks and lists

| Feature | Data | Pensum |
|---|---|---|
| Tasks: add, rename, done/undone, delete | `task` | **M1, done** |
| Subtasks with summed time and estimate | `task.subTaskIds`, `parentId` | **M1, done**; shown under their open task in the lists, ticked off there (#126) |
| Notes per task (Markdown) | `task.notes` | **M2, done** (#18: shown formatted, checkboxes can be ticked, plain text editing; [Markdown in notes](markdown-notes.md)) |
| Time estimate | `task.timeEstimate` | **M1, done** |
| Inbox and projects: create, rename, archive, delete | `project`, `menuTree.projectTree` | **M1, done** (incl. archived projects page) |
| Tags: create, rename, delete, tag tasks | `tag`, `task.tagIds`, `menuTree.tagTree` | **M1, done** |
| Today list (virtual tag, logical day) | `task.dueDay`/`dueWithTime`, `TODAY.taskIds` | **M1, done** |
| Plan a task for a day | `task.dueDay`, `planner.days` | **M1, done** |
| Reorder tasks | `project.taskIds`/`backlogTaskIds`, `tag.taskIds`, `TODAY.taskIds`, `subTaskIds` | **M1**: done: drag (touch: after a long press), row menu, Alt+↑/↓ (#3) |
| Move a task to another project | `task.projectId` | **M1, done** |
| Overdue tasks in Today | `dueDay` < today | **M2, done** (#6) |
| Plan with time of day, schedule timeline | `dueWithTime` (with `dueDay`, `remindAt`, `TODAY.taskIds`, `planner.days`), `globalConfig.schedule` | **M2**: time of day done (#7: touch picker, Today lists timed tasks first by time); timeline open |
| Deadlines | `deadlineDay`, `deadlineWithTime`, `deadlineRemindAt` | **M2, done** (#8; day only, deadline reminders with #13) |
| Priority | `task.priority` | **M2, done** (#9) |
| Backlog of a project | `project.backlogTaskIds`, `isEnableBacklog` | **M2, done** (#10) |
| Sections in a list | `section` (`title`, `isExpanded`, `taskIds`, the places in `section.ids`), `project.taskIds`/`TODAY.taskIds` when a task leaves a section | **M2, done** (#11: projects and Today; add, rename, collapse, delete with Undo, move tasks by menu and by dragging); reordering the sections themselves open |
| Repeating tasks | `taskRepeatCfg`, `task.repeatCfgId` | **M2, done** (#12): instances like Super Productivity (all cycles, skip overdue, wait for completion, repeat from completion, skipped days, pause, also until a day set in Super Productivity (#196), timed rules, subtask templates); task page → Repeat: presets and custom, pause, stop with Undo; Day Planner's own preference Move Open Task (#125). Open: sections of the previous instance (sections are #11), the duplicate clean-up after sync, rescheduling the current instance when a rule's schedule changes |
| Reminders as notifications | `task.remindAt`, a repeat rule's `startTime` and `remindAt` | **M2, done** (#13; also while the window is closed, [reminders](reminders.md)); on the phone a sleeping device is not woken; deadline reminders open |
| Short syntax when adding (`#tag +project 1h @tomorrow`) | `globalConfig.shortSyntax` | **M2, done** (#14): `+project`, `#tag`, estimate, spent/estimate, `p1`–`p3`, `@today/@tomorrow/@weekday [HH:MM]`; repeat (`@every`), deadline (`!`) and URLs open |
| Search | titles and notes, archive included | **M2, done** (#15) |
| Finish day: archive done tasks | `archiveYoung`, `archiveOld`, `task` | **M2, done** (#16) |
| Project notes | `note`, `project.noteIds` | **M3, done** (#24, [notes](project-notes.md)): list, edit, pin to Today, remove with Undo; pinned notes on Today |
| Attachments and project bookmarks | `task.attachments` | **M3, done** (#25, [attachments](attachments.md)): shown, opened through the portal, links added and removed; commands never run; project bookmarks not built |
| Menu folders for projects and tags | `menuTree` folders | **M3, done** (#27, [folders](menu-folders.md)): shown, opened and closed, created, renamed, deleted, lists moved into them |
| Hide subtasks, task view customiser | `_hideSubTasksMode` | not planned (#35): a desktop list mode; the data stays untouched |
| Multi-select of tasks | – | not planned (#35) |

# Time

| Feature | Data | Pensum |
|---|---|---|
| Timer on the current task, booked per day | `task.currentTaskId`, `timeSpentOnDay`, `timeTracking` | **M1, done** |
| Work start and end per day | `timeTracking.*[id][day].s/e` | **M1, done** (written) |
| Edit time spent per day | `timeSpentOnDay` | **M2, done** (#17) |
| Worklog: time sheet by day, week, month, export | `task`, archives, `advancedCfg.worklogExportSettings` | **M3, done** (#22, [worklog](worklog.md)): week and month, CSV with the list's settings |
| Daily summary and evaluation | `metric` | **M3, done** (#23, [summary](daily-summary.md)) |
| Focus mode: Pomodoro, Flowtime, countdown | `globalConfig.pomodoro`, `focusMode`, `flowtime` | **M3, done** (#19, [focus](focus-mode.md)) |
| Break reminder | `globalConfig.takeABreak`, `timeTracking.b/bt` | **M3, done** (#20, [breaks](breaks.md)): notification only, no blocker |
| Idle detection | `globalConfig.idle` | out of scope (Phosh has no idle API for apps; the phone sleeps) |
| Tracking reminder ("you are not tracking") | `globalConfig.timeTracking.isTrackingReminderEnabled` | not planned (#35): off by default, nags on a sleeping phone; the break reminder (#20) stays |
| Anti-procrastination ("domina mode") | `globalConfig.dominaMode` | out of scope |

# Habits and views

Habit journeys come from [QuestArc](https://github.com/nexumia-de/quest-arc)
and are not a Super Productivity feature: [journeys](journeys.md).
The lines marked M3 were on hold until the roadmap's _Habits first_
was done ([decision](decisions/habits-first.md)); they were built on
2026-11-22.

| Feature | Data | Pensum |
|---|---|---|
| Habits: counters and stopwatches with streaks | `simpleCounter` | not planned (#21, [decision](decisions/habits-first.md)): the journeys are Day Planner's habits; the data stays untouched |
| Planner: days ahead | `planner`, `dueDay` | **M3, done** (#26, [planner](planner.md)): seven days, move by menu |
| Boards: Kanban, Eisenhower | `boards`, tags | not planned (#32): no room at 360 px; the data stays untouched |
| Calendar events next to the plan (iCal, CalDAV) | `issueProvider` (calendar) | not planned (#33): Phosh's own calendar shows the events; the planner (#26) shows the days |

# Data and sync

| Feature | Data | Pensum |
|---|---|---|
| Import and export of backups | `CompleteBackup` | **M1, done** |
| Automatic local backups | `backups/*.json` | **M1, done** |
| Light and dark style | – (Pensum's own setting) | **M1, done** |
| Day boundary ("start of next day") | `globalConfig.misc.startOfNextDay*` | **M1, done** |
| Read a WebDAV/local-folder sync file | `sync-data.json` | **M4, done** (#28): WebDAV/Nextcloud (password in the keyring) or a local folder, v2 and current v3 snapshots, shown and offered as an import, tested against a real Super Productivity ([sync files](super-productivity-sync.md#what-pensum-reads-28)). v3 with ops after the snapshot replayed (#30); a folder with a change Pensum can't apply yet is refused. v3 (Surgical sync) is written like v2: ops appended to `sync-ops.json`, the snapshot untouched (#31) |
| Sync as a client (WebDAV, Nextcloud) | ops in `recentOps` | **M4, first step done** (#30, [decision](decisions/sync-writing.md)): replaying add, change, delete tasks and subtasks; **Send Changes** writes a task's title, notes, done state and estimate as Super Productivity's own `updateTask` ops, tested end to end against a real Super Productivity with a concurrent edit; adding and deleting tasks and tracked time come one kind at a time, each with its own end-to-end round; until then **Replace Sync Folder** (#130) writes everything else as Super Productivity's own full-state replacement, tested end to end too |
| Encrypted and compressed sync files | `pf_CE…` envelope | **M4, done** (#29): gzip, Argon2id + AES-GCM and the older PBKDF2 layout, password in the keyring, tested with files Super Productivity wrote itself |
| Sync folder in a Git repository | the same files | **M4, done** ([Git Sync](git-sync.md), [decision](decisions/git-sync.md)): the Super Productivity plugin Git Sync (nexumia-de/tabularium) keeps the desktop's local sync folder in a private GitHub repository; Day Planner reads and sends through GitHub, tested end to end with a real Super Productivity |
| SuperSync server | – | not planned (#34): the shared WebDAV/local folder is read and written (#28–#31); decryption and op replay are the base if that changes |
| Dropbox, OneDrive | OAuth | not planned (#34): app registrations under the owner's accounts |

# Out of scope

Kept in the data, never changed by Pensum:

- Issue integrations (Jira, GitHub, GitLab, Gitea, Trello, OpenProject,
  Linear, ClickUp, Redmine, Nextcloud Deck, Azure DevOps, CalDAV tasks):
  `issueProvider`, the `issue*` task fields, `project.issueIntegrationCfgs`.
  They need accounts and network; Super Productivity on the desktop
  keeps doing this, and imported tasks show in Pensum like any other.
- Plugins and custom themes (`pluginUserData`, `pluginMetadata`,
  `project.theme`, `globalConfig.misc.customTheme`): Pensum uses stock
  libadwaita (toolkit design rules).
- Electron and Android specifics: tray, global shortcuts, window title
  bar, home screen widget, share extension.
- Celebration effects, sounds, motivational images: Pensum follows
  GNOME's calm defaults.

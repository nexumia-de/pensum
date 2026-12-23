---
okf_version: "0.2"
---

# Pensum knowledge bundle

[Open Knowledge Format](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md)
(OKF v0.2) bundle of this app. Shared Phosh knowledge lives in
[../../phosh-toolkit/docs/index.md](../../phosh-toolkit/docs/index.md).
Change history: one file per entry in [log.d/](log.d/), entries until
2026-12-22 in [log.md](log.md).

# Plan

* [Roadmap](roadmap.md) - Goals and exit criteria of the milestones; the work items are GitHub issues.
* [Features](features.md) - Every Super Productivity feature, its data and the milestone in which Pensum rebuilds it, or why not.

# Super Productivity

* [Data model](super-productivity-data.md) - Every slice of the dataset with fields and consistency rules, the backup files, how Pensum stores, imports and exports them.
* [Sync files](super-productivity-sync.md) - The WebDAV/local-folder sync format (v2, v3), envelope, compression, encryption, operations, and what Pensum needs to sync.
* [Git Sync](git-sync.md) - The sync folder in a GitHub repository kept by the plugin in nexumia-de/tabularium: reading main, handing over on day-planner, stale sends, tests.

# Notes

* [Markdown in notes](markdown-notes.md) - What Super Productivity renders in a task's notes, the subset Day Planner shows with Pango markup, checkboxes that can be ticked, links only on a tap, and that the stored note stays as typed.

# Focus and reports (M3)

* [Focus mode](focus-mode.md) - Pomodoro, Flowtime and countdown for the running task, breaks that pause tracking, sessions in `metric.focusSessions`.
* [Break reminder](breaks.md) - The calm reminder after an hour of tracked work, snooze, breaks counted in `timeTracking` `b`/`bt`.
* [Worklog](worklog.md) - Time per day of a list for a week or a month, the CSV time sheet with the list's export settings.
* [Daily summary](daily-summary.md) - The day's work, breaks and focus sessions and the evaluation in `metric`.
* [Project notes](project-notes.md) - A project's notes in `note`, pinned to Today, the reducers' order rules.
* [Task attachments](attachments.md) - `task.attachments` on the task page; links and files open through the portal, commands never run.
* [Planner](planner.md) - Today and the next six days, the estimate left per day, moving a task to another day.
* [Menu folders](menu-folders.md) - Folders of `menuTree` in the sidebar: open and close, create, rename, delete, move lists into them.

# Reminders

* [Own journeys](own-journeys.md) - the quick form for a habit of the user's own, the journey QuestArc's engine writes and checks, the `journey:<id>` record, importing, exporting and removing a journey file.
* [Reminders](reminders.md) - `task.remindAt` and a repeat rule's time and reminder as Super Productivity 20 keeps them, the notification with Done and Snooze, the background while the window is closed, what is open on the phone.

# Journeys

* [QuestArc's journeys](journeys.md) - QuestArc's engine through gjs, the choice records in pluginUserData, stage tasks with their repeat rule, the journey pages, development.
* [QuestArc coverage](questarc-coverage.md) - Every QuestArc action, screen and text family and whether Day Planner covers it, with the file and the open issue.
* [The Valley](valley.md) - The home of the journeys: moments as places along one path, drawn from the engine's `valley` view and layout; the growing card, moments at the start, the demo places.

# Translations

* [Translations](translations.md) - gettext for Day Planner's own texts (`pensum/i18n.py`, `po/`), the wording, what is German so far and what is still English.

# Design

* [Visual design](design.md) - Stock libadwaita with Pensum's indigo accent, the screens at 360 px and on the desktop.

# Development

* [Closed pages](closed-pages.md) - How closed pages, dialogs, windows and replaced task rows are freed, what a new page has to observe, where an answer goes that comes after the window was closed.
* [Owner checks](owner-checks.md) - What only the owner can check or do (phone, own data, accounts, other projects), per issue; nothing in it has been run by an agent.
* [Bundled dependencies](dependencies.md) - Only phosh-toolkit's shared package; Super Productivity's default values as data.
* [Release channels](release-channels.md) - Stable from tags, nightly from main, screenshots from the demo dataset.
* [Development environment](dev-environment.md) - Hosts, host packages, run, test, screenshot, Flatpak.

# Decision records

* [Decisions](decisions/index.md) - Super Productivity's backup format as storage, name, licence, habits first.

---
type: Checklist
title: Owner checks
description: What only the owner can check or do - on the phone, with their own data and devices, with an account or a secret, or in another project - with the issue each item came from; nothing here has been run by an agent.
tags: [checks, phone, owner, release]
generated: { by: claude-code/2.1.330, at: 2026-11-22 }
---

# Owner checks

Agents cannot reach the phone, the owner's data, accounts or secrets,
or release other projects. What an agent could test is tested (CI jobs
`test` and `real-app`); what is left is listed here, one short list per
issue. None of these items has been run by an agent. Tick an item by
removing it, or reopen the issue if a check fails.

## Round trip with the owner's data (#2)

CI imports Pensum's exports into Super Productivity 20.0.0 and reads
its export back ([checked](super-productivity-data.md#checked-against-a-real-super-productivity)).
Left:

- [ ] Export the desktop's Super Productivity, import it in Day Planner
      on the phone, change tasks (add, subtasks, done, timer, tags,
      planned day, delete a project), export, import on the desktop:
      no repair dialog, everything as on the phone.
- [ ] If a 19.3.x Super Productivity is still in use anywhere: the same
      import there (CI tests 20.0.0 only).

## Reminders on the phone (#13)

Built and tested on a private session bus with a test notification
server ([reminders](reminders.md)). Left, on the phone with the
installed Flatpak:

- [ ] A task reminder comes at its time while Day Planner's window is
      closed; **Done** marks the task done, **Snooze** brings it back.
- [ ] After a reboot Phosh starts the portal's autostart entry and the
      windowless application keeps running.
- [ ] With the screen off: does the reminder come at its time or only
      when the phone wakes? (Nothing in the sandbox sets a wake alarm.)
- [ ] The notification's buttons on the lock screen.
- [ ] Memory of the windowless process over a day.

## A journey walked in Super Productivity's plugin (#64)

Day Planner covers QuestArc 4.7.0 ([coverage](questarc-coverage.md));
its flow tests use datasets written by the engine's actions, and CI
imports the demo dataset with QuestArc's records into Super
Productivity 20.0.0. Left, with QuestArc's plugin installed there:

- [ ] Start a journey in the plugin, tick a few days, export, import in
      Day Planner: the journey continues there and is not read-only.
- [ ] Tick a day in Day Planner, export, import in Super Productivity:
      the plugin shows the same day.

## Own habits (#80)

The quick form and journey files ([own journeys](own-journeys.md)) show
since QuestArc 4.6.0 is pinned (#114); `tests/test_own_journey.py` runs
against it. Left:

- [ ] Make a habit with the form on the phone, walk a few days, export,
      and check what Super Productivity's plugin shows (QuestArc's
      plugin 4.5.0 or newer).

## Sending changes to the sync folder (#30)

Day Planner sends task edits (title, notes, done, estimate); tested
against a real Super Productivity and a WebDAV test server in CI. Left,
with the owner's own folder (make a backup export first):

- [ ] Read and import the folder on the phone, rename a task and mark
      one done, Send Changes; sync Super Productivity on the desktop: no
      sync error, both edits shown.
- [ ] The same with the owner's server: does it give ETags (strong
      ones)? Without, Day Planner compares the file before writing.
- [ ] Replace Sync Folder (#130): with Super Productivity synced and
      closed on the desktop, import on the phone, Finish Day and add a
      task, Send Changes, confirm **Replace Sync Folder**; on the
      desktop run Git Sync (or sync): no question, the day finished and
      the new task shown.

## A journey that starts on a picked day (#100)

A test selects the day on the calendar in code and finds the start day
kept ([journeys](journeys.md)); the tap in the popover is not tested.
Left:

- [x] On the phone: start a journey, **Pick a date**, tap tomorrow in
      the calendar, **Start**: the row shows tomorrow's date, the card
      and **Set up the task** say "Your journey starts on …", and
      **Create the Task** gives a task due tomorrow.
      (phone 2026-12-01: passed with Day Planner 0.6.1 from the `nexumia`
      remote, empty data dir, taps in a headless cage at
      360×720: the row showed tomorrow as soon as the day was tapped,
      card and set-up page said "Your journey starts on …", `startDay`
      and `acceptedDay` were tomorrow, the created task and its repeat
      rule start tomorrow)
- [x] If the journey starts today instead: reopen #100 and say whether
      the row's date changed when the day was tapped.
      (phone 2026-12-01: not needed, the journey started tomorrow)

## What's New after an update (#174)

- [ ] On the phone, after the next update with a new feature that follows
      the one adding What's New: the first start shows "Updated to …"
      once, its button opens the notes, and the next start shows none.

# Required check "flatpak / Flatpak OK" (repository settings)

- [ ] Re-import `.github/rulesets/main.json` (Settings → Rules → Rulesets → Import a ruleset, then delete the older ruleset for `main`), so `flatpak / Flatpak OK` replaces the three Flatpak job checks. (owner only: repository settings)

---
type: Concept
title: QuestArc's journeys in Day Planner
description: How Day Planner shows QuestArc's journeys natively - the engine through gjs, the choice records in pluginUserData, setting up a stage's task with its repeat rule, the pages, and how to run it in development.
tags: [journeys, questarc, game, gjs]
resource: ../pensum/game/
generated: { by: claude-code/2.1.358, at: 2027-01-01T18:14:00Z }
---

# QuestArc's journeys in Day Planner

[QuestArc](https://github.com/nexumia-de/quest-arc) turns a habit into a
journey of small stages. Day Planner shows the same journeys natively,
on the same data as QuestArc's Super Productivity plugin (pensum#38,
#39, #40). The game logic exists once, in QuestArc's TypeScript engine;
Day Planner adds no second implementation.

## How it fits together

- **Engine:** `pensum/game/engine.py` runs QuestArc's `engine-cli.mjs`
  with `gjs` from the GNOME runtime: one JSON request on stdin, the
  answer on stdout ([QuestArc decision](https://github.com/nexumia-de/quest-arc/blob/main/docs/decisions/engine-in-gjs.md)).
  Requests: `evaluateHost` (the dataset's live and archived tasks,
  repeat rules and choice records as they are; the engine builds its
  snapshot), `diff` (events between two views, for the toast) and
  `action` (the records a user action writes: `startJourney`,
  `bindStage`, `continueJourney`, `pauseJourney`, `resumeJourney`,
  `endJourney`, `repeatPause`, `answerCheckin`, `chooseBuild`,
  `withdraw`).
  So both hosts write the same records. Every write passes the engine's
  last check first (`guardWrite`, QuestArc data model §2, pensum#58):
  a change that touches a journey of a newer QuestArc, or a record kind
  this engine does not write, is refused as a whole and nothing is
  written (`engine.Refused`, `JourneyModel.write`); only removing all of
  QuestArc's data in the preferences skips it. Records Day Planner does
  not understand stay untouched, also `GZ1:` packed ones. A
  read-only active journey (`view.readOnly`, state `active`) shows its
  title and one calm sentence instead of the home and the journey
  (`read_only.py`): no progress, no main action, no Pause or End.
  What QuestArc offers and Day Planner does not yet:
  [QuestArc coverage](questarc-coverage.md).
- **Records:** QuestArc's choice records are entries of the dataset's
  `pluginUserData` slice with id `questarc:<key>`, the value as JSON
  text, `GZ1:<base64 gzip>` from 1024 characters on, `''` for a
  withdrawn record (`pensum/game/records.py`). They travel with every
  backup and import into Super Productivity unchanged, where the plugin
  reads them. Importing a backup keeps the records only this device has
  and warns when records or the journey task's completions would be lost
  ([data model](super-productivity-data.md), #47).
- **Content:** the built-in journeys (every file in
  `content/journeys/`, each with its own texts and optional `author`)
  and the app texts (`content/i18n/en.json`) come from QuestArc's
  release archive (`pensum/game/content.py`). Day Planner uses
  QuestArc's texts; only the sentences about Super Productivity's own
  menus are replaced by Day Planner wording.
- **Stage tasks:** Day Planner can create repeat rules, so **Create
  the Task** makes the task ("Getting up: drink a glass of water") and
  its repeat rule from the stage's suggested schedule in one go and
  binds both (`pensum/game/stages.py`). A journey follows only rules
  that repeat daily, every 2–7 days, or on chosen weekdays every week,
  without repeat-from-completion or wait-for-completion (QuestArc game
  rules §2). Pausing the bound rule writes a pause record
  (`repeatPause`). A rule paused until a day is given to the engine as
  of today (running again from that day on), and a pause record of the
  rule that is still open then gets its resume record for that day, also
  when Day Planner was closed meanwhile; the user's own pause of the
  journey stays (#196).
- **Updates:** after each change the window asks the model
  (`pensum/ui/journey/model.py`) to evaluate after 300 ms in a thread;
  the request is made on the main thread, a late result from an older
  request is dropped. Without any QuestArc record the engine never runs;
  when the records go (Remove QuestArc's data, a sync), a waiting
  evaluation is called off and the result of a running one is dropped,
  so the removed journey does not come back on screen (#181).
- **When the journey comes forward:** only when a completion of the
  current station's own task reaches the station, where a choice waits
  (`event.station-reached`), or is the first after a gap
  (`event.welcome-back`); then, after the toast, the journey page is
  shown. A plain completion grows its flowers in the strip on Today and
  gets the toast (#57). The toast says only the progress ("1 of 5
  days."), not QuestArc's whole "Drink a glass of water: done. 1 of 5
  days.", which was cut off at 360 px; its **Show** opens the journey
  (#123): the picture works where the task is ticked off,
  and the owner asked on 2026-11-12 for the page not to come forward for
  every completion (the rule of 2026-11-06 before that). Every other
  change (other tasks, lists, an import or sync with several completions
  at once, `event.progress-summary`) leaves the user where they are.
- **The strip on Today** (`today_strip.py`, #57; QuestArc behaviour,
  "Build at a glance"): while a journey grows a step, one row on top of
  Today's tasks shows the small build with the flowers of the stage
  under way, the journey's name and one line of progress ("3 of 4 days ·
  Today: still open."); a tap opens the journey. Fixed height, no
  wrapping, on Today only. Preferences → Journeys → **Show on Today**
  switches it off (`settings.journey_strip`). Screen readers get the
  build in words with the flowers counted (`ui.build.label.*`).
- **The way in from Today** (`today_invite.py`, #119): while journeys
  are installed and the dataset has no QuestArc record (a fresh start,
  an import without journeys, or after Remove QuestArc's data), Today
  starts with a card in the strip's place: "Build a habit, one small
  step at a time." and **Choose a journey** (`ui.home.choose`), which
  pushes the same Choose a journey page as the Journeys home; back
  returns to Today. Its ✕ hides it for good (`settings.journey_invite`,
  with Undo in the toast); Journeys stays in the lists. It also goes as
  soon as a journey is started, when Day Planner opens on Journeys
  anyway ([decision](decisions/habits-first.md)).
- **The moment of the tick** (`tick.py`; QuestArc journey design): the
  strip and the journey's page remember which run, version and number
  of flowers they drew last. When a redraw shows more, the new flowers
  grow in from their foot (scale from 0.6 and fade, 600 ms, ease-out);
  the first draw animates nothing, and nothing moves when animations
  are off in the system (`gtk-enable-animations`).
- **Listening pages:** a pushed journey page that redraws on changes
  subscribes with `JourneySubpage.listen()`, which drops the subscription
  once the page is off the navigation stack. A popped `AdwNavigationPage`
  is not destroyed while the model still holds its callback, so a
  "destroy" handler never ran: the set-up page stayed subscribed after
  its task was created and showed the journey after every change in the
  task lists.
- **Without a view** (#179): an evaluation calls the listeners, so a
  page asks for a first view only while there are records and the last
  try did not fail; otherwise it would call itself without end. After
  Remove QuestArc's data the journey's page (`run_page.py`) stays open
  with its empty state ("No moment yet"); when the engine fails before a
  first view it says "Journeys Can't Be Shown" with the reason, as the
  home does.
  Stations and What You Build, open above it, say that the page is out of
  date (`ui.error.gone`), as the set-up, station, Start Smaller and
  graduation pages do (#182).

## Pages

`pensum/ui/journey/`, one file per page, every page pushed on the one
navigation view so a swipe goes back:

- **Journeys** (sidebar, `app.show-journey`): the **Valley**, the home
  (QuestArc behaviour, screen 0; [Valley](valley.md)): the welcome while
  there is no QuestArc record at all, else one path through the day with
  a place for every moment and the growing step as a card below it. The
  card and the growing place open the journey's own page
  (`run_page.py`, QuestArc screen 4), any other place opens its page
  (`place_page.py`, screen 0b, with **Change this moment**): on top the
  journey set in its place (the place piece with the flowers of the
  stage under way, open while the stage is ready; a run without a moment
  has the ladder's own scene), the row of the
  versions that stand (nothing of what comes next), and one line of state
  in words ("A log stands"); then the current station's card (plan,
  progress bar and words, the last due days, runs, hint, the user's
  reason) and under it at most one notice (see Banners). At 720 sp and wider the build is on the left (at most 560 px)
  and the card and the notice on the right. Everything of the build comes from the engine's `build` view
  (`pensum/ui/journey/build.py`); a ladder whose pictures are not here
  leaves only the card. The bottom bar of the journey's page holds its
  main action (**Continue**, **Set Up the Task**, **Change How Often**);
  its menu holds **What you build**, **Stations** (the stations as a list
  with their state in words, `stations_page.py`), pause or resume, end
  (with Undo), the shelf and how QuestArc motivates you.
- Choose, then start on one page (#118: a tap on a journey opens its
  start page, which shows its description and stations first; there is
  no separate preview with Start This Journey). **Start** starts the
  journey and sets up the first station's task in one go: a new task in
  Today with the station's suggested schedule, or, only when the user
  has recurring tasks a journey can follow, one of them under **Follow a
  Task I Have…** (`start_task.py`; the binding is written right after
  `startJourney`, so the run exists first). An own journey's start page
  ends with Export and Remove (`start_about.py`). The page holds the
  moment, own reason, start day (Today, **Tomorrow**,
  Next Monday, the 1st of next month; Tomorrow is left out when it is
  next Monday or the 1st; its text `ui.start.tomorrow` came with
  QuestArc 4.6.0) or **Pick a date**,
  today or later; **What you build** with "You build: …" and the kinds
  to change it in place, written with the start through `chooseBuild`
  only when the user picked another kind; at a moment that already has
  its thing, the sentence that another of the same kind grows,
  `start_build.py`. The other pages: set up (**Use an existing task**
  only when there is one; with why a station has no task: gone, or
  its repeat ended after starting smaller; the earlier station's task,
  which stays as it is and can be opened; "Your journey starts on
  {date}." while the station's `acceptedDay` is after today, because an
  existing task's instance of today stays in Today and does not count
  yet), continue and finished,
  station details, weekly look back (1–7 or skip; the
  milestone reached in the last seven days in one sentence, the only place
  that says it), shelf (a habit whose
  task no longer repeats gets **Set up the task**, the same set-up page
  for that habit), how it motivates you. The full list against QuestArc:
  [QuestArc coverage](questarc-coverage.md).
- **Remove an ended journey** (`ended.py`, #205): End Journey keeps the
  run, so its thing stands on in the Valley and it stays on the shelf. A
  journey ended early (it left no habit) has a bin button in its row, on
  the shelf and on the page of its moment (`place_page.py`). It acts at
  once, with Undo: the engine's `removeRun` (QuestArc 4.7, #207) withdraws
  every record of the run, so the removal reaches the other devices with
  the records.
  The moment, the tasks, their repeat rules and tracked time stay. Where
  other journeys stand at the moment and the removed one was the first, its
  kind of thing is kept as the place's, because the engine takes the kind
  from the first journey. The button shows only where `removeRun` returns
  changes (`model.removable`, asked for the finished runs without a habit
  in the engine run that also gives the events, so drawing a page starts
  no engine). Journeys walked to their end stay: their habit is
  still followed. That holds too when a later version of the journey added
  a station, so that the run has no habit any more; such a run does not say
  "ended early" either (its `run-end` says `finished`). The order of the
  changes (`run` before `run-end`) matters only to a host that writes
  record by record: Day Planner writes them, and Undo's old values, in one
  step (`records.write`, then one save of the dataset).
- **What you build** (`build_page.py`, QuestArc behaviour, screen 3a):
  what grows (a ladder, each in its first version; at a place the kind is the
  place's and written through `choosePlaceKind`, QuestArc 4.3). There is no choice of
  what hangs (flowers are the only marker since QuestArc 4.2) and no
  colour (the place's). Each change is written at once through the
  engine's `chooseBuild`, only what the user picked; **Use the journey's
  suggestion** withdraws the record.
- **Banners** (`notice.py`, `banners.py`, `habits.py`, `reminder_banner.py`):
  the station card comes first and at most one notice stands under it
  (quest-arc#199): the first that applies of paused, the card after a
  long break, hard week, weekly look back, nugget, reminder, then the
  habits of finished journeys; the next appears when it is answered or
  put aside. Informational notices are put aside with **Got It**
  (`ui.action.got-it`; the hard week no longer says **Good to Know**).
  Notices are cards with left-aligned text and flat buttons (`banner_card.py`), the
  look of the growing card, not full-width `AdwBanner`s with centred
  bold text, which pushed the content down on the phone (#123).
- **Choose a journey** shows each journey's title and one line of its
  description; its stations, author and first step are on its start
  page (#123). The start page asks the journey's reason question in the
  group's description, the field's title is "Optional. Only you see
  this.": as the field's title the question was cut and ran under the
  pencil at 360 px.
- **Reminders** (QuestArc flow H, `reminder_banner.py`): the
  suggestion in a station's first two weeks and that the
  reminder may not be needed any more, for the growing step and for a
  habit, each with **Open the task** and **Not Now**. The reminder is
  set on the task's Repeat page (time and reminder of the rule,
  [reminders](reminders.md)); what Day Planner sees is recorded for
  graduation (`pensum/game/reminders.py`). The set-up page has no
  reminder sentence (QuestArc flow B step 7): it pointed to the task's
  repeat without a way there, before the task existed (#123).
- Preferences → Journeys: **Show on Today** (the strip) and removing the journey data (asks first: it
  cannot be undone).

Since QuestArc 3.3 (QuestArc#110, #61) there is one look: no XP, no
level, no guardians, no calm or game mode and no drawn path. Day Planner
writes no `settings` record and reads none; a checkpoint is written by
the engine's `continueJourney` as `{ day, dataFormat: 2 }`, so a journey
continued here is read-only in a QuestArc older than 3.3 until that is
updated. Messages use one text per event (`event.completion`, …) and
say the real progress in words. Closed banners are kept in Pensum's
settings (`seen`).

## Pictures

QuestArc's pictures are symbolic SVG files in its `content/art/`
(QuestArc decision [shared pictures](https://github.com/nexumia-de/quest-arc/blob/main/docs/decisions/shared-pictures.md),
QuestArc#86, #97): no colours of their own, every shape marked with one
of six roles (`art.ROLES`: `fg`, `accent`, `dim`, `bg`, `tint`,
`tint-strong`), checked by QuestArc's picture checker. Day Planner draws the
same files as the plugin, with librsvg from the GNOME runtime into Cairo
(`pensum/ui/journey/art.py`): a stylesheet fills `fg` with the text
colour, `accent` with the colour of libadwaita's `.accent` class (the
app's indigo, lightened in dark style from libadwaita 1.6 on), `bg`
with the surface the picture stands on (window or card), `dim` with the
text colour mixed 30 % into it and `tint`/`tint-strong` with the accent
mixed 16 %/40 % into it, all made opaque so overlapping shapes stay one
colour. A scene places pictures at fixed spots in three depth bands,
scales with the width and is clipped to its size; a picture in the far
band is drawn with every role in `tint`, one silhouette with the ground
(QuestArc's journey design, "Look and depth bands"). Scenes are composed
from a ladder file (below); QuestArc's first region scenes (a meadow, a
shore) were removed after 3.1.0. Titles become accessible labels. QuestArc's pictures are compacted
(QuestArc#137: several plain shapes of one role in one `path`, ellipses as arcs `A`, straight runs
as absolute `H`/`V` steps); librsvg draws them as they are, and Day Planner parses only the
`<title>` (a regex in `art.title`), so nothing needed to change.
**Ladders on QuestArc `main`** (after v4.0.0, QuestArc#128/#141): Crossing and its water, river
setting and `reeds` are gone; the ladders are Garden (flowers), Well (lanterns), Lookout (pennants)
and Home, each with five versions and a land setting. No ladder has `water` now; the engine still
supports it, so `build_page` keeps its flowers-over-water rule, tested with a fixture ladder.
The pictures' own titles can differ from the ladder's version titles ("A well under a roof" /
"A roofed well"); the scene uses the ladder's. **The run's hue is no longer read** by the engine
from 4.1.0 on (QuestArc#143: the hue belongs to the Valley place; `build:<runId>.hue` is ignored),
so the build page has no Colour rows any more (owner's decision, #69); the hue shown is the
ladder's default. Existing `build.hue` records stay as they are (the page writes back every field
it read when the user picks a ladder or marker); the place's hue comes with pensum#68. Pictures are found by
name only (`content.art_path`); names cannot leave the folder.

The journey page draws the build with them. The demo
`tests/art_demo.py sizes|sequence-well|journey-home|palette` shows
every picture at 48, 32 and 24 px and the ladders; `tests/test_art.py`
checks that a ladder's scene is drawn only in the roles' colours, the
far band in `tint`, and that every class in `content/art/` is a role
Day Planner fills. Both need a QuestArc with `content/art/` (a checkout
of QuestArc's `main`, or a release from 4.1.0 on, as the manifest pins; the tests name its ladders
Garden, Well, Lookout and Home, which 3.3.0 does not have); with an archive without ladders the tests are skipped.

```sh
PENSUM_QUESTARC_DIR=$PWD/../quest-arc /usr/bin/python3.12 tests/art_demo.py
```

**Ladders and hues** (QuestArc#42, QuestArc's journey design "Builds and
ladders"): a journey builds one thing in versions, each whole, in the same
slot of the same setting. `art.ladder_scene(ladder, version, progress,
ready, versions, graduated)` composes the scene from `<ladder>.ladder.json`
(`content.ladder`): the setting and its plants, the standing version in
the `build` slot and, while a stage runs, flowers in the thing's yard
(QuestArc #152): the first ceil(p × E) of them (`art.elements_shown`), p
the stage's best progress so it never loses one, in bud; when `ready`
every flower open (`-open` picture); none after the journey's last
version; the lantern after graduation; never a count. `art.build_words`
says what stands under the row of versions ("A well sweep stands"), never
what comes next (QuestArc #155). The row may show a zoomed part of each
version (`row`, `art.draw_part`). A region may take a hue from
`palette.json` (`content.palette`): `art.colours(widget, card, hue)` then
takes `accent`, `tint` and `tint-strong` from the hue's light or dark
value (by `Adw.StyleManager`'s dark state); `fg`, `bg` and `dim` stay
libadwaita's (no picture of QuestArc 4.2 uses `dim` any more). The demo's
parts `sequence-<ladder>`, `journey-<ladder>[-ready]` (a static mock of the
journey screen) and `palette` are in `tests/ladder_demo.py`, a palette hue
as the second argument. `tests/test_art.py` checks the composed scenes
and that every hue keeps WCAG contrast against libadwaita's cards in
light and dark (accent 3 : 1, tint-strong 1.5 : 1, the text colour on
tint-strong 3 : 1).

Measured on the cloud host (x86_64): the test scene (15 pictures)
takes about 1.8 ms per draw with cached handles and 3.7 ms on the first
draw with parsing, the same with the host's librsvg 2.58 and the
runtime's 2.63.2.

## Development

The engine is found where `PENSUM_QUESTARC_DIR` points (a QuestArc
release archive, or a QuestArc checkout after `npm ci && npm run build`)
and run with `PENSUM_GJS` (default `gjs`); in the Flatpak it is
`/app/share/questarc`, from the release archive the manifest pins
(module `questarc-engine`, QuestArc 4.7.0, updated by the update check;
Day Planner needs 4.7.0 or newer (`removeRun`; **Tomorrow** as a start day since 4.6.0; own
journeys since 4.4.0; the kind of thing per place; the Valley (`valley` view and layout),
the flowers and the retired markers are in the pictures and the engine
of 4.2.0, the place's kind and marker of 4.3.0). QuestArc's button
texts change between releases (4.6.0 capitalised them like headers), so
tests look a button up by its text key (`content.t`), not by its words.
Without it the page says "Journeys Are Not Installed". On the cloud host gjs comes from Ubuntu's
package or from the GNOME runtime through bwrap ([development environment](dev-environment.md)).
Tests that need the engine are skipped without it; `scripts/check.sh`, which
CI runs, fetches the archive the manifest pins, installs gjs and sets
`PENSUM_REQUIRE_ENGINE=1`, so they must pass there, and so they must [in the
shipped runtime](dev-environment.md#tests-in-the-shipped-runtime). Screenshots: the
demo dataset (`PENSUM_DEMO=1`) has "First Things First" in the game at
its second station with one gap (two on a weekend, so it is still on its way),
at the moment "sitting down at my desk", with other places around it
(`PENSUM_DEMO_VALLEY=1|3|6|6-stacked`, default 3: [Valley](valley.md)).
Its task repeats Monday to Friday, so on a weekend the demo has no step
for today: a test that needs one sets the clock to a weekday
(`tests/test_journey_home_step.py`) or passes a fixed moment to
`demo.create` (`tests/test_import.py`).

Journeys of the user's own (the quick form, a journey file): [own journeys](own-journeys.md).

## Open

- German texts follow with QuestArc's (QuestArc#39).
- The engine runs once per change; its time on the phone is still to be
  measured (QuestArc#16).

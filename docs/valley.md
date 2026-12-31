---
type: Concept
title: The Valley, the home of the journeys
description: How Day Planner draws QuestArc's Valley - moments as places along one path, from the engine's valley view and layout; the growing card, the moment a journey starts from, the demo places.
tags: [journeys, questarc, valley, ui]
resource: ../pensum/ui/journey/valley.py
generated: { by: claude-code/2.1.318, at: 2026-11-16 }
---

# The Valley

Since QuestArc 4.2.0 the home of the journeys is the Valley[^1]: one path
through the day, a place for every moment. Nothing is placed or counted
here; Day Planner asks the engine and draws.

- **The places** are the engine's `valley` view (`GameView.valley`): in
  the order of the day, each with its side, hue (a name of
  `palette.json`), one to three things (the first journey's ladder, the
  version that stands per journey), the `lantern` sign, and `growing`.
  The name is the user's name, else "After <words>" or "At <time>"
  (`pensum/game/moments.py`).
- **The geometry** is the engine's too: `engine.valley_layout(sides,
  things, 360, height)` runs `engine-cli.mjs` with `{"valley": …}` and
  returns the path, and per place its band, slot, boxes for every thing,
  bay, ground patches, doorstep and name box, in units of a scene 360
  wide. The height follows the number of places (#117): 120 units per
  place (six fill a phone's 720, QuestArc's density), at least 230 (one
  place, as on its own page), at most two thirds of the window and never
  less than 480 from four places on (the layout's checks hold there for any
  number of places; QuestArc's `valleyProblems` reports nothing for one
  to three places at 230, 240 and 360 units, both sides, one to three
  things, checked against quest-arc `main` e1f0b86). So with few places
  the card and today's step fit on a phone's first screen. With more
  than six places, or with things behind the first, the engine returns a
  longer scene and the page scrolls. Layouts are cached per request.
  QuestArc's own home keeps two thirds of the window; this is Day
  Planner's choice for the phone.
- **Drawing** (`pensum/ui/journey/valley.py`, `ValleyScene`): a
  `Gtk.DrawingArea` as wide as the page up to 440 px, its height
  following the width. Back to front: the ground (each place's `tint`,
  passing into the next one's), the path and bays in one colour (the
  surface in the light style, the hue's `tint-strong` in the dark one),
  the things (second and third first, so the first stands in front), the
  flowers of the growing thing (only where `growing_flowers` is on: the
  place's own page, not the Valley, QuestArc #152), the lit lantern in
  the first thing's slot (`place-lantern-<side>`, its picture reaches
  past the box, so the stylesheet lets the picture overflow), the names
  (Pango, two lines, then an ellipsis; **bold** for the growing place:
  the shape, not the colour, tells). Pictures are QuestArc's, drawn by
  `art.py` with librsvg in libadwaita's colours and the place's hue.
- **Taps**: one flat button of at least 44 px per place over the picture
  (its band, edge to edge), named in words for screen readers ("After
  lunch: A lookout platform, version 2 of 5. Growing here. The lantern is
  lit: the routine runs by itself."); the drawing is hidden from them.
- **Below the scene** the growing step as a card (`growing_card.py`):
  "Growing here · Station 2 of 4", the plan sentence, the condition in
  words, one line of state; a tap opens the journey's own page. While
  **today's step** shows a row, its state line is Day Planner's own
  "Today: still open." instead of QuestArc's "… Tick off the task in
  your task list as usual"; without a row (today's instance moved or
  deleted) QuestArc's line stays. Today's step stands right under the
  card (`today_step.py`, #117): the live instances of the rule bound to
  the growing stage that are due today (or have no day) or were ticked
  off today; only when there is none of those, the newest open instance
  of an earlier day. An open instance of yesterday never stands above
  today's: its tick would count for yesterday (QuestArc game rules,
  backfill window), not for today. They are the same task rows as in
  the lists (check button, timer, tap opens the task). It is the same task ticked the same way, so
  QuestArc's data does not change; once ticked the row says "Done
  today", and the engine's message shows as a toast on the home (a tick
  that reaches the station or ends a gap brings the journey forward, as
  from Today). Nothing shows while the journey is paused or its stage
  has no live rule. The keyboard focus stays on the check or timer
  button when its tick or timer rebuilds the home. Flowers still grow only on the journey's
  page, the place and the strip on Today: the Valley draws none
  (QuestArc #152). Then the banners of the journey. **A New Moment** is
  the main action in the bottom bar only while no journey grows; while
  one grows it is a pill button at the end of the page, so the rare
  action does not take the thumb's spot or the room of the daily step.
  While the growing station has no task the bottom bar holds **Set up
  the task** (or **Change how often** for a repeat a journey cannot
  follow), filled, which opens the set-up page, so a journey left
  halfway is never a dead end (#118). At 720 sp and wider the scene stands on the
  left and the card on the right (an `AdwBreakpoint` on the page's box),
  in two equal columns (`homogeneous`): the drawing has no natural width,
  so without them the card's wrapping text took the whole row and the
  scene got 0 px (#120). An `AdwClamp` keeps the row at most two
  scene widths wide (`ROW_WIDTH`), so in very wide windows the scene and
  the card stay together, and the scene fills its column up to 440 px
  (the scene's clamp tightens only from there).
- **A moment at the start** (`start_page.py`, `moment_rows.py`): the user's
  moments as options and **A new moment** with the journey's example
  words ("After …") or a fixed time; **Start** writes the moment
  (`nameAnchor`) and the run's anchor (`startJourney` with `anchor`) in
  one change. A journey from before anchors asks once
  (`confirm_card.py`): **Yes, That Is It** writes the suggested words,
  **Change the Words** opens `moment_page.py`; the answer ties every run
  of the journey to the moment (`confirmAnchor`).
- **The place** (`place_page.py`, `place_piece.py`; screen 0b): a place
  without a growing journey opens here, also where nothing stands yet.
  The Valley's layout for one place (230 units high; `engine.valley_layout`
  with one side), every thing at the place with its flowers, and the
  **pencil** (44 × 44, on the free side of the path, top corner) that opens
  "Change this moment". Under it, once for each thing, the versions that
  stand as small pictures with their numbers and the words ("A well house
  stands"; a version that stands for a skipped stage is listed as "already
  yours"); where the place holds more than one thing each row is headed by
  its journey's title. One card **Your routine here**: the steps in words,
  each **Still followed** or **Runs by itself** (then also "Nothing is
  ticked or counted for it any more."), what waits with **Waiting**, or
  "Nothing stands here yet." Journeys ended early here follow as rows with
  **Remove This Journey** ([journeys](journeys.md#pages), #205). Then **Extend This Moment**
  (`ChoosePage(anchor_id)` → the start page with the moment chosen). The
  journey's own page (`run_page.py`) is set in the same piece, with the
  versions of its own thing only. At 720 px and wider the piece stands on
  the left and the card on the right (an `AdwBreakpoint`), narrower one column.
- **Change this moment** (`change_moment_page.py`; screen 0a): the words
  ("After …" or a fixed time) and a name, written through
  `nameAnchor` when editing ends (Enter, leaving the field, going back;
  there is no Save button: undo, not confirm); under them the places in the order of the day as a
  numbered list (this one bold, "This moment"), **Move Earlier** and
  **Move Later** (disabled at the ends), **Side of the path** (Left, Right),
  **Colour** (the eight hues: a swatch and the name, so the name carries
  it), where a thing stands **What grows** (the kind of every thing at
  the place: Home, Garden, Well, Lookout, each in its first version; the
  journey's own is "Suggested by the journey"; changeable also after it
  has grown, the version reached is kept) and **Use the suggestion** (only
  while something was chosen). The kind is the place's (`place:<anchorId>.ladder`,
  QuestArc 4.3, #158) and written through `choosePlaceKind`; the "Use the
  suggestion" in "What grows" is `withdrawPlaceKind` (kind and marker, and
  the kind chosen when the first journey started; position, side and hue
  stay), the one at the end `withdrawPlace` with the view (all of it).
  **What hangs** (`choosePlaceMarker`) shows only where the place's ladder
  lists more than one marker kind (`markers` in its file): flowers are
  the only kind now, so it is hidden. "What you build" (the journey's
  menu) writes the same place record while the run stands at a moment. Each
  change is written at once through the engine's `movePlace`,
  `choosePlaceSide`, `choosePlaceHue` and `withdrawPlace` as
  `place:<anchorId>` records, only what the user picked; the fields above
  keep what was typed. **Remove This Moment** appears only where nothing
  stands (`removeAnchor`, with Undo that writes the records back). The
  hue belongs to the place, not the journey.
- **Not done here** (pensum#64): the plan sentence still uses the
  journey's own words, not the moment's; chains ("Tie the new step to"),
  stay and skip, long break, graduation (so the questions that are due at
  a moment, banners of flow F, are missing on the place), German.

# Demo places

`PENSUM_DEMO=1` has the growing journey at "sitting down at my desk".
`PENSUM_DEMO_VALLEY` (`pensum/demo_valley.py`) adds the other places as
records: `1` (only the desk), `3` (default: getting up with a lit
lantern, the desk, an evening moment where a journey waits), `6` and
`6-stacked` (two and three things at some places). The waiting journeys
started before the growing one, so it stays the active journey. Screenshots
use these, never real tasks; `app.show-run`, `app.show-place('<moment>')`
and `app.show-change-moment('<moment>')` open the pages for
`screenshot.sh -a` (the moments of the demo: `getting-up`, `desk`,
`lunch`, `dinner`, `bedtime`, `evening`).

[^1]: QuestArc docs/behaviour.md screens 0, 0a, 0b and 3; docs/journey-design.md "The place piece" and "The sign of a place"; docs/game-rules.md §8 (QuestArc 4.2.0 and 4.3.0, nexumia-de/quest-arc#114, #158).

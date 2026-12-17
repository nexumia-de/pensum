"""The one notice under a journey's station card (QuestArc
docs/behaviour.md, screen 4, quest-arc#199): the first of the journey's
notices (`banners.py`: paused, the card after a long break, hard week,
weekly look back, nugget, reminder) and, when none applies, the first
habit notice of a finished journey (`habits.py`). The next appears when
this one is answered or put aside."""
from pensum.ui.journey.banners import banners
from pensum.ui.journey.habits import habit_banners


def notice(page, run, journey, index):
    """[] or one widget."""
    return (banners(page, run, journey, index) or habit_banners(page))[:1]

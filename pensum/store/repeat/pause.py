"""Whether a repeat rule is paused, as Super Productivity 20.4 reads it
(is-repeat-cfg-paused.util.ts): `isPaused` alone pauses until the user
resumes; with `resumeOnDay` the rule runs again from that day on, and
nothing is written then: `isPaused` stays true. Read a rule's pause only
through here. No GTK."""


def is_paused(cfg, day, today=None):
    """Whether the rule makes no copy for its occurrence on `day`, judged
    on `today` (default: `day`, for "is it paused on this day?"). Once the
    pause is over a fixed schedule still drops the days inside it; one
    that repeats from completion keeps its due copy."""
    if not cfg.get("isPaused"):
        return False
    resume = cfg.get("resumeOnDay")
    if not resume or (today or day) < resume:
        return True
    return not cfg.get("repeatFromCompletionDate") and day < resume


def has_no_end(cfg):
    """Paused until the user resumes it."""
    return bool(cfg.get("isPaused")) and not cfg.get("resumeOnDay")


def ended_on(cfg, today):
    """The day a pause that is over by its resume day ended, or None."""
    return cfg["resumeOnDay"] if cfg.get("isPaused") and not is_paused(cfg, today) else None


def as_of(cfg, today):
    """The rule with `isPaused` as of `today`, for a reader that knows only
    that field (QuestArc's engine); the stored rule stays as it is."""
    return cfg if ended_on(cfg, today) is None else {**cfg, "isPaused": False}


def set_paused(cfg, paused):
    """Pause until resumed, or resume. A resume day left from an earlier
    pause would end the new one at once, so it goes."""
    cfg["isPaused"] = bool(paused)
    cfg.pop("resumeOnDay", None)

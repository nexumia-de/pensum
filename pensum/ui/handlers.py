"""Signal handlers that do not keep their widget alive. A widget whose own
children, controllers or actions call it (a task's row, the notes) would
otherwise never be freed: docs/closed-pages.md (#176)."""
from phosh_toolkit.widgets import weakly


def calls(method, *args):
    """A handler that calls the bound `method` with `args`, not with the
    signal's own arguments, as long as the method's object lives."""
    call = weakly(method)
    return lambda *_signal: call(*args)

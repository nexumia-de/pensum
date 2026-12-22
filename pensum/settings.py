"""Pensum's own preferences on disk: the style, the list shown on the
last start and the journey banners already seen. The tasks themselves are in the dataset (pensum.store). No
GTK."""
from dataclasses import dataclass, field

from phosh_toolkit.settings import JsonStore, app_dir

VERSION = 1


@dataclass
class Settings:
    style: str = "system"
    last_list: str = "today:TODAY"
    # Journey banners the user closed ("Got it"), e.g. "nugget:<run>:<stage>".
    seen: list = field(default_factory=list)
    # The growing step as a strip on top of Today (Preferences → Journeys).
    journey_strip: bool = True
    # The way into the journeys on Today while there are none, until its
    # ✕ is tapped (#119).
    journey_invite: bool = True
    # Stay in the background while a reminder is pending, so it also
    # comes when the window is closed (pensum.reminder_watch).
    remind_when_closed: bool = True
    # A repeating task still open moves to its rule's next day instead of
    # a second one being created (#125; not in Super Productivity).
    repeat_move_open: bool = True
    # The Super Productivity sync folder last read (pensum.sync): "webdav",
    # "local" or "github", the server, user and folder (the password is in
    # the keyring), the GitHub repository and folder in it (the token is in
    # the keyring), and the syncVersion read last from which source.
    sync_kind: str = "webdav"
    sync_url: str = ""
    sync_user: str = ""
    sync_folder: str = "super-productivity"
    sync_local_path: str = ""
    sync_github_repo: str = ""
    sync_github_folder: str = ""
    sync_seen_source: str = ""
    sync_seen_version: int = 0
    # Day Planner's client id in the sync folder's vector clocks (#30).
    sync_client_id: str = ""
    # When the folder was last read and last written to (ms since the
    # epoch, 0 = never), for the sync page's status line (#130).
    sync_read_at: int = 0
    sync_sent_at: int = 0


def config_dir():
    return app_dir("config", "pensum")


class Store(JsonStore):
    def __init__(self, path=None):
        super().__init__(path or config_dir() / "settings.json", Settings, VERSION)

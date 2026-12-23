"""What the window shows (pensum.window): each function goes to a list or
pushes a page. The application's actions, the sidebar and the pages
themselves call them."""
from pensum.store.dataset import Context


def context_key(context):
    return f"{context.kind}:{context.id}"


def parse_context_key(key):
    kind, _, context_id = (key or "").partition(":")
    if kind == "today" or kind not in ("project", "tag"):
        return Context.today()
    return Context(kind, context_id)


class WindowPages:
    """The navigation of Window, which has the pages and their views."""

    def show_start(self):
        """The page Day Planner opens on: the journeys once the user has
        any (docs/decisions/habits-first.md, #78), else the list shown
        last."""
        if self.journeys.available and self.journeys.in_use():
            self.show_journey()
        else:
            self.show_list(self.list_page.context)

    def show_list(self, context):
        if not self.ds.context_exists(context):
            context = Context.today()
        self.list_page.set_context(context)
        self._show_content(self.list_page)
        self.sidebar.select(context)
        self.settings.last_list = context_key(context)
        self.save_settings()

    def show_list_key(self, key):
        self.show_list(parse_context_key(key))

    def show_search(self):
        from pensum.ui.search_page import SearchPage
        if isinstance(self.nav.get_visible_page(), SearchPage):
            return
        self.nav.push(SearchPage(self))

    def show_archived(self):
        from pensum.ui.archived_page import ArchivedPage
        self.nav.pop_to_page(self.main_page)
        self.nav.push(ArchivedPage(self))

    def show_sync(self):
        from pensum.ui.sync_page import SyncPage
        self.nav.pop_to_page(self.main_page)
        self.nav.push(SyncPage(self))

    def show_journey(self):
        """The Valley is shown like a list: the split view's content."""
        from pensum.ui.journey.page import JourneyPage
        if self.journey_page is None:
            self.journey_page = JourneyPage(self)
        self._show_content(self.journey_page)
        self.sidebar.select(Context("journey", "questarc"))

    def show_run(self):
        """The active journey's own page, on top of the Valley."""
        self.show_journey()  # pops to the main page
        self.journey_page.show_run()

    def show_place(self, anchor_id):
        """A moment's place, on top of the Valley (a growing place opens
        its journey's page)."""
        from pensum.ui.journey.place_page import PlacePage
        self.show_journey()
        self.journeys.refresh_now()
        self.nav.push(PlacePage(self, anchor_id))

    def show_change_moment(self, anchor_id):
        from pensum.ui.journey.change_moment_page import ChangeMomentPage
        self.show_place(anchor_id)
        self.nav.push(ChangeMomentPage(self, anchor_id))

    def show_focus(self, task_id):
        from pensum.ui.focus_page import FocusPage
        if task_id in self.ds.tasks:
            self.nav.push(FocusPage(self, task_id))

    def show_summary(self):
        from pensum.ui.summary_page import SummaryPage
        self.nav.push(SummaryPage(self))

    def show_planner(self):
        from pensum.ui.planner_page import PlannerPage
        self.nav.pop_to_page(self.main_page)
        self.nav.push(PlannerPage(self))

    def show_task(self, task_id):
        if task_id not in self.ds.tasks:
            return
        from pensum.ui.task_page import TaskPage
        page = TaskPage(self, task_id)
        self.nav.push(page)
        # The push focuses the page's first field, the title, with its text
        # selected: on the phone that opens the on-screen keyboard over the
        # page (#121). Drop the focus and the selection, which would keep
        # the title highlighted and scrolled to its end.
        self._unfocus()
        page.title_row.select_region(0, 0)

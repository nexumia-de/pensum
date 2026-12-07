"""The preference "Move Open Task" (#125) in the real window: on by
default, the start of the day moves yesterday's open instance to Today,
and switching it off is kept. Needs a display."""
from test_ui import iterate, new_window  # noqa: F401

from pensum import settings  # noqa: E402
from pensum.store import defaults, validate  # noqa: E402
from pensum.store.dataset import Context, Dataset  # noqa: E402
from pensum.store.repeat import instances  # noqa: E402
from pensum.store import dates  # noqa: E402

DAY = 86_400_000


def dataset_with_open_instance():
    now = dates.now_ms()
    ds = Dataset(defaults.fresh_dataset(now))
    cfg = defaults.get("taskRepeatCfg")
    cfg.update(id="r", title="Walk", repeatCycle="DAILY", startDate="2026-01-01",
               lastTaskCreationDay="1970-01-01")
    ds.data["taskRepeatCfg"]["ids"].append("r")
    ds.data["taskRepeatCfg"]["entities"]["r"] = cfg
    task = instances.create_due(ds, now - DAY)[0]
    return ds, task["id"]


def test_open_instance_moves_to_today_and_the_switch_is_kept(app, tmp_path):
    ds, task_id = dataset_with_open_instance()
    window = new_window(app, tmp_path, ds)
    today = window.ds.today()
    repeat_tasks = [t["id"] for t in window.ds.tasks.values() if t.get("repeatCfgId") == "r"]
    assert repeat_tasks == [task_id]
    assert window.ds.tasks[task_id]["dueDay"] == today
    assert window.ds.list_tasks(Context.today(), today)[0][0]["id"] == task_id
    assert validate.problems(window.ds.data) == []

    from pensum.preferences import PreferencesDialog
    dialog = PreferencesDialog(window)
    assert dialog.move_row.get_active()
    dialog.move_row.set_active(False)
    iterate()
    assert settings.Store(tmp_path / "settings.json").load().repeat_move_open is False
    window.close()

"""Routines, reminders, the weekly count and the free/Pro limits. No network, nothing written to data/."""
import datetime

import pytest
from test_ui import FakeEars, ui  # noqa: F401

import main
import orb
import plan
import routines
import tools

NOON = datetime.datetime(2027, 1, 6, 12, 0)
OPEN = {"tool": "open_app", "args": {"name": "vs code"}}
PLAY = {"tool": "media", "args": {"action": "play"}}


@pytest.fixture(autouse=True)
def files(monkeypatch, tmp_path):
    monkeypatch.setattr(routines, "FILE", tmp_path / "routines.json")
    monkeypatch.setattr(plan, "FILE", tmp_path / "plan.json")


def pro(days, trial=False):
    today = datetime.date.today()
    plan._write({"until": str(today + datetime.timedelta(days=days - 1)), "trial": trial, "page": "https://x/plan", "asked": str(today)})


def put(**d):
    routines.save({**routines.load(), **d})


def water(**k):
    return {"text": "Paani pi lo", "due": NOON.timestamp() - 1, "every": 60, "start": "09:00", "end": "21:00", **k}


def test_one_line_does_several_jobs():
    assert "2 kaam" in tools.execute({"tool": "save_routine", "args": {"name": "Kaam shuru", "steps": [OPEN, PLAY]}})
    assert routines.names() == "Kaam shuru"
    assert routines.expand([{"tool": "run_routine", "args": {"name": "kaam shuru"}}]) == [OPEN, PLAY]


def test_saving_again_replaces_and_forget_removes():
    routines.save_routine("a", [OPEN])
    routines.save_routine("A", [PLAY])
    assert [r["steps"] for r in routines.load()["routines"]] == [[PLAY]]
    routines.forget_routine("a")
    assert routines.names() == "none"


@pytest.mark.parametrize("steps", [[], [{"tool": "nope"}], [{"tool": "run_routine", "args": {"name": "a"}}]])
def test_bad_steps_are_not_saved(steps):
    assert tools.trouble("save_routine", routines.save_routine("a", steps)) and routines.names() == "none"


def test_risky_step_in_a_routine_still_asks(ui, monkeypatch):  # noqa: F811
    done, asked = [], []
    monkeypatch.setattr(main.tools, "execute", lambda a, **k: done.append(a["tool"]) or "ok")
    main.act([{"tool": "shutdown", "args": {}}, OPEN], lambda a: asked.append(a["tool"]))
    assert asked == ["shutdown"] and done == ["open_app"]


def test_timed_run_leaves_risky_steps_and_says_so(ui, monkeypatch):  # noqa: F811
    done = []
    monkeypatch.setattr(main.tools, "execute", lambda a, **k: done.append(a["tool"]) or "ok")
    main.speak_up("Kaam ka time ho gaya.", FakeEars(), [{"tool": "shutdown", "args": {}}, OPEN])
    assert done == ["open_app"] and "shutdown maine nahi kiya" in ui.said[-1]


def test_free_limit_is_said_calmly_and_pro_lifts_it(ui):  # noqa: F811
    for n in "abc":
        routines.save_routine(n, [OPEN])
    _, wrong = main.act([{"tool": "save_routine", "args": {"name": "d", "steps": [OPEN]}}], lambda a: True)
    assert wrong.startswith("Free plan") and "error" not in [s for s, _ in ui.seen]
    assert "Free plan" in routines.save_routine("a", [OPEN], "09:00")
    pro(5)
    assert "roz 09:00" in routines.save_routine("d", [OPEN], "9")


def test_after_pro_nothing_is_lost_and_the_first_three_work():
    pro(5)
    for n in "abcd":
        routines.save_routine(n, [OPEN])
    pro(0)
    assert routines.names() == "a, b, c, d"
    assert routines.expand([{"tool": "run_routine", "args": {"name": "c"}}]) == [OPEN]
    last = {"tool": "run_routine", "args": {"name": "d"}}
    assert routines.expand([last]) == [last] and "Free plan" in tools.execute(last)


def test_fourth_repeating_reminder_is_pro_but_one_time_ones_are_not():
    for n in "abc":
        routines.remind_every(n, 60)
    assert "Free plan" in routines.remind_every("d", 60)
    assert "20 minutes" in routines.remind("chai", 20)


def test_one_time_reminder_survives_a_restart_and_speaks_once():
    put(reminders=[{"text": "chai", "due": NOON.timestamp() - 5000, "every": 0}])
    assert routines.due(NOON) == (["Reminder: chai"], []) and routines.due(NOON) == ([], [])


def test_repeating_reminder_keeps_its_hours_and_never_catches_up():
    put(reminders=[water()])
    assert routines.due(NOON)[0] == ["Paani pi lo"] and routines.due(NOON)[0] == []
    assert routines.due(NOON + datetime.timedelta(minutes=60))[0] == ["Paani pi lo"]
    put(reminders=[water(due=NOON.timestamp() - 7200)])  # laptop was shut
    assert routines.due(NOON)[0] == []
    put(reminders=[water(start="13:00")])
    assert routines.due(NOON)[0] == []
    put(reminders=[water(start="22:00", end="13:00")])  # over midnight
    assert routines.due(NOON)[0] == ["Paani pi lo"]


def test_daily_routine_runs_once_and_only_near_its_time():
    daily = {"name": "subah", "steps": [OPEN], "at": "11:50", "ran": ""}
    put(routines=[daily])
    assert routines.due(NOON) == ([], [])  # free plan
    pro(5)
    assert routines.due(NOON)[1] == [("subah", [OPEN])] and routines.due(NOON)[1] == []
    put(routines=[{**daily, "at": "08:00"}])
    assert routines.due(NOON)[1] == []


def test_weekly_count_is_told_once():
    put(weeks={"2026-W53": {"open_app": 8, "youtube": 3}})
    said = routines.due(NOON)[0]
    assert len(said) == 1 and "11 kaam" in said[0] and routines.due(NOON)[0] == []


def test_broken_file_is_kept_aside():
    routines.FILE.write_text("{oops", encoding="utf-8")
    assert routines.names() == "none" and routines.FILE.with_suffix(".broken.json").exists()


def test_end_of_pro_is_announced_before_and_after_once_each():
    assert plan.news() == ""
    pro(10)
    assert plan.news() == ""
    pro(2)
    assert "2 din" in plan.news() and plan.news() == ""
    plan._write({**plan._read(), "until": "2020-01-01"})
    assert "khatam ho gaya" in plan.news() and plan.news() == ""


def test_plan_survives_no_internet_but_not_for_ever(monkeypatch):
    pro(300)
    monkeypatch.setattr(plan.keys, "keys", lambda name: ["ae-test"])

    def down(*a, **k):
        raise plan.requests.ConnectionError("no internet")
    monkeypatch.setattr(plan.requests, "get", down)
    plan.refresh("https://x")
    assert plan.days() == 300
    plan._write({**plan._read(), "asked": "2020-01-01"})
    assert plan.days() == 0


def test_sleeping_astra_only_speaks_one_time_reminders(ui):  # noqa: F811
    now = datetime.datetime.now().timestamp() - 1
    put(reminders=[water(due=now, start="00:00", end="23:59"), {"text": "chai", "due": now, "every": 0}])
    main.asleep.set()
    try:
        main.keep_time(FakeEars())
    finally:
        main.asleep.clear()
    assert ui.said == ["Reminder: chai"]


@pytest.mark.parametrize("state", list(orb.COLORS))
def test_her_face_is_there_in_every_state(state):
    im = orb.badge(state, 7.7, 1.0, 1).convert("L")
    assert im.crop((20, 20, 60, 50)).getextrema()[1] > 120

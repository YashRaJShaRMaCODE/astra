"""Routines (one line, several jobs), reminders that survive a restart, and the count of what she did this week."""
import datetime
import json
import re
import threading
import time
from pathlib import Path

import plan

FILE = Path(__file__).parent / "data" / "routines.json"
OWN = {"save_routine", "run_routine", "forget_routine", "remind", "remind_every", "stop_reminder", "my_day", "my_week"}
LATE = 30 * 60  # a daily routine missed by more than this (laptop was off) waits for tomorrow
lock = threading.RLock()


def load():
    try:
        d = json.loads(FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        d = {}
    except ValueError:  # half-written or edited by hand: keep the old file, start clean
        FILE.replace(FILE.with_suffix(".broken.json"))
        d = {}
    return {"routines": [], "reminders": [], "weeks": {}, **d}


def save(d):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(FILE)


def same(a, b):
    return " ".join(str(a).lower().split()) == " ".join(str(b).lower().split())


def find(items, key, want):
    """The item called that; else the only one whose name contains it."""
    exact = [i for i in items if same(i[key], want)]
    near = [i for i in items if str(want).strip() and str(want).lower().strip() in i[key].lower()]
    return exact[0] if exact else near[0] if len(near) == 1 else None


def clock(text):
    """Turn "9", "09:30" or "21:15" into "HH:MM"; anything else raises."""
    h, m = re.fullmatch(r"\s*(\d{1,2})(?::(\d{2}))?\s*", str(text)).groups()
    return f"{datetime.time(int(h), int(m or 0)):%H:%M}"


# --- what she can be asked to do (registered in tools.py) ---
def save_routine(name, steps, at=""):
    from tools import TOOLS, tool_name
    steps = [{"tool": tool_name(s), "args": s.get("args") or {}} for s in steps][:12]
    bad = [s["tool"] for s in steps if s["tool"] not in TOOLS or s["tool"] in OWN]
    if bad or not steps:
        return f"Routine ke liye sahi kaam nahi mila: {', '.join(bad) or 'khaali'}"
    at = clock(at) if at else ""
    with lock:
        d = load()
        old = [r for r in d["routines"] if same(r["name"], name)]
        if (no := plan.limit("routines", len(d["routines"]) - len(old))) or (at and (no := plan.limit("timed", 0))):
            return no
        # A time that has already gone today starts tomorrow.
        ran = str(datetime.date.today()) if at and at <= f"{datetime.datetime.now():%H:%M}" else ""
        d["routines"] = [r for r in d["routines"] if r not in old] + [{"name": str(name).strip()[:60], "steps": steps, "at": at, "ran": ran}]
        save(d)
    return f"Routine '{name}' yaad kar liya: {len(steps)} kaam" + (f", roz {at} baje" if at else "")


def run_routine(name):
    """Only reached when expand() could not swap in the steps."""
    hit = find(load()["routines"], "name", name)
    return f"Free plan mein pehle {plan.FREE['routines']} routine chalte hain. {hit['name']} save hai, Pro pe chalega." if hit else f"{name} naam ka routine nahi mila"


def forget_routine(name):
    return _drop("routines", "name", name, "routine")


def remind(text, minutes):
    minutes = float(minutes)
    with lock:
        d = load()
        d["reminders"].append({"text": text, "due": time.time() + minutes * 60, "every": 0})
        save(d)
    return f"I'll remind you in {minutes:g} minutes"


def remind_every(text, minutes, start="09:00", end="21:00"):
    minutes, start, end = max(5.0, float(minutes)), clock(start), clock(end)
    with lock:
        d = load()
        old = [r for r in d["reminders"] if r["every"] and same(r["text"], text)]
        if no := plan.limit("reminders", sum(1 for r in d["reminders"] if r["every"]) - len(old)):
            return no
        d["reminders"] = [r for r in d["reminders"] if r not in old] + [
            {"text": text, "due": time.time() + minutes * 60, "every": minutes, "start": start, "end": end}]
        save(d)
    return f"Har {minutes:g} minute pe yaad dilaungi: {text} ({start} se {end})"


def stop_reminder(text):
    return _drop("reminders", "text", text, "reminder")


def _drop(kind, key, want, label):
    with lock:
        d = load()
        item = find(d[kind], key, want)
        if not item:
            return f"{want} naam ka {label} nahi mila"
        d[kind].remove(item)
        save(d)
    return f"{label.capitalize()} hata diya: {item[key]}"


def my_day():
    """Everything saved, in words she can read out."""
    d = load()
    lines = [f"routine {r['name']}: {', '.join(s['tool'] for s in r['steps'])}" + (f" daily at {r['at']}" if r["at"] else "") for r in d["routines"]]
    lines += [f"reminder {r['text']}: " + (f"every {r['every']:g} minutes, {r['start']} to {r['end']}" if r["every"]
              else f"once at {datetime.datetime.fromtimestamp(r['due']):%H:%M}") for r in d["reminders"]]
    return "; ".join(lines + [plan.words()]) if lines else "Nothing saved yet. " + plan.words()


def my_week():
    return recap(load()["weeks"].get(week(), {})) or "Is hafte abhi tak koi kaam nahi"


# --- used by main.py and brain.py ---
def names():
    return ", ".join(r["name"] for r in load()["routines"]) or "none"


def expand(actions):
    """Put a routine's own steps in its place, so each step is checked and confirmed like any other action."""
    from tools import tool_name
    out, saved = [], load()["routines"]
    for a in actions:
        hit = find(saved, "name", (a.get("args") or {}).get("name", "")) if tool_name(a) == "run_routine" else None
        if hit and saved.index(hit) >= plan.allowed("routines"):
            hit = None
        out += [{"tool": s["tool"], "args": dict(s["args"])} for s in hit["steps"]] if hit else [a]
    return out


def week(day=None):
    y, w, _ = (day or datetime.date.today()).isocalendar()
    return f"{y}-W{w:02}"


def count(tool):
    """One more job done this week. Only the name of the job is kept, never what was said."""
    with lock:
        d = load()
        this = d["weeks"].setdefault(week(), {})
        this[tool] = this.get(tool, 0) + 1
        d["weeks"] = dict(sorted(d["weeks"].items())[-8:])
        save(d)


def recap(jobs):
    if not jobs:
        return ""
    top = sorted(jobs, key=jobs.get, reverse=True)[:3]
    return f"{sum(jobs.values())} kaam kiye, sabse zyada " + ", ".join(f"{t.replace('_', ' ')} {jobs[t]} baar" for t in top)


def due(now=None):
    """What has come due: ([things to say], [(routine name, steps)]). Each is handed out once."""
    now = now or datetime.datetime.now()
    stamp, hm, today, say, run = now.timestamp(), f"{now:%H:%M}", str(now.date()), [], []
    with lock:
        d = load()
        before = json.dumps(d)
        keep = []
        open_ = plan.allowed("reminders")
        for r in d["reminders"]:
            if r["due"] > stamp:
                keep.append(r)
            elif not r["every"]:
                say.append(f"Reminder: {r['text']}")
            else:  # never catches up on ones missed while the laptop was off: the next one is a full gap away
                inside = r["start"] <= hm <= r["end"] if r["start"] <= r["end"] else hm >= r["start"] or hm <= r["end"]
                late = stamp - r["due"] > 120
                if inside and not late and sum(1 for k in d["reminders"][:d["reminders"].index(r)] if k["every"]) < open_:
                    say.append(r["text"])
                keep.append({**r, "due": stamp + r["every"] * 60})
        d["reminders"] = keep
        for r in d["routines"] if plan.allowed("timed") else []:
            if r["at"] and r["ran"] != today and hm >= r["at"]:
                r["ran"] = today
                if stamp - datetime.datetime.combine(now.date(), datetime.time.fromisoformat(r["at"])).timestamp() <= LATE:
                    run.append((r["name"], [{"tool": s["tool"], "args": dict(s["args"])} for s in r["steps"]]))
        last = week(now.date() - datetime.timedelta(days=7))
        if hm >= "10:00" and d.get("told") != last and sum(d["weeks"].get(last, {}).values()) >= 10:
            d["told"] = last
            say.append("Pichhle hafte maine tumhare " + recap(d["weeks"][last]) + ".")
        if json.dumps(d) != before:
            save(d)
    return say, run

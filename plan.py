"""Free or Pro. The Aether account decides; this file only remembers the last answer and says it in plain words."""
import datetime
import json
from pathlib import Path

import requests

import keys

FILE = Path(__file__).parent / "data" / "plan.json"
FREE = {"routines": 3, "reminders": 3, "timed": 0}  # everything else she does is free, without a limit
MANY = 1000
GRACE = 14  # days the last answer still counts when Aether can't be reached


def _read():
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write(d):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(d), encoding="utf-8")


def refresh(url):
    """Ask Aether which plan this key has. No key, no internet or an old server: keep what we knew."""
    for key in keys.keys("AETHER_API_KEY")[:1]:
        try:
            r = requests.get(f"{url.rstrip('/')}/v1/plan", headers={"Authorization": f"Bearer {key}"}, timeout=10)
            r.raise_for_status()
            p = r.json()
            _write({**_read(), "until": str(p["until"] or "")[:10], "trial": bool(p["trial"]), "page": str(p["page"]),
                    "asked": str(datetime.date.today())})
        except (requests.RequestException, ValueError, KeyError) as e:
            print("plan:", e, flush=True)


def days():
    """Days of Pro left, today included; 0 on the free plan."""
    p, today = _read(), datetime.date.today()
    try:
        if (today - datetime.date.fromisoformat(p["asked"])).days > GRACE:
            return 0
        return max(0, (datetime.date.fromisoformat(p["until"]) - today).days + 1)
    except (KeyError, ValueError):
        return 0


def allowed(kind):
    return MANY if days() else FREE[kind]


def limit(kind, have):
    """Empty if one more fits, else what to say. Nothing already saved is ever deleted."""
    if have < allowed(kind):
        return ""
    what = {"routines": "3 routine ho gaye", "reminders": "3 baar-baar wale reminder ho gaye", "timed": "time pe apne aap chalne wala routine nahi hai"}
    return f"Free plan mein {what[kind]}. Koi ek hata do, ya Pro lo: orb pe right-click karke My plan."


def words():
    n = days()
    if not n:
        return "Plan: free"
    return f"Plan: Pro{' trial' if _read().get('trial') else ''}, {n} days left"


def news():
    """Said once when a plan is about to end and once when it has, so a limit is never a surprise."""
    p, n = _read(), days()
    if not p.get("until"):
        return ""
    step = "ended" if not n else "soon" if n <= 3 else ""
    if not step or p.get("told") == step + p["until"]:
        return ""
    _write({**p, "told": step + p["until"]})
    if step == "soon":
        return f"Tumhara Pro {n} din mein khatam hoga. Uske baad 3 routine aur 3 reminder free chalte rahenge, baaki save rahenge."
    return "Tumhara Pro khatam ho gaya. 3 routine aur 3 reminder free chal rahe hain. Baaki save hain, delete nahi hue."


def page():
    return _read().get("page", "")

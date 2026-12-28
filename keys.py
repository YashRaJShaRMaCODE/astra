"""API keys with backups: AETHER_API_KEY, GROQ_API_KEY, GROQ_API_KEY_2, ... are tried in order; a daily budget stops runaway spend."""
import datetime
import json
import os
from pathlib import Path

import requests

PREFIXES = ("AETHER_API_KEY", "GROQ_API_KEY", "DEEPGRAM_API_KEY")
USAGE = Path(__file__).parent / "data" / "usage.json"


def load_user_keys():
    """Pick up keys saved in Windows env vars even if this process started before they were set."""
    import winreg
    places = [(winreg.HKEY_CURRENT_USER, "Environment"),
              (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")]
    for hive, path in places:
        with winreg.OpenKey(hive, path) as k:
            for i in range(winreg.QueryInfoKey(k)[1]):
                name, value, _ = winreg.EnumValue(k, i)
                if name.upper().startswith(PREFIXES):
                    os.environ.setdefault(name.upper(), value)


def keys(prefix):
    """All keys for a service: PREFIX, PREFIX_2, PREFIX_3 ..."""
    return [os.environ[n] for n in sorted(os.environ) if n == prefix or n.startswith(prefix + "_")]


def spend(kind, limit):
    """Count one call of `kind` today; False once today's limit is reached (then use local models)."""
    today = str(datetime.date.today())
    try:
        u = json.loads(USAGE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        u = {}
    if u.get("day") != today:
        u = {"day": today}
    if u.get(kind, 0) >= limit:
        return False
    u[kind] = u.get(kind, 0) + 1
    USAGE.parent.mkdir(exist_ok=True)
    USAGE.write_text(json.dumps(u), encoding="utf-8")
    return True


def post(prefix, url, auth="Bearer", **kw):
    """POST with each key in turn; moves to the next key on rate-limit/auth errors."""
    err, extra = None, kw.pop("headers", {})
    for key in keys(prefix):
        try:
            r = requests.post(url, headers={"Authorization": f"{auth} {key}", **extra}, **kw)
            if r.status_code in (401, 403, 429):
                err = requests.HTTPError(f"{r.status_code} on {prefix}", response=r)
                continue
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            err = e
    raise err or requests.RequestException(f"no {prefix} keys")

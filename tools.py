"""Actions Nova can take on the laptop. RISKY tools need a spoken "yes" first."""
import datetime
import os
import subprocess
import threading
import urllib.parse
import webbrowser
from pathlib import Path

APPS = {
    "chrome": "chrome", "browser": "chrome", "edge": "msedge", "vscode": "code",
    "vs code": "code", "code": "code", "notepad": "notepad", "calculator": "calc",
    "explorer": "explorer", "file explorer": "explorer", "files": "explorer",
    "settings": "ms-settings:", "camera": "microsoft.windows.camera:", "spotify": "spotify:", "terminal": "wt",
    "task manager": "taskmgr", "paint": "mspaint", "word": "winword", "excel": "excel",
}
RISKY = {"run_command", "close_app", "lock_pc", "shutdown", "restart_pc"}


def _keys():
    import pyautogui  # lazy: heavy import, only when typing/keys needed
    return pyautogui


def open_app(name):
    target = APPS.get(name.lower().strip(), name)
    subprocess.Popen(f'start "" {target}', shell=True)
    return f"Opened {name}"


def open_url(url):
    webbrowser.open(url if "://" in url else "https://" + url)
    return f"Opened {url}"


def web_search(query):
    webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote(query))
    return f"Searched {query}"


def youtube(query):
    """Search YouTube and start the top video playing (falls back to the results page)."""
    url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(query)
    try:
        import re

        import requests
        vid = re.search(r'"videoId":"([\w-]{11})"', requests.get(url, timeout=8, headers={"Accept-Language": "en"}).text)
        if vid:
            webbrowser.open(f"https://www.youtube.com/watch?v={vid.group(1)}")
            return f"Playing {query} on YouTube"
    except Exception:  # offline or YouTube changed -> results page
        vid = None
    webbrowser.open(url)
    return f"YouTube results for {query}"


def lookup(query):
    """Facts from Wikipedia's official API (no key): top matches' intro text."""
    import requests
    r = requests.get("https://en.wikipedia.org/w/api.php", timeout=8, headers={"User-Agent": "voice-buddy/1.0"},
                     params={"action": "query", "generator": "search", "gsrsearch": query, "gsrlimit": 2,
                             "prop": "extracts", "exintro": 1, "explaintext": 1, "exsentences": 4, "format": "json"})
    pages = sorted((r.json().get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 9))
    return " | ".join(f"{p['title']}: {p.get('extract', '')}" for p in pages)[:1200] or f"Nothing found for {query}"


def calc(expression):
    """Exact arithmetic: + - * / ** % and brackets only."""
    import ast
    import operator as op
    ops = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv, ast.Pow: op.pow,
           ast.Mod: op.mod, ast.USub: op.neg, ast.FloorDiv: op.floordiv}

    def ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp | ast.UnaryOp) and type(n.op) in ops:
            return ops[type(n.op)](*(ev(x) for x in ((n.left, n.right) if isinstance(n, ast.BinOp) else (n.operand,))))
        raise ValueError("only numbers and + - * / ** %")
    value = ev(ast.parse(expression.replace("x", "*").replace("^", "**"), mode="eval").body)
    return f"{expression} = {round(value, 6):,}"


def weather(city=""):
    import requests
    return requests.get(f"https://wttr.in/{city}?format=%l:+%C+%t,+feels+%f,+humidity+%h", timeout=8).content.decode("utf-8").strip()


def type_text(text):
    _keys().write(text, interval=0.01)
    return "Typed it"


def press_keys(keys):
    _keys().hotkey(*[k.strip() for k in keys.split("+")])
    return f"Pressed {keys}"


def volume(direction, steps=5):
    key = {"up": "volumeup", "down": "volumedown", "mute": "volumemute"}[direction]
    _keys().press(key, presses=1 if direction == "mute" else int(steps))
    return f"Volume {direction}"


def media(action):
    """System media keys: work for Spotify, YouTube, any player."""
    key = {"play": "playpause", "pause": "playpause", "toggle": "playpause", "stop": "playpause",
           "next": "nexttrack", "previous": "prevtrack"}[action]
    _keys().press(key)
    return f"Media {action}"


def brightness(direction="down", percent=None):
    """Screen brightness via WMI (laptop panels)."""
    level = percent if percent is not None else (30 if direction == "down" else 90)
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,{int(level)})"],
                   check=False, capture_output=True)
    return f"Brightness {level}%"


def screenshot():
    path = Path.home() / "Pictures" / f"nova_{datetime.datetime.now():%Y%m%d_%H%M%S}.png"
    _keys().screenshot(str(path))
    return f"Saved screenshot to {path.name}"


def note(text, notes_file="~/Documents/nova_notes.md"):
    path = Path(os.path.expanduser(notes_file))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(f"- {datetime.datetime.now():%Y-%m-%d %H:%M} {text}\n")
    return "Note saved"


def remind(text, minutes, notify=print):
    threading.Timer(float(minutes) * 60, notify, args=(f"Reminder: {text}",)).start()
    return f"I'll remind you in {minutes} minutes"


def run_command(command):
    out = subprocess.run(["powershell", "-NoProfile", "-Command", command],
                         capture_output=True, text=True, timeout=60, check=False)
    return (out.stdout or out.stderr or "Done").strip()[:300]


def close_app(name):
    exe = str(APPS.get(name.lower().strip(), name))
    subprocess.run(["taskkill", "/IM", f"{exe.rstrip(':')}.exe", "/F"], capture_output=True, check=False)
    return f"Closed {name}"


def lock_pc():
    subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"], check=False)
    return "Locked"


def shutdown():
    subprocess.run(["shutdown", "/s", "/t", "30"], check=False)
    return "Shutting down in 30 seconds"


def _ps(cmd):
    out = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=30, check=False)
    return (out.stdout or out.stderr).strip()


def take_photo():
    """Click a webcam photo directly (no app needed), save to Pictures/Camera Roll and show it."""
    import time

    import cv2
    cam = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    try:
        for _ in range(15):  # let exposure settle
            ok, frame = cam.read()
            time.sleep(0.05)
    finally:
        cam.release()
    if not ok:
        return "Camera nahi mila ya koi aur app use kar raha hai"
    folder = Path.home() / "Pictures" / "Camera Roll"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"aria_{datetime.datetime.now():%Y%m%d_%H%M%S}.jpg"
    cv2.imwrite(str(path), frame)
    os.startfile(path)
    return f"Photo clicked: {path.name}"


def system_status():
    return _ps("$b=(Get-CimInstance Win32_Battery);$o=Get-CimInstance Win32_OperatingSystem;"
               "$c=(Get-CimInstance Win32_Processor).LoadPercentage;"
               "'Battery '+$b.EstimatedChargeRemaining+'% '+('charging' * ($b.BatteryStatus -eq 2))+"
               "', CPU '+$c+'%, RAM free '+[math]::Round($o.FreePhysicalMemory/1MB,1)+' GB'")


FOLDERS = {"downloads": "Downloads", "documents": "Documents", "desktop": "Desktop", "pictures": "Pictures",
           "photos": "Pictures", "music": "Music", "videos": "Videos", "camera roll": "Pictures/Camera Roll"}


def open_path(name):
    """Open a known folder, a full path, or the first file/folder under home matching the name."""
    key = name.lower().replace(" folder", "").strip()
    home = Path.home()
    path = next((p for p in (home / FOLDERS.get(key, "_"), home / "OneDrive" / FOLDERS.get(key, "_"), Path(name))
                 if p.exists()), None)
    if path is None:
        path = next(home.rglob(f"*{name}*"), None)
    if path is None:
        return f"{name} nahi mila"
    os.startfile(path)
    return f"Opened {path.name}"


def wifi(state="off"):
    if state == "off":
        return _ps("netsh wlan disconnect") or "Wi-Fi off"
    prof = _ps("(netsh wlan show profiles) -match 'All User Profile' | % { ($_ -split ':',2)[1].Trim() } | select -First 1")
    return _ps(f'netsh wlan connect name="{prof}"') or "Wi-Fi on"


def sleep_pc():
    subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
    return "Sleeping"


def restart_pc():
    subprocess.run(["shutdown", "/r", "/t", "30"], check=False)
    return "Restarting in 30 seconds"


TOOLS = {f.__name__: f for f in (open_app, open_url, web_search, lookup, calc, weather, youtube, type_text, press_keys,
                                 volume, media, brightness, screenshot, note, remind, run_command, close_app,
                                 lock_pc, shutdown, take_photo, system_status, open_path, wifi, sleep_pc, restart_pc)}

TOOL_DOCS = """open_app(name) | open_url(url) | web_search(query) - opens Google | lookup(query) - Wikipedia facts so YOU can answer aloud | calc(expression) - exact math | weather(city) | youtube(query) - searches AND plays top video; any song/artist request
type_text(text) - types into the focused window | press_keys(keys) e.g. "ctrl+s"
volume(direction: up|down|mute, steps)
brightness(direction: up|down, percent) | media(action: play|pause|next|previous) - control music/videos, band/stop/ruko (also "गाना बंद करो") -> pause (never volume mute), chalao/play -> play, agla/next -> next, pichhla -> previous | screenshot() | note(text) | remind(text, minutes)
run_command(command) - PowerShell; use it for ANY laptop task no other tool covers (files, settings, wifi, bluetooth, brightness, apps) [needs permission] | close_app(name) [needs permission]
lock_pc() | shutdown() | restart_pc() | sleep_pc()
take_photo() - clicks a webcam photo | open_app("camera") - just opens camera | system_status() - battery, CPU, RAM | open_path(name) - folders like downloads/documents or any file by name | wifi(state: on|off)"""


def execute(action, **extra):
    """Run one {"tool":..., "args":{...}} action. Returns a short result string."""
    fn = TOOLS.get(action.get("tool"))
    if not fn:
        return f"Unknown tool {action.get('tool')}"
    args = dict(action.get("args") or {})
    for k, v in extra.items():
        if k in fn.__code__.co_varnames:
            args.setdefault(k, v)
    try:
        return fn(**args)
    except Exception as e:  # report, never crash the assistant
        return f"{action['tool']} failed: {e}"

"""Actions Astra can take on the laptop. RISKY tools need a spoken "yes" first."""
import datetime
import os
import re
import subprocess
import threading
import time
import urllib.parse
import webbrowser
from pathlib import Path

import sound
from routines import forget_routine, my_day, my_week, remind, remind_every, run_routine, save_routine, stop_reminder

APPS = {
    "chrome": "chrome", "browser": "chrome", "edge": "msedge", "vscode": "code",
    "vs code": "code", "code": "code", "notepad": "notepad", "calculator": "calc",
    "explorer": "explorer", "file explorer": "explorer", "files": "explorer",
    "settings": "ms-settings:", "camera": "microsoft.windows.camera:", "spotify": "spotify:", "terminal": "wt",
    "task manager": "taskmgr", "paint": "mspaint", "word": "winword", "excel": "excel",
}
RISKY = {"run_command", "whatsapp", "close_app", "lock_pc", "shutdown", "restart_pc"}


def _keys():
    import pyautogui  # lazy: heavy import, only when typing/keys needed
    return pyautogui


def open_app(name):
    target = APPS.get(name.lower().strip(), name)
    if not re.fullmatch(r"[\w .:+()-]+", target):  # anything else could smuggle a command past the spoken "yes"
        return f"I can't open {name}"
    subprocess.Popen(f'start "" "{target}"', shell=True)
    return f"Opened {name}"


CHROME_DATA = Path(os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\User Data"))
CHROME_EXE = next((p for p in (Path(os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe")),
                               Path(os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")))
                   if p.exists()), None)
DEFAULT_PROFILE = "Default"  # main.py overrides from config "chrome_profile"


def chrome_profiles():
    """{folder: display name} of every Chrome profile."""
    import json
    try:
        cache = json.loads((CHROME_DATA / "Local State").read_text(encoding="utf-8"))["profile"]["info_cache"]
        return {k: v.get("name", k) for k, v in cache.items()}
    except (OSError, ValueError, KeyError):
        return {}


def _browse(url, profile=""):
    """Open url in Chrome with the chosen profile (display name or folder); his personal profile by default."""
    profs = chrome_profiles()
    folder = next((k for k, v in profs.items() if profile and profile.lower() in (k.lower(), v.lower())), DEFAULT_PROFILE)
    if CHROME_EXE:
        subprocess.Popen([str(CHROME_EXE), f"--profile-directory={folder}", url])
    else:
        webbrowser.open(url)


def open_url(url, profile="", background=False):
    if background:
        _background(urllib.parse.urlparse(url if "://" in url else "https://" + url).netloc.removeprefix("www.").split(".")[0])
    full = urllib.parse.urlparse(url if "://" in url else "https://" + url)
    if not profile and full.path in ("", "/") and not full.query:  # just the site: show the tab that is already there
        same = find_tabs(site(full.netloc))
        if same and show_tab(same[0]):
            return f"{url} pehle se khula tha, wahi tab dikhaya"
    _browse(full.geturl(), profile)
    return f"Opened {url} in a new tab"


def site(host):
    """mail.google.com -> gmail, www.youtube.com -> youtube: the word a tab title carries."""
    special = {"mail.google.com": "gmail", "web.whatsapp.com": "whatsapp", "docs.google.com": "google docs", "drive.google.com": "google drive"}
    parts = host.lower().split(":")[0].removeprefix("www.").split(".")
    return special.get(".".join(parts), parts[0] if len(parts) < 3 else parts[-2])


def tabs():
    """Open Chrome/Edge tabs, the window in front first: [{"title", "tab", "window", "current"}]. Private windows are left out."""
    import uiautomation as ui

    found = []

    def walk(node, win, depth=0):
        for child in node.GetChildren():
            if child.ControlType == ui.ControlType.TabItemControl:
                title = re.sub(r" - (Audio (playing|muted)|Memory usage|Part of group).*$", "", child.Name)
                found.append({"title": title, "tab": child, "window": win, "current": bool(child.GetSelectionItemPattern().IsSelected)})
            elif depth < 14 and child.ControlType != ui.ControlType.DocumentControl:  # never walk through the page itself
                walk(child, win, depth + 1)

    with ui.UIAutomationInitializerInThread():
        for win in ui.GetRootControl().GetChildren():  # top-level windows come front to back
            if win.ClassName == "Chrome_WidgetWin_1" and re.search(r"(Google Chrome|Microsoft.? Edge)", win.Name) and not re.search("Incognito|InPrivate", win.Name):
                walk(win, win)
    return found


def find_tabs(name):
    want = re.findall(r"\w+", name.lower())
    try:
        return [t for t in tabs() if want and all(w in t["title"].lower() for w in want)]
    except Exception as e:
        print("tabs:", e, flush=True)
        return []


def show_tab(t):
    """Bring a tab to the front; True only when it really is there, so keys never land in another window."""
    import uiautomation as ui
    with ui.UIAutomationInitializerInThread():
        t["window"].SetActive()
        t["tab"].GetSelectionItemPattern().Select()
        time.sleep(0.3)
        return ui.GetForegroundWindow() == t["window"].NativeWindowHandle and bool(t["tab"].GetSelectionItemPattern().IsSelected)


def tab(action, name=""):
    """focus|close one browser tab by a word from its title; close with name "front" closes the tab being looked at."""
    if name.lower() in ("", "front", "this", "ye", "ise", "current"):
        hits = [t for t in tabs() if t["current"]][:1]
    else:
        hits = find_tabs(name)
    if not hits:
        return f"{name or 'Browser'} tab nahi mila"
    if action == "close" and len(hits) > 1:
        return f"{len(hits)} tab milte hain, kaunsa band karu: " + " | ".join(t["title"][:40] for t in hits[:5])
    if not show_tab(hits[0]):
        return "Tab samne nahi mila"
    if action == "close":
        _keys().hotkey("ctrl", "w")
        return f"Closed tab {hits[0]['title'][:40]}"
    return f"Showing tab {hits[0]['title'][:40]}"


def web_search(query, profile=""):
    _browse("https://www.google.com/search?q=" + urllib.parse.quote(query), profile)
    return f"Searched {query}"


def _background(title, wait=5):
    """Minimise a window once it has opened, so the task keeps running out of the way."""
    threading.Timer(wait, lambda: window("minimize", title)).start()


def youtube(query, profile="", background=False):
    """Search YouTube and start the top video playing (falls back to the results page)."""
    if background:
        _background("YouTube")
    url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(query)
    try:
        import re

        import requests
        vid = re.search(r'"videoId":"([\w-]{11})"', requests.get(url, timeout=8, headers={"Accept-Language": "en"}).text)
        if vid:
            _play(f"https://www.youtube.com/watch?v={vid.group(1)}", profile, background)
            return f"Playing {query} on YouTube"
    except Exception:  # offline or YouTube changed -> results page
        vid = None
    _browse(url, profile)
    return f"YouTube results for {query}"


def _play(url, profile, background):
    """Play in the YouTube tab that is already open instead of piling up new ones."""
    old = [] if profile or background else find_tabs("youtube")
    if old and show_tab(old[0]):
        k = _keys()
        k.hotkey("ctrl", "l")
        k.write(url)
        k.press("enter")
    else:
        _browse(url, profile)


def youtube_search(query, profile=""):
    """Search inside the YouTube tab that's already open (results list, nothing auto-plays); opens results if none."""
    old = find_tabs("youtube")
    if old and show_tab(old[0]):
        k = _keys()
        time.sleep(0.4)
        k.press("esc")
        k.press("/")  # YouTube's own shortcut: focus the search box
        k.hotkey("ctrl", "a")
        type_text(query)
        k.press("enter")
        return f"Searched {query} on YouTube"
    _browse("https://www.youtube.com/results?search_query=" + urllib.parse.quote(query), profile)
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
    _keys().write(text, interval=0.01) if text.isascii() else _paste(text)
    return "Typed it"


def press_keys(keys):
    _keys().hotkey(*[k.strip() for k in keys.split("+")])
    return f"Pressed {keys}"


def volume(direction, steps=5):
    key = {"up": "volumeup", "down": "volumedown", "mute": "volumemute"}[direction]
    _keys().press(key, presses=1 if direction == "mute" else int(steps))
    return f"Volume {direction}"


def media(action):
    """System media keys: work for Spotify, YouTube, any player. Play and pause share one key, so look before pressing."""
    on = sound.playing()
    if on is False and action in ("pause", "stop"):
        return "Pehle se ruka hua hai"
    if on and action == "play":
        return "Pehle se chal raha hai"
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
    path = Path.home() / "Pictures" / f"astra_{datetime.datetime.now():%Y%m%d_%H%M%S}.png"
    _keys().screenshot(str(path))
    return f"Saved screenshot to {path.name}"


def note(text, notes_file="~/Documents/astra_notes.md"):
    path = Path(os.path.expanduser(notes_file))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(f"- {datetime.datetime.now():%Y-%m-%d %H:%M} {text}\n")
    return "Note saved"


def run_command(command):
    out = subprocess.run(["powershell", "-NoProfile", "-Command", command],
                         capture_output=True, text=True, timeout=60, check=False)
    return (out.stdout or out.stderr or "Done").strip()[:300]


# Process names where they differ from how the app is opened (Store apps especially).
PROCS = {"camera": "WindowsCamera", "settings": "SystemSettings", "spotify": "Spotify", "terminal": "WindowsTerminal",
         "calculator": "CalculatorApp", "calc": "CalculatorApp", "photos": "Photos", "browser": "chrome"}


def close_app(name):
    key = name.lower().strip()
    exe = PROCS.get(key) or str(APPS.get(key, name)).rstrip(":")
    ok = subprocess.run(["taskkill", "/IM", f"{exe}.exe", "/F"], capture_output=True, check=False).returncode == 0
    return f"Closed {name}" if ok else f"{name} khula hi nahi tha"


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
    path = folder / f"astra_{datetime.datetime.now():%Y%m%d_%H%M%S}.jpg"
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


RUNS = {".exe", ".bat", ".cmd", ".com", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".hta", ".msi", ".scr", ".lnk", ".url", ".reg", ".cpl", ".jar", ".py", ".pyw"}


def open_path(name):
    """Open a known folder, a full path, or the first file/folder under home matching the name."""
    key = name.lower().replace(" folder", "").strip()
    home = Path.home()
    path = next((p for p in (home / FOLDERS.get(key, "_"), home / "OneDrive" / FOLDERS.get(key, "_"), Path(name))
                 if not str(p).startswith("\\\\") and p.exists()), None)
    if path is None:
        path = next(home.rglob(f"*{name}*"), None)
    if path is None:
        return f"{name} nahi mila"
    if path.suffix.lower() in RUNS:  # a program is not a document; network shares are skipped above
        return f"I won't run {path.name}"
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


def web_answer(question):
    """Live internet answer (news, prices, scores, anything recent) via Groq's free browser search."""
    import keys
    r = keys.post("GROQ_API_KEY", "https://api.groq.com/openai/v1/chat/completions", timeout=60,
                  json={"model": "openai/gpt-oss-120b", "tools": [{"type": "browser_search"}],
                        "messages": [{"role": "user", "content": f"{question}\nAnswer in 2-3 short factual sentences."}]})
    import re
    return re.sub(r"【[^】]*】", "", r.json()["choices"][0]["message"]["content"]).strip()[:600]


def news(topic=""):
    """Top headlines from Google News RSS (no key)."""
    import re

    import requests
    url = "https://news.google.com/rss" + ("/search" if topic else "")
    params = {"hl": "en-IN", "gl": "IN", "ceid": "IN:en", **({"q": topic} if topic else {})}
    titles = re.findall(r"<item><title>(.*?)</title>", requests.get(url, params=params, timeout=10).text)
    return " | ".join(t.rsplit(" - ", 1)[0] for t in titles[:5]) or "No news found"


def read_screen():
    """Text currently on screen (Windows' built-in OCR) so you can explain, summarise or answer about it."""
    import winocr
    return winocr.recognize_pil_sync(_keys().screenshot(), "en")["text"][:1500] or "Screen pe text nahi mila"


def _vision(prompt):
    """Ask a vision model (Aether, then Groq) about the current screen. Returns (answer or None, screen size)."""
    import base64
    import io

    import keys
    shot = _keys().screenshot()
    size = shot.size
    shot.thumbnail((1280, 1280))
    buf = io.BytesIO()
    shot.convert("RGB").save(buf, "JPEG", quality=80)
    msg = [{"role": "user", "content": [{"type": "text", "text": prompt}, {"type": "image_url", "image_url": {
        "url": "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()}}]}]
    for prefix, url, model in (("AETHER_API_KEY", "https://aether-yrs.vercel.app/v1/chat/completions", "aether-vision"),
                               ("GROQ_API_KEY", "https://api.groq.com/openai/v1/chat/completions", "qwen/qwen3.8-27b")):
        if keys.keys(prefix):
            try:
                return keys.post(prefix, url, timeout=40, json={"model": model, "messages": msg}).json()["choices"][0]["message"]["content"], size
            except Exception as e:
                print("vision fallback:", prefix, e, flush=True)
    return None, size


def look(question="What is on the screen?"):
    """Show the screen to a vision model so she understands icons, images and layout, not just text."""
    answer, _ = _vision(question + " Answer in 1-3 short sentences.")
    return answer[:800] if answer else read_screen()


def locate(target):
    """Screen (x, y) of a control in the front window whose accessible name matches (icons and buttons without
    visible text included), via Windows UI Automation, the same tree screen readers use. None if not found."""
    import uiautomation as uia
    want = target.lower().strip()
    for ctrl, _depth in uia.WalkControl(uia.GetForegroundControl(), maxDepth=25):
        name = (ctrl.Name or "").lower()
        if want in name and ctrl.IsEnabled and not ctrl.IsOffscreen:
            r = ctrl.BoundingRectangle
            if r.width() > 0:
                return r.xcenter(), r.ycenter()
    return None


def clipboard():
    """Whatever he copied (Ctrl+C), so you can summarise/translate/reply to it."""
    import pyperclip
    return pyperclip.paste()[:1500] or "Clipboard khaali hai"


def whatsapp(name, message):
    """Send a WhatsApp message via the desktop app: search the chat by name, type, send."""
    import time
    os.startfile("whatsapp:")
    time.sleep(4)
    k = _keys()
    k.hotkey("ctrl", "f")
    time.sleep(0.5)
    k.write(name, interval=0.03)
    time.sleep(1.5)
    k.press("down")
    k.press("enter")
    time.sleep(1)
    _paste(message)
    k.press("enter")
    return f"Message sent to {name}"


def _paste(text):
    """Type any language (Hindi too) by pasting; pyautogui.write only does ASCII."""
    import pyperclip
    pyperclip.copy(text)
    _keys().hotkey("ctrl", "v")


def email(to, subject, body):
    """Open a ready Gmail compose window; he presses Send himself."""
    q = urllib.parse.urlencode({"view": "cm", "to": to, "su": subject, "body": body})
    _browse("https://mail.google.com/mail/?" + q)
    return "Email draft ready in Gmail"


def window(action, name=""):
    """focus|minimize|maximize|close a window whose title contains name; minimize_all shows the desktop."""
    import pygetwindow
    if action == "minimize_all":
        _keys().hotkey("win", "d")
        return "Desktop"
    if name.lower() in ("front", "this", "ye", "ise"):  # the window they're looking at, never Astra's own orb
        front = pygetwindow.getActiveWindow()
        wins = [w for w in [front, *pygetwindow.getAllWindows()] if w and w.title.strip() and w.visible
                and w.title not in ("Astra", "Program Manager", "Settings", "Windows Input Experience")][:1]
    else:
        wins = [w for w in pygetwindow.getAllWindows() if name.lower() in w.title.lower() and w.title]
    if not wins:
        return f"{name} window nahi mili"
    w = wins[0]
    {"focus": lambda: (w.restore() if w.isMinimized else None, w.activate()), "minimize": w.minimize,
     "maximize": w.maximize, "close": w.close}[action]()
    return f"{action} {w.title[:40]}"


def click(text, double=False):
    """Click the on-screen word or button whose text matches. Looks in the window in front first
    (Windows OCR, then the accessibility tree), and only then anywhere else on screen."""
    import pygetwindow
    import winocr
    k, want = _keys(), text.lower().strip()
    f = pygetwindow.getActiveWindow()
    lines = [ln for ln in winocr.recognize_pil_sync(k.screenshot(), "en")["lines"] if want in ln["text"].lower()]

    def spot(line):
        w = next((w for w in line["words"] if want.split()[0] in w["text"].lower()), line["words"][0])["bounding_rect"]
        return w["x"] + w["width"] / 2, w["y"] + w["height"] / 2

    inside = [ln for ln in lines if f and f.left <= spot(ln)[0] <= f.right and f.top <= spot(ln)[1] <= f.bottom]
    target = (spot(inside[0]) if inside else None) or locate(text) or (spot(lines[0]) if lines else None)
    if not target:
        return f"'{text}' screen pe nahi dikha"
    _glide(k, *target)
    k.click(clicks=2 if double else 1)
    return f"Clicked {text}"


def _glide(k, x, y):
    """Move the pointer visibly to the target first, so they can see what she is about to click."""
    k.moveTo(x, y, duration=0.35, tween=k.easeOutQuad)
    time.sleep(0.15)


def scroll(direction="down", amount=5):
    _keys().scroll((-1 if direction == "down" else 1) * 120 * int(amount))
    return f"Scrolled {direction}"


TOOLS = {f.__name__: f for f in (click, scroll, look, open_app, open_url, web_search, lookup, calc, weather, youtube, youtube_search, type_text, press_keys,
                                 volume, media, brightness, screenshot, note, remind, run_command, close_app,
                                 lock_pc, shutdown, take_photo, system_status, open_path, wifi, sleep_pc, restart_pc,
                                 web_answer, news, read_screen, clipboard, whatsapp, email, window,
                                 save_routine, run_routine, forget_routine, remind_every, stop_reminder, my_day, my_week)}

TOOL_DOCS = "Browser tools take optional profile=<Chrome profile name>; leave it empty for the default profile. Profiles: " + ", ".join(sorted(set(chrome_profiles().values()))) + """
open_app(name) | open_url(url, profile) | web_search(query, profile) - opens Google | lookup(query) - Wikipedia facts so YOU can answer aloud | calc(expression) - exact math | weather(city) | youtube(query, profile, background) - PLAYS the top video; songs/artists/"X chalao" | youtube_search(query) - "YouTube pe X search karo": types X in the YouTube tab already open, shows results, plays nothing
type_text(text) - types into the focused window | press_keys(keys) e.g. "ctrl+s"
volume(direction: up|down|mute, steps)
brightness(direction: up|down, percent) | media(action: play|pause|next|previous) - control music/videos, band/stop/ruko (also "गाना बंद करो") -> pause (never volume mute), chalao/play -> play, agla/next -> next, pichhla -> previous | screenshot() | note(text) | remind(text, minutes) - once
remind_every(text, minutes, start, end) - again and again between two clock times: "har ghante paani yaad dilana" -> remind_every("Paani pi lo", 60, "09:00", "21:00"). text is the exact short line you will say, warm and in their language | stop_reminder(text)
save_routine(name, steps, at) - ONE line that does several jobs: "jab main bolu kaam shuru, to VS Code kholo aur gaana chalao" -> name "kaam shuru", steps [{"tool": "open_app", "args": {"name": "vs code"}}, {"tool": "youtube", "args": {"query": "focus music", "background": true}}]. at "09:00" only if they want it daily at a time by itself; else "" | run_routine(name) - whenever they say a saved routine's name | forget_routine(name)
my_day() - their saved routines, reminders and plan | my_week() - how much you did for them this week
run_command(command) - PowerShell; use it for ANY laptop task no other tool covers (files, settings, wifi, bluetooth, brightness, apps) [needs permission] | close_app(name) - closes an app right away when they ask
lock_pc() | shutdown() | restart_pc() | sleep_pc()
take_photo() - clicks a webcam photo | open_app("camera") - just opens camera | close_app("camera") - closes it (never open to close) | system_status() - battery, CPU, RAM | open_path(name) - folders like downloads/documents or any file by name | wifi(state: on|off)
web_answer(question) - LIVE internet answer: news, prices, scores, people, anything recent or unsure | news(topic) - headlines
read_screen() - text on their screen ("is error ko samjhao") | look(question) - SEES the screen (images, icons, layout, "ye kya hai", "kaunsa button dabau") | clipboard() - what he copied
whatsapp(name, message) - sends WhatsApp message | email(to, subject, body) - Gmail draft
tab(action: focus|close, name) - ONE browser tab, by a word from its title in "Browser tabs"; name "front" = the tab they are looking at. "tab band karo" -> tab close, never close_app/window
window(action: focus|minimize|maximize|close|minimize_all, name) - name "front" = the window in front - switch to / manage windows
click(text, double) - clicks a visible button/link/icon by its text or a short description | scroll(direction: up|down, amount) - use these to finish any on-screen task step by step
open_url/youtube take background=true when the user says "background me" / "peeche chalne do": it runs minimised. Default: open in front so they can see it."""


def tool_name(action):
    """The tool an action will run; the model sometimes writes "news(topic)"."""
    return str(action.get("tool", "")).split("(")[0].strip()


ASK = {"shutdown": "Pakka laptop band karu? Khula kaam save kar lo.", "restart_pc": "Pakka laptop restart karu? Khula kaam save kar lo.",
       "lock_pc": "Pakka laptop lock karu?"}


def details(text, limit=380):
    """Exact text for the screen on one line; says so when it is too long to show whole."""
    text = " ".join(str(text).split())
    return text if len(text) <= limit else f"{text[:limit]}… (+{len(text) - limit} aur akshar)"


def question(action):
    """What to ask before a risky action: (spoken question, exact details to show on screen)."""
    tool, args = tool_name(action), action.get("args") or {}
    if tool == "whatsapp":
        return f"Pakka {args.get('name', '')} ko ye WhatsApp bheju?", details(args.get("message", ""))
    if tool == "close_app":
        return f"Pakka {args.get('name', '')} band karu? Jo save nahi hai, wo chala jayega.", ""
    if tool == "run_command":
        return "Pakka ye command chalau? Screen pe dekh lo.", details(args.get("command", ""))
    return ASK.get(tool, f"Pakka {tool.replace('_', ' ')} karu?"), details(", ".join(f"{k}: {v}" for k, v in args.items()))


FAILED = re.compile(r"\bfailed: |^(Unknown tool|I can't open|I won't run)|^(Free plan|Routine ke liye)|(nahi mil[ai]|nahi dikha|khula hi nahi tha)\b")


def trouble(tool, result):
    """Plain words for a result that did not work, else ""."""
    result = result.split(" (now in front")[0]
    if not FAILED.search(result):
        return ""
    if result.startswith("Unknown tool"):
        return "Ye kaam mujhe abhi nahi aata."
    if " failed: " in result:  # raw error text belongs in the log
        return f"{tool.replace('_', ' ').capitalize()} nahi ho paya. Ek baar phir bolo."
    return result


def execute(action, **extra):
    """Run one {"tool":..., "args":{...}} action. Returns a short result string."""
    action["tool"] = tool_name(action)
    fn = TOOLS.get(action["tool"])
    if not fn:
        return f"Unknown tool {action.get('tool')}"
    args = dict(action.get("args") or {})
    for k, v in extra.items():
        if k in fn.__code__.co_varnames:
            args.setdefault(k, v)
    try:
        result = fn(**args)
    except Exception as e:  # report, never crash the assistant
        return f"{action['tool']} failed: {e}"
    if action["tool"] in SCREEN_TOOLS and "background" not in str(args):  # check-step: what actually happened on screen
        time.sleep(1.2)
        result += f" (now in front: {front_title()})"
    return result


SCREEN_TOOLS = {"tab", "click", "open_app", "open_url", "youtube", "youtube_search", "web_search", "window", "press_keys", "type_text", "close_app"}


def front_title():
    import pygetwindow
    w = pygetwindow.getActiveWindow()
    return (w.title[:60] if w and w.title else "desktop")

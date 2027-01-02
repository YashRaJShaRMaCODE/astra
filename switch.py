"""Tiny on/off switch for Astra: starts her at login; Ctrl+Alt+A turns her off (frees all RAM, Ollama too) and on again.
Opening Astra from the Start menu turns her on if she is off. Stdlib only (~10 MB)."""
import ctypes
import os
import subprocess
import threading
import winsound
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).parent
OLLAMA = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Ollama" / "ollama.exe"
NO_WINDOW = 0x08000000
WM_HOTKEY, WM_OPEN = 0x0312, 0x8000
user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
kernel32.CreateEventW.restype = wintypes.HANDLE
kernel32.SetEvent.argtypes = [wintypes.HANDLE]
kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
astra = None


def running():
    return bool(astra) and astra.poll() is None


def warn(text):
    winsound.Beep(300, 400)
    user32.MessageBoxW(None, text, "Astra", 0x30 | 0x10000)  # warning icon, in front


def watch(proc):
    """A crash used to look like nothing happened: say so. Normal exit is 0, and toggle() forgets her before stopping her."""
    if proc.wait() != 0 and proc is astra:
        warn(f"Astra stopped because of an error.\n\nTo see what to fix, open PowerShell in\n{ROOT}\nand run:\n"
             ".venv\\Scripts\\python doctor.py\n\nPress Ctrl+Alt+A, or open Astra from the Start menu, to start her again.")


def turn_on():
    global astra
    try:
        if OLLAMA.exists():
            env = dict(os.environ, OLLAMA_MAX_LOADED_MODELS="1", OLLAMA_NUM_PARALLEL="1")
            subprocess.Popen([str(OLLAMA), "serve"], env=env, creationflags=NO_WINDOW,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        astra = subprocess.Popen([str(ROOT / ".venv" / "Scripts" / "pythonw.exe"), "main.py"], cwd=ROOT)
    except OSError as e:
        warn(f"Astra could not start: {e}\n\nRun the installer again; it keeps your memory and settings.")
        return
    threading.Thread(target=watch, args=(astra,), daemon=True).start()
    winsound.Beep(1320, 120)  # high beep: on


def turn_off():
    global astra
    pid, astra = astra.pid, None
    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], check=False, capture_output=True, creationflags=NO_WINDOW)
    subprocess.run(["taskkill", "/IM", "ollama.exe", "/F"], check=False, capture_output=True, creationflags=NO_WINDOW)
    winsound.Beep(660, 120)  # low beep: off


def on_message(message):
    if message == WM_HOTKEY and running():
        turn_off()
    elif message in (WM_HOTKEY, WM_OPEN):
        if running():
            winsound.Beep(1320, 120)  # already on
        else:
            turn_on()


def listen_for_open(event, thread_id):
    """Opened again from the Start menu: pass it to the message loop."""
    while kernel32.WaitForSingleObject(event, 0xFFFFFFFF) == 0:
        user32.PostThreadMessageW(thread_id, WM_OPEN, 0, 0)


if __name__ == "__main__":
    opened = kernel32.CreateEventW(None, False, False, "AstraSwitchOpen")
    kernel32.CreateMutexW(None, False, "AstraSwitchSingleInstance")
    if kernel32.GetLastError() == 183:  # already running: ask that one to turn Astra on
        kernel32.SetEvent(opened)
        raise SystemExit
    if not user32.RegisterHotKey(None, 1, 0x1 | 0x2 | 0x4000, ord("A")):  # Ctrl+Alt+A, no repeat
        os.environ["ASTRA_NO_SWITCH_KEY"] = "1"  # taken by another app: main.py tells the user what to do instead
    threading.Thread(target=listen_for_open, args=(opened, kernel32.GetCurrentThreadId()), daemon=True).start()
    turn_on()  # on at login and after every install, so "Astra" works straight away
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        on_message(msg.message)

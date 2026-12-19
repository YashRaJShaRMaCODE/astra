"""Tiny on/off switch for Astra: starts her at login; Ctrl+Alt+A turns her off (frees all RAM, Ollama too) and on again.
Stdlib only (~10 MB)."""
import ctypes
import os
import subprocess
import winsound
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).parent
OLLAMA = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Ollama" / "ollama.exe"
NO_WINDOW = 0x08000000
user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
astra = None


def toggle():
    global astra
    if astra and astra.poll() is None:
        subprocess.run(["taskkill", "/PID", str(astra.pid), "/T", "/F"], check=False, capture_output=True, creationflags=NO_WINDOW)
        subprocess.run(["taskkill", "/IM", "ollama.exe", "/F"], check=False, capture_output=True, creationflags=NO_WINDOW)
        astra = None
        winsound.Beep(660, 120)  # low beep: off
        return
    if OLLAMA.exists():
        env = dict(os.environ, OLLAMA_MAX_LOADED_MODELS="1", OLLAMA_NUM_PARALLEL="1")
        subprocess.Popen([str(OLLAMA), "serve"], env=env, creationflags=NO_WINDOW,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    astra = subprocess.Popen([str(ROOT / ".venv" / "Scripts" / "pythonw.exe"), "main.py"], cwd=ROOT)
    winsound.Beep(1320, 120)  # high beep: on


if __name__ == "__main__":
    kernel32.CreateMutexW(None, False, "AstraSwitchSingleInstance")
    if kernel32.GetLastError() == 183:
        raise SystemExit
    if not user32.RegisterHotKey(None, 1, 0x1 | 0x2 | 0x4000, ord("A")):  # Ctrl+Alt+A, no repeat
        winsound.Beep(300, 400)  # taken by another app: Astra still starts, toggle via the Start-menu shortcut
    toggle()  # on at login and after every install, so "Astra" works straight away
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == 0x0312:  # WM_HOTKEY
            toggle()

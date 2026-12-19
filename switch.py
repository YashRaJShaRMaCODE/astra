"""Tiny on/off switch for Astra: Ctrl+Esc starts her, Ctrl+Esc again kills her (and Ollama) so all RAM is freed.
Stdlib only (~10 MB). Uses a low-level keyboard hook because Windows reserves Ctrl+Esc for the Start menu."""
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
user32.CallNextHookEx.argtypes = (wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
user32.SetWindowsHookExW.argtypes = (ctypes.c_int, ctypes.c_void_p, wintypes.HINSTANCE, wintypes.DWORD)
user32.SetWindowsHookExW.restype = wintypes.HHOOK
VK_ESC, VK_CTRL, WM_KEYDOWN, WM_KEYUP = 0x1B, 0x11, 0x0100, 0x0101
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


class KBD(ctypes.Structure):
    _fields_ = [("vk", wintypes.DWORD), ("scan", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]


HOOK = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)


@HOOK
def on_key(code, wparam, lparam):
    vk = ctypes.cast(lparam, ctypes.POINTER(KBD))[0].vk
    if code == 0 and vk == VK_ESC and user32.GetAsyncKeyState(VK_CTRL) & 0x8000:
        if wparam == WM_KEYDOWN:
            user32.PostThreadMessageW(main_thread, 0x8001, 0, 0)  # toggle outside the hook (hooks must return fast)
        return 1  # swallow it so the Start menu doesn't open
    return user32.CallNextHookEx(None, code, wparam, lparam)


if __name__ == "__main__":
    kernel32.CreateMutexW(None, False, "AstraSwitchSingleInstance")
    if kernel32.GetLastError() == 183:
        raise SystemExit
    main_thread = kernel32.GetCurrentThreadId()
    hook = user32.SetWindowsHookExW(13, ctypes.cast(on_key, ctypes.c_void_p), None, 0)  # WH_KEYBOARD_LL
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == 0x8001:
            toggle()

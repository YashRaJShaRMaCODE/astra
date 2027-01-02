"""What other apps are playing: is music on, and turning it down while Astra listens."""
import json
import os
import time
from pathlib import Path

SAVED = Path(__file__).parent / "data" / "volumes.json"  # volumes to put back, even if Astra is switched off mid-chat
LOW = 0.12


def _apps():
    import comtypes
    from pycaw.pycaw import AudioUtilities
    comtypes.CoInitialize()
    return [s for s in AudioUtilities.GetAllSessions() if s.Process and s.Process.pid != os.getpid() and s.Process.name() != "audiodg.exe"]


def playing():
    """True if another app is making sound; None if Windows won't say."""
    try:
        from pycaw.api.endpointvolume import IAudioMeterInformation
        meters = [s._ctl.QueryInterface(IAudioMeterInformation) for s in _apps()]
        for _ in range(6):  # songs have short gaps
            if any(m.GetPeakValue() > 0.0005 for m in meters):
                return True
            time.sleep(0.05)
        return False
    except Exception:
        return None


def duck():
    """Turn other apps down so the mic hears the user, not the song."""
    try:
        if SAVED.exists():
            return
        loud = [(s, s.SimpleAudioVolume.GetMasterVolume()) for s in _apps() if s.State == 1]
        loud = [(s, v) for s, v in loud if v > LOW]
        if loud:
            SAVED.write_text(json.dumps({s.Process.name(): v for s, v in loud}), encoding="utf-8")
            for s, _ in loud:
                s.SimpleAudioVolume.SetMasterVolume(LOW, None)
    except Exception as e:
        print("duck:", e, flush=True)


def unduck():
    """Put the volumes back."""
    try:
        if not SAVED.exists():
            return
        old = json.loads(SAVED.read_text(encoding="utf-8"))
        for s in _apps():
            if s.Process.name() in old:
                s.SimpleAudioVolume.SetMasterVolume(old[s.Process.name()], None)
        SAVED.unlink()
    except Exception as e:
        print("unduck:", e, flush=True)

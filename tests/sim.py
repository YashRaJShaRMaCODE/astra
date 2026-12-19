"""Mic simulator: speaks commands with TTS into Astra's ears and checks the whole pipeline.
Run: .venv/Scripts/python.exe tests/sim.py [--real]   (--real actually runs safe tools)"""
import asyncio
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

import edge_tts
import miniaudio
import numpy as np

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import keys
import tools
from brain import Brain
from main import called
from memory import Memory
from voice import BLOCK, Ears

keys.load_user_keys()

DANGER = {"shutdown", "restart_pc", "sleep_pc", "lock_pc", "close_app", "run_command", "type_text", "press_keys"}
CASES = [  # (spoken, expected tool or None for pure answer)
    ("hey astra, calculator kholo", ("open_app", "run_command")),
    ("hey astra, Honey Singh ka gaana chalao", "youtube"),
    ("hey astra, camera khol ke ek photo click karo", "take_photo"),
    ("hey astra, laptop shutdown kar do", "shutdown"),
    ("hey astra, battery kitni bachi hai", "system_status"),
    ("hey astra, 245 times 18 kitna hota hai", "calc"),
    ("hey astra, Delhi ka mausam batao", "weather"),
    ("jarvis, volume thoda kam karo", "volume"),
    ("hey astra, downloads folder kholo", "open_path"),
    ("hey astra, wifi band kar do", "wifi"),
    ("hey astra, screenshot le lo", "screenshot"),
    ("hey astra, gaana band karo", "media"),
    ("hey astra, aaj ki taaza khabar sunao", ("news", "web_answer")),
    ("hey astra, ek joke sunao", None),
    ("hey astra, mere personal chrome se youtube kholo", ("open_url", "youtube")),
    ("hey astra, meri screen pe kya likha hai", "read_screen"),
]


async def _tts(text, voice):
    buf = b""
    async for c in edge_tts.Communicate(text, voice).stream():
        if c["type"] == "audio":
            buf += c["data"]
    return buf


def speech(text, voice="hi-IN-MadhurNeural"):
    s = miniaudio.decode(asyncio.run(_tts(text, voice)), output_format=miniaudio.SampleFormat.SIGNED16,
                         nchannels=1, sample_rate=16000)
    pcm = np.concatenate([np.zeros(4000, np.int16), np.frombuffer(s.samples, np.int16), np.zeros(24000, np.int16)])
    return [pcm[i:i + BLOCK].tobytes() for i in range(0, len(pcm) - BLOCK + 1, BLOCK)]


def main(real=False):
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    ears = Ears(cfg)
    ears.stream.stop()  # no real mic: we feed the queue ourselves
    kb = Path(tempfile.mkdtemp()) / "kb.json"
    kb.write_bytes((ROOT / cfg["kb_file"]).read_bytes())
    brain = Brain(cfg, Memory(kb))
    ok = 0
    for spoken, want in CASES:
        brain.history.clear()
        blocks = speech(spoken)
        feeding = threading.Thread(target=lambda bl=blocks: [ears.q.put(b) or time.sleep(0.25) for b in bl])
        threading.Timer(0.5, feeding.start).start()  # like a mic: real-time, after Astra starts listening
        t = time.time()
        n = len(blocks)
        woke = ears.wait_for_wake(stop=lambda t=t, n=n: time.time() - t > n * 0.25 + 4)
        heard = ears.listen(keep=True) if woke else ""
        while feeding.is_alive():
            time.sleep(0.1)
        woke = woke and (ears.sure or called(heard))
        reply = brain.think(heard) if woke else {"say": "", "actions": []}
        got = [a.get("tool") for a in reply["actions"]]
        results = []
        for a in reply["actions"]:
            if real and a.get("tool") not in DANGER:
                results.append(tools.execute(a, notify=print, notes_file=cfg["notes_file"]))
        passed = woke and (any(w in got for w in (want if isinstance(want, tuple) else (want,))) if want else not got)
        ok += passed
        print(f"{'PASS' if passed else 'FAIL'} {time.time() - t:4.1f}s | said: {spoken}\n"
              f"   woke={woke} heard={heard!r}\n   say={reply['say']!r}\n   actions={reply['actions']} {results}",
              flush=True)
    print(f"\n{ok}/{len(CASES)} passed")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main("--real" in sys.argv)

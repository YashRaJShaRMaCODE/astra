"""Astra: a tiny orb that pops up when you say "Astra" or press the hotkey, then hides again."""
import ctypes
import difflib
import json
import re
import sys
import threading
import time
import winsound
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import miniaudio
import numpy as np
import sounddevice as sd

import tools
from brain import Brain
from keys import load_user_keys
from memory import Memory
from orb import Orb
from voice import Ears, Mouth, is_yes

ROOT = Path(__file__).parent


load_user_keys()
if sys.stdout is None:  # pythonw has no console: keep a small log file instead
    (ROOT / "data").mkdir(exist_ok=True)
    log = ROOT / "data" / "astra.log"
    if log.exists() and log.stat().st_size > 1_000_000:
        log.replace(log.with_suffix(".old.log"))
    sys.stdout = sys.stderr = log.open("a", encoding="utf-8", buffering=1)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
print(time.strftime("%Y-%m-%d %H:%M"), "start", flush=True)
cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
CONFIRM = tools.RISKY | set(cfg.get("confirm_tools", []))  # these always need a spoken "yes"; config can only add more
manual = threading.Event()
orb: Orb  # created in __main__ before any thread starts


def play(audio, text="", ears=None):
    """Decode MP3/WAV, play it, pulse the orb with loudness and reveal caption words in sync.
    Stops early (returns True) on the hotkey/orb click, or when the user talks over her on earphones."""
    snd = miniaudio.decode(audio, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=24000)
    pcm = np.frombuffer(snd.samples, dtype=np.int16)
    sd.play(pcm, 24000)
    win, start, words, shown = 2400, time.time(), text.split(), 0  # 0.1 s loudness windows
    barge = ears is not None and not orb.captions  # captions off = earphones, so the mic can't hear her
    if ears:
        ears.recent, ears.barge = [], 0
    while (i := int((time.time() - start) * 24000)) < len(pcm):
        if manual.is_set() or (barge and ears.talking_over()):
            manual.clear()
            sd.stop()
            orb.level(0)
            return True
        n = min(len(words), int(len(words) * i / len(pcm)) + 1)
        if words and n != shown:
            shown = n
            orb.set_state("speaking", " ".join(words[:n]))
        chunk = pcm[i:i + win].astype(np.float32)
        orb.level(min(1.0, float(np.sqrt(np.mean(chunk ** 2))) / 6000) if len(chunk) else 0)
        time.sleep(0.05)
    sd.wait()
    orb.level(0)
    return False


def say(text, ears):
    """Speak; returns True if the user cut her off (then their words are already buffered)."""
    if not text:
        return False
    orb.set_state("speaking", "…")
    ears.paused = True  # don't let Astra hear herself
    # Speak sentence by sentence: the next one is synthesized while the current one plays.
    parts = [p for p in re.split(r"(?<=[.!?।])\s+", text) if p.strip()] or [text]
    cut = False
    with ThreadPoolExecutor(1) as pool:
        jobs = [pool.submit(mouth.synth, p) for p in parts]
        for part, job in zip(parts, jobs):
            try:
                audio, _ = job.result()
                cut = play(audio, part, ears) if audio else (orb.set_state("speaking", part), Mouth.offline_say(part), False)[2]
            except Exception:
                Mouth.offline_say(part)
            if cut:
                for j in jobs:
                    j.cancel()
                break
    if not cut:
        time.sleep(0.6)  # let speaker echo die out
        ears.flush()
    ears.paused = False
    return cut


EARPHONES = ("headphone", "headset", "earphone", "airdopes", "buds", "airpods", "hands-free", "earbud")


def on_earphones():
    """True when Windows' default speaker is a headphone/earbud device."""
    try:
        import comtypes
        from pycaw.pycaw import AudioUtilities
        comtypes.CoInitialize()
        name = AudioUtilities.GetSpeakers().FriendlyName.lower()
        return any(w in name for w in EARPHONES)
    except Exception:
        return False


def notify(ears):
    return lambda msg: say(msg, ears)


GREETINGS = {"wake", "up", "utho", "uth", "jaago", "वेक", "अप", "उठो", "hey", "hi", "he", "k", "ok", "okay", "hello", "o", "के", "हे", "है", "ओके", "हाय", "ए"}


def called(text):
    """True only if the sentence OPENS with her name (after an optional "hey"); a name mid-chat is ignored."""
    words = re.findall(r"[a-zऀ-ॿ]+", text.lower())
    while words and words[0] in GREETINGS:
        words.pop(0)
    if not words:
        return False
    first, names = words[0], {w.split()[-1] for w in cfg["wake_words"]}
    return first in cfg.get("wake_variants", []) or any(difflib.SequenceMatcher(None, first, n).ratio() > 0.7 for n in names)


# Said on their own after her name: "Astra so jao / chup raho / get down" and "Astra jaag jao / wake up".
SLEEP = re.compile(r"\b(so ja|sojao|soja|sleep|get down|chup|shut up|quiet)|सो जा|चुप", re.IGNORECASE)
WAKE = re.compile(r"\b(jaag|jag ja|wake|uth)|जाग|उठ", re.IGNORECASE)
asleep = threading.Event()


def converse(ears, brain, trusted=False):
    first = True
    while True:
        orb.set_state("listening", "Sun rahi hoon…")
        heard = ears.listen(on_level=orb.level, keep=first)
        if not heard:
            return
        word = heard.strip(" .,!?").lower()
        if " " not in word and difflib.SequenceMatcher(None, word, cfg["name"].lower()).ratio() > 0.4:  # just "Astra." -> ask
            say("Haan, bolo?", ears)
            first, trusted = False, True
            continue
        if first and not trusted and not called(heard):  # stage 2 only for shaky wakes; a clear "Astra" or hotkey is trusted
            print("false wake:", heard, flush=True)
            return
        first = False
        print("heard:", heard, flush=True)
        if SLEEP.search(heard) and len(heard.split()) <= 6:
            say("Theek hai, so rahi hoon. Jagana ho to bolna, Astra jaag jao.", ears)
            asleep.set()
            return
        orb.set_state("thinking", f"“{heard}”")
        reply = brain.think(heard)
        print("reply:", reply, flush=True)
        cut = say(reply["say"], ears)
        results = []
        for action in reply["actions"]:
            if action.get("tool") in CONFIRM:
                say(f"Pakka {action['tool'].replace('_', ' ')} karu? Haan ya na?", ears)
                orb.set_state("listening")
                if not is_yes(ears.listen()):
                    say("Theek hai, nahi kiya.", ears)
                    continue
            orb.set_state("working", action.get("tool", "").replace("_", " ") + "…")
            results.append(tools.execute(action, notify=notify(ears), notes_file=cfg["notes_file"]))
            orb.set_state("working", "✓ " + results[-1][:80])
        if results:
            print("results:", results, flush=True)
            if any(a.get("tool") in ANSWER_TOOLS for a in reply["actions"]):  # turn raw data into a spoken answer
                orb.set_state("thinking", "…")
                say(brain.think("[tool results] " + "; ".join(results) + " -> answer me now, no actions.")["say"], ears)
            else:
                brain.tell("; ".join(results))
        first, trusted = cut, trusted or cut  # cut off mid-sentence: listen again, keeping what they already said
        if not (reply.get("expect_reply") or cut):
            return


ANSWER_TOOLS = {"run_command", "lookup", "weather", "system_status", "calc", "web_answer", "news", "read_screen", "clipboard", "look"}
MODS = {"alt": 1, "ctrl": 2, "shift": 4, "win": 8}


def hotkey_loop(combo):
    """Global hotkey via Win32 RegisterHotKey (no extra library)."""
    from ctypes import wintypes
    *mods, key = combo.lower().split("+")
    vk = 0x20 if key == "space" else ord(key.upper())
    if not ctypes.windll.user32.RegisterHotKey(None, 1, sum(MODS[m] for m in mods) | 0x4000, vk):
        print("hotkey already taken:", combo, flush=True)
        return
    msg = wintypes.MSG()
    while ctypes.windll.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == 0x0312:  # WM_HOTKEY
            manual.set()


def run():
    tools.DEFAULT_PROFILE = cfg.get("chrome_profile", "Default")
    hotkey = cfg.get("hotkey", "ctrl+alt+n")
    threading.Thread(target=hotkey_loop, args=(hotkey,), daemon=True).start()
    orb.show()
    orb.set_state("loading", "Waking up...")
    memory = Memory(ROOT / cfg.get("kb_file", "data/kb.json"))
    threading.Thread(target=memory.snapshot, daemon=True).start()
    ears, brain = Ears(cfg), Brain(cfg, memory)
    orb.set_state("idle", f'Say "{cfg["name"]}" or {hotkey}')
    time.sleep(2.5)
    while True:
        orb.hide()
        ears.wait_for_wake(stop=manual.is_set)
        trusted = manual.is_set() or ears.sure
        if asleep.is_set() and not manual.is_set():  # sleeping: only "Astra jaag jao" (or the hotkey) wakes her
            heard = ears.listen(keep=True)
            if not WAKE.search(heard or ""):
                print("asleep, ignored:", heard, flush=True)
                continue
            trusted = True
        woke = asleep.is_set()
        asleep.clear()
        manual.clear()
        orb.captions = not on_earphones()
        orb.show()
        winsound.Beep(1320, 90)  # "ting": I'm listening
        try:
            if woke:
                say("Main jaag gayi, bolo kya karna hai?", ears)
            converse(ears, brain, trusted)
        except Exception as e:  # keep the buddy alive no matter what
            orb.set_state("error", str(e)[:120])
            time.sleep(3)
        orb.set_state("idle")
        time.sleep(1.2)


mouth = Mouth(cfg["voice"], cfg.get("voice_rate", "+0%"), cfg.get("voice_pitch", "+0Hz"),
              str(ROOT / cfg["offline_voice"]))

if __name__ == "__main__":
    ctypes.windll.kernel32.CreateMutexW(None, False, "VoiceBuddySingleInstance")
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS: already running
        sys.exit(0)
    sw, sh = ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1)
    orb = Orb(sw - 288, sh - 158, on_click=manual.set, on_quit=lambda: orb.quit())
    threading.Thread(target=run, daemon=True).start()
    orb.run()

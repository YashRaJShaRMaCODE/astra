"""Astra: a tiny orb that pops up when you say "Astra" or press the hotkey, then hides again."""
import ctypes
import difflib
import json
import os
import re
import sys
import threading
import time
import traceback
import webbrowser
import winsound
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import miniaudio

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # before numpy: otherwise it reserves ~440 MB for threads she never uses
import numpy as np
import sounddevice as sd

import plan
import routines
import sound
import tools
import voiceid
from brain import Brain
from doctor import PROBLEMS, mic_blocked
from keys import load_user_keys
from memory import Memory
from orb import Orb, page
from voice import Ears, MicError, Mouth, is_yes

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
manual, talking = threading.Event(), threading.Event()  # hotkey or orb pressed; a conversation is running
orb: Orb  # created in __main__ before any thread starts


def play(audio, text="", ears=None, state="speaking"):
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
            if state == "speaking":
                orb.set_state(state, *page(words, n))
        chunk = pcm[i:i + win].astype(np.float32)
        orb.level(min(1.0, float(np.sqrt(np.mean(chunk ** 2))) / 6000) if len(chunk) else 0)
        time.sleep(0.05)
    sd.wait()
    orb.level(0)
    return False


def speak_offline(text, state="speaking", note=""):
    """Windows' own voice; with no working speaker the words stay on screen long enough to read."""
    orb.set_state(state, note or text, force=True)
    try:
        Mouth.offline_say(text)
    except Exception as e:
        print("no voice:", e, flush=True)
        time.sleep(min(8, 1.5 + len(text) * 0.06))


def say(text, ears, state="speaking", note=""):
    """Speak; returns True if the user cut her off (then their words are already buffered).
    A question or a problem keeps its own orb state and shows note (or text) in full the whole time."""
    if not text:
        return False
    orb.set_state(state, note or ("…" if state == "speaking" else text))
    ears.paused = True  # don't let Astra hear herself
    # Speak sentence by sentence: the next one is synthesized while the current one plays.
    parts = [p for p in re.split(r"(?<=[.!?।])\s+", text) if p.strip()] or [text]
    cut = False
    try:
        with ThreadPoolExecutor(1) as pool:
            jobs = [pool.submit(mouth.synth, p) for p in parts]
            for part, job in zip(parts, jobs):
                shown = note or (text if state != "speaking" else "")
                try:
                    audio, _ = job.result()
                    if audio:
                        cut = play(audio, part, ears, state)
                    else:
                        speak_offline(part, state, shown)
                except Exception as e:
                    print("voice fallback:", e, flush=True)
                    speak_offline(part, state, shown)
                if cut:
                    for j in jobs:
                        j.cancel()
                    break
        if not cut:
            time.sleep(0.6)  # let speaker echo die out
            ears.flush()
    finally:
        ears.paused = False  # whatever happened, she must hear again
    return cut


SIGNS = {"mic_blocked": "no_mic", "mic_silent": "no_mic", "bad_key": "no_key"}


def problem(kind, ears=None):
    """Say and show what went wrong and what to do next (PROBLEMS); the words stay up for a moment to read."""
    state = SIGNS.get(kind, kind if kind in ("no_mic", "no_internet", "no_key") else "error")
    print("problem:", kind, flush=True)
    orb.show()
    if ears:
        say(PROBLEMS[kind], ears, state)
    else:
        orb.set_state(state, PROBLEMS[kind])
    time.sleep(4)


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


def speak_up(msg, ears, steps=()):
    """She starts it herself (a reminder, a daily routine): show the orb, say it, do the safe steps, tidy up."""
    orb.show()
    orb.captions = True  # worth reading too
    say(msg, ears)
    held = []
    _, wrong = act(steps, lambda action: held.append(tools.tool_name(action)))  # nobody said yes: risky steps wait
    if held:
        wrong = f"{', '.join(held).replace('_', ' ')} maine nahi kiya, uske liye tumhari haan chahiye."
    if wrong:
        say(wrong, ears, tone(wrong))
    time.sleep(5)
    if not talking.is_set():
        orb.hide()


def keep_time(ears):
    """One pass of the clock. Waits for a chat to end; while she sleeps only the reminders set for one time speak."""
    if talking.is_set():
        return
    lines, runs = routines.due()
    if asleep.is_set():
        lines, runs = [m for m in lines if m.startswith("Reminder: ")], []
    elif news := plan.news():
        lines.append(news)
    for msg in lines:
        speak_up(msg, ears)
    for name, steps in runs:
        speak_up(f"{name} ka time ho gaya.", ears, steps)


def clock_loop(ears):
    checked = 0.0
    while True:
        try:
            if time.time() - checked > 12 * 3600:
                checked = time.time()
                plan.refresh(cfg["llm"]["aether_url"])
            keep_time(ears)
        except Exception:  # a broken reminder must not stop the next one
            traceback.print_exc()
        time.sleep(5)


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


def mentioned(text):
    """Her name anywhere in it. Enough only together with a clear "Astra" from the wake model."""
    names = {w.split()[-1] for w in cfg["wake_words"]} | set(cfg.get("wake_variants", []))
    return any(difflib.SequenceMatcher(None, w, n).ratio() > 0.7 for w in re.findall(r"[a-zऀ-ॿ]+", text.lower()) for n in names)


def meant_for_her(text, sure, alone):
    """The user also talks to other people and other AIs: the words themselves must show they called her."""
    return called(text) or (sure and mentioned(text)) or (alone and len(text.split()) <= 8)


ENOUGH = re.compile(r"\W*(astra\W+)?(bas|bas karo|band ho ja(o)?|bye|theek hai|theek hai bas|kuch nahi|rehne do|बस|बस करो|बंद हो जाओ|कुछ नहीं|रहने दो)\W*", re.IGNORECASE)
LEARN_VOICE = re.compile(r"\b(meri|my) (aa?wa+[zj]|voice) (ko )?(seekh|sikh|yaad|pehchan|learn|lock)|\blearn my voice|\bvoice lock (laga|on|chalu)|मेरी (आवा[ज\u095b]\u093c?|वॉइस) (को )?(सीख|याद|पहचान|लॉक)", re.IGNORECASE)
FORGET_VOICE = re.compile(r"\bvoice lock (hata|band|off|remove)|वॉइस लॉक (हटा|बंद)", re.IGNORECASE)
READ_ALOUD = ("Astra, YouTube pe mere pasand ke gaane chalao.", "Aaj ka mausam kaisa hai aur kal baarish hogi kya?",
              "Mera naya tab kholo aur purana wala band kar do.", "Haan, theek hai, ye kaam abhi kar do yaar.",
              "Astra, laptop ki battery kitni bachi hai, zara batao.")


def learn_voice(ears):
    """Voice lock setup: five sentences read aloud, then only this voice is answered."""
    if not voiceid.MODEL.exists():
        say("Voice lock ka model nahi mila. Installer dobara chalao.", ears, "error")
        return
    say("Theek hai. Shaant jagah pe paanch line padho, jo screen pe aayengi.", ears)
    clips, old, ears.lock.owner = [], ears.lock.owner, None  # hear everything while learning
    try:
        for n, line in enumerate(READ_ALOUD, 1):
            for _ in range(3):
                orb.set_state("listening", f"{n}/{len(READ_ALOUD)} Padho:\n{line}")
                if ears.listen(on_level=orb.level) and len(ears.said) > 1.2 * voiceid.RATE:
                    clips.append(ears.said)
                    break
        if len(clips) == len(READ_ALOUD) and ears.lock.learn(clips):
            old = ears.lock.owner
            say("Ho gaya! Ab main sirf tumhari awaaz sunungi.", ears)
        else:
            say("Theek se nahi sun paayi. Shaant jagah pe phir try karte hain.", ears, "error")
    finally:
        ears.lock.owner = old


def converse(ears, brain, trusted=False, sure=False, alone=False):
    first = True
    while True:
        orb.set_state("listening", "Sun rahi hoon…")
        heard = ears.listen(on_level=orb.level, keep=first, on_end=lambda: orb.set_state("thinking", "Samajh rahi hoon…"))
        if not heard:
            if trusted:
                orb.set_state("idle", "Kuch sunai nahi diya. Phir se bulao.")
            return
        word = heard.strip(" .,!?").lower()
        if " " not in word and difflib.SequenceMatcher(None, word, cfg["name"].lower()).ratio() > (0.4 if first else 0.7):  # just "Astra." -> ask
            say("Haan, bolo?", ears)
            first, trusted = False, True
            continue
        if first and not trusted:
            if not meant_for_her(heard, sure, alone):
                print("false wake:", heard, flush=True)
                orb.hide()
                return
            orb.show()  # until now she stayed out of sight unless clearly called
        if ENOUGH.fullmatch(heard):
            return
        if FORGET_VOICE.search(heard):
            ears.lock.forget()
            say("Voice lock hata diya. Ab main sabki sunungi.", ears)
            return
        if LEARN_VOICE.search(heard):
            learn_voice(ears)
            return
        first = False
        print("heard:", heard, flush=True)
        if SLEEP.search(heard) and len(heard.split()) <= 6:
            say("Theek hai, so rahi hoon. Jagana ho to bolna, Astra jaag jao.", ears)
            asleep.set()
            orb.set_state("asleep", 'So rahi hoon. "Astra jaag jao" bolo.')
            return
        orb.set_state("thinking", f"“{heard}”")
        reply = brain.think(heard)
        print("reply:", reply, flush=True)
        if "problem" in reply:
            problem(reply["problem"], ears)
            return
        cut = say(reply["say"], ears)
        actions = routines.expand(reply["actions"])
        results, wrong = act(actions, lambda action: confirmed(action, ears))
        if results:
            print("results:", results, flush=True)
            if any(a.get("tool") in ANSWER_TOOLS for a in actions):  # turn raw data into a spoken answer
                orb.set_state("thinking", "…")
                answer = brain.think("[tool results] " + "; ".join(results) + " -> answer me now, no actions.")
                if "problem" in answer:
                    problem(answer["problem"], ears)
                    return
                say(answer["say"], ears)
            else:
                brain.tell("; ".join(results))
        if wrong:  # she already said "kar rahi hoon": own up when it did not work
            say(wrong, ears, tone(wrong))
        first, trusted = cut, trusted or cut  # cut off mid-sentence: listen again, keeping what they already said
        if not (reply.get("expect_reply") or cut):
            return


def tone(wrong):
    """The free plan ending somewhere is not an error."""
    return "speaking" if wrong.startswith("Free plan") else "error"


def act(actions, may):
    """Do the jobs in order; risky ones only if may(action) says so. Returns (results, what went wrong in plain words)."""
    results, wrong = [], ""
    for action in actions:
        tool = tools.tool_name(action)
        if tool in CONFIRM and not may(action):
            continue
        orb.set_state("working", tool.replace("_", " ").capitalize() + "…")
        results.append(tools.execute(action, notes_file=cfg["notes_file"]))
        if tool not in ANSWER_TOOLS and (bad := tools.trouble(tool, results[-1])):
            wrong = bad
            orb.set_state(tone(bad), bad)
        else:
            orb.set_state("done", results[-1].split(" (now in front")[0] if tool not in ANSWER_TOOLS else "")
            routines.count(tool)
    return results, wrong


def confirmed(action, ears):
    """Ask before a risky action. The question and its exact details stay on the orb until the answer; only a clear yes counts."""
    ask, exact = tools.question(action)
    note = f"{ask}\n{exact}\nBolo: haan / na".replace("\n\n", "\n")
    say(f"{ask} Haan ya na?", ears, "confirm", note)
    orb.set_state("confirm", note)
    heard = ears.listen()
    print("answer:", heard, flush=True)
    if is_yes(heard):
        return True
    say("Theek hai, nahi kiya." if heard else "Jawab nahi suna, isliye nahi kiya.", ears)
    return False


ANSWER_TOOLS = {"run_command", "lookup", "weather", "system_status", "calc", "web_answer", "news", "read_screen", "clipboard", "look", "my_day", "my_week"}
MODS = {"alt": 1, "ctrl": 2, "shift": 4, "win": 8}


no_hotkey = threading.Event()


def hotkey_loop(combo):
    """Global hotkey via Win32 RegisterHotKey (no extra library)."""
    from ctypes import wintypes
    *mods, key = combo.lower().split("+")
    vk = 0x20 if key == "space" else ord(key.upper())
    if not ctypes.windll.user32.RegisterHotKey(None, 1, sum(MODS[m] for m in mods) | 0x4000, vk):
        print("hotkey already taken:", combo, flush=True)
        no_hotkey.set()
        return
    msg = wintypes.MSG()
    while ctypes.windll.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == 0x0312:  # WM_HOTKEY
            manual.set()


def need_mic(ears):
    """Return once a microphone works. Says what is wrong once, and again whenever you press the hotkey."""
    told = False
    while True:
        try:
            ears.open_mic()
            if told:
                orb.show()
                orb.set_state("done", "Mic mil gaya. Bolo!", force=True)
                time.sleep(2)
            return
        except MicError as e:
            if not told or manual.is_set():
                manual.clear()
                print("mic:", e, flush=True)
                problem("mic_blocked" if mic_blocked() else "no_mic", ears)
                orb.hide()
                told = True
        manual.wait(3)


def ready_text(hotkey):
    """First thing on screen: how to call her, and which hotkeys another app has taken."""
    keys = hotkey.title()
    text = f'Main ready hoon. "{cfg["name"]}" bolo' + ("." if no_hotkey.is_set() else f" ya {keys} dabao.")
    if no_hotkey.is_set():
        text += f"\n{keys} koi aur app use kar raha hai."
    if os.environ.get("ASTRA_NO_SWITCH_KEY"):
        text += "\nCtrl+Alt+A bhi busy hai: band karne ke liye orb pe right-click karo."
    return text


def run():
    tools.DEFAULT_PROFILE = cfg.get("chrome_profile", "Default")
    hotkey = cfg.get("hotkey", "ctrl+alt+n")
    threading.Thread(target=hotkey_loop, args=(hotkey,), daemon=True).start()
    sound.unduck()  # she may have been switched off mid-chat
    orb.show()
    orb.set_state("loading", "Jaag rahi hoon…")
    try:
        memory = Memory(ROOT / cfg.get("kb_file", "data/kb.json"))
        threading.Thread(target=memory.snapshot, daemon=True).start()
        ears, brain = Ears(cfg), Brain(cfg, memory, Memory(ROOT / "data" / "lessons.json", max_facts=40))
    except Exception as e:  # nothing works without these: leave the reason on screen
        traceback.print_exc()
        problem("no_model" if isinstance(e, FileNotFoundError) else "no_start")
        return
    need_mic(ears)
    orb.show()
    text = ready_text(hotkey)
    orb.set_state("idle", text, force=True)
    time.sleep(2.5 + 2 * text.count("\n"))
    threading.Thread(target=clock_loop, args=(ears,), daemon=True).start()
    while True:
        try:
            orb.hide()
            talking.clear()
            ears.wait_for_wake(stop=manual.is_set)
            trusted = manual.is_set()
            if asleep.is_set() and not manual.is_set():  # sleeping: only "Astra jaag jao" (or the hotkey) wakes her
                heard = ears.listen(keep=True)
                if not WAKE.search(heard or ""):
                    print("asleep, ignored:", heard, flush=True)
                    continue
                trusted = True
            woke = asleep.is_set()
            asleep.clear()
            manual.clear()
            talking.set()
            orb.captions = not on_earphones()
            orb.set_state("listening", "Sun rahi hoon…")  # before show(), so the last chat never flashes up
            sound.duck()
            if trusted or ears.alone:
                orb.show()
                winsound.Beep(1320, 90)  # "ting": I'm listening
            if woke:
                say("Main jaag gayi, bolo kya karna hai?", ears)
            converse(ears, brain, trusted, ears.sure, ears.alone)
        except MicError as e:
            if str(e) == "only silence":
                problem("mic_silent", ears)
            else:
                print("mic lost:", e, flush=True)
                need_mic(ears)
        except Exception:  # keep the buddy alive no matter what
            traceback.print_exc()
            problem("error", ears)
        finally:
            sound.unduck()
        if orb.current not in HOLD:
            orb.set_state("idle")
        time.sleep(1.5)


HOLD = {"idle", "done", "asleep", "error", "no_mic", "no_internet", "no_key"}  # last word of a chat: leave it readable


mouth = Mouth(cfg["voice"], cfg.get("voice_rate", "+0%"), cfg.get("voice_pitch", "+0Hz"),
              str(ROOT / cfg["offline_voice"]), cfg.get("local_voice", False))

if __name__ == "__main__":
    ctypes.windll.kernel32.CreateMutexW(None, False, "VoiceBuddySingleInstance")
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS: already running
        sys.exit(0)
    orb = Orb(on_click=manual.set, on_quit=lambda: orb.quit(),
              on_plan=lambda: webbrowser.open(plan.page() or cfg["llm"]["aether_url"].rstrip("/") + "/astra#pro"))
    threading.Thread(target=run, daemon=True).start()
    orb.run()
    os._exit(0)  # turned off from the menu: leave at once, or audio threads can crash on the way out and look like an error

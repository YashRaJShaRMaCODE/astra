"""What the user sees and hears: orb states, captions, questions before risky actions, problems, doctor, on/off switch.
No window, microphone, speaker or network is used."""
import json
import sys
import types
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).parent.parent))

import brain
import doctor
import keys
import main
import orb
import switch
import tools
import voice


class FakeOrb:
    captions, current = True, "idle"

    def __init__(self):
        self.seen = []

    def set_state(self, state, text="", full="", force=False):
        self.current = state
        self.seen.append((state, text))

    def show(self):
        self.seen.append(("show", ""))

    def hide(self):
        self.seen.append(("hide", ""))

    def level(self, v):
        pass


class FakeEars:
    """Answers listen() from a list; an exception in the list is raised."""

    def __init__(self, *heard):
        self.heard, self.paused = list(heard), False

    def listen(self, **_):
        h = self.heard.pop(0)
        if isinstance(h, Exception):
            raise h
        return h

    def flush(self):
        pass


@pytest.fixture
def ui(monkeypatch):
    """main.py with a fake orb and a voice that only records."""
    o = FakeOrb()
    o.said = []

    def say(text, ears, state="speaking", note=""):
        o.set_state(state, note or text)
        o.said.append(text)
        return False
    monkeypatch.setattr(main, "orb", o, raising=False)
    monkeypatch.setattr(main, "say", say)
    monkeypatch.setattr(main.time, "sleep", lambda s: None)
    monkeypatch.setattr(requests, "request", lambda *a, **k: pytest.fail("network used"))
    return o


def talk(monkeypatch, reply, *heard):
    ran = []
    monkeypatch.setattr(tools, "execute", lambda a, **k: ran.append(a["tool"]) or "Opened it")
    fake = types.SimpleNamespace(think=lambda text: brain.parse_reply(json.dumps(reply)), tell=lambda t: None)
    main.converse(FakeEars(*heard), fake, trusted=True)
    return ran


# --- the orb ---
def test_every_state_differs_without_colour():
    shapes = {s: orb.badge(s, 1.0, 0.5, 2).convert("L").point(lambda v: 255 if v > 70 else 0) for s in orb.COLORS}
    names = list(shapes)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            diff = sum(p != q for p, q in zip(shapes[a].tobytes(), shapes[b].tobytes()))
            assert diff > 150, (a, b, diff)


def test_badge_scales_and_keeps_a_clean_see_through_edge():
    key = tuple(bytes.fromhex(orb.KEY[1:]))
    for scale in (1, 1.25, 1.5, 2):
        im = orb.badge("listening", 0, .5, scale)
        n = round(orb.B * scale)
        assert im.size == (n, n) and im.getpixel((0, 0)) == key and im.getpixel((n // 2, n // 2)) != key
    half = orb.Image.blend(orb.badge("idle"), orb.badge("error"), .37)  # the fade must not tint the see-through part
    assert half.getpixel((0, 0)) == key


def test_text_contrast():
    def lum(c):
        r, g, b = ((v / 255 / 12.92) if v / 255 <= .03928 else ((v / 255 + .055) / 1.055) ** 2.4 for v in c)
        return .2126 * r + .7152 * g + .0722 * b
    base = lum(orb.PANEL) + .05
    assert (lum(orb.INK) + .05) / base > 7
    assert all((lum(c) + .05) / base > 4.5 for c in orb.COLORS.values())


def test_long_sentence_turns_pages_so_the_spoken_word_is_visible():
    words = [f"word{i}" for i in range(60)]
    for n in range(1, 61):
        shown, full = orb.page(words, n)
        assert shown.split()[-1] == words[n - 1] and full.startswith(shown) and len(full) <= 140


def bare_orb(state, still=False):
    o = orb.Orb.__new__(orb.Orb)
    o.q, o.state, o.old, o.visible, o.still, o.since = orb.queue.Queue(), state, None, True, still, 0.0
    o.scale, o.amp, o.target, o.drawn, o.text = 1.0, 0.0, 0.0, None, ""
    o.waits, o.frames, o.pic = [], [], 0
    o.root = types.SimpleNamespace(after=lambda ms, fn: o.waits.append(ms), withdraw=lambda: None)
    o.cv = types.SimpleNamespace(itemconfig=lambda *a, **k: o.frames.append(k))
    return o


@pytest.mark.parametrize("state,still,frames,wait", [
    ("thinking", False, 5, 33),  # moving
    ("confirm", False, 1, 100), ("error", False, 1, 100), ("idle", False, 1, 100),  # still states draw once
    ("thinking", True, 1, 100), ("listening", True, 1, 100)])  # Windows' animations are off
def test_only_moving_states_redraw(monkeypatch, state, still, frames, wait):
    monkeypatch.setattr(orb.ImageTk, "PhotoImage", lambda im: im)
    o = bare_orb(state, still)
    clock = iter(range(1, 100))
    monkeypatch.setattr(orb.time, "monotonic", lambda: next(clock))
    for _ in range(5):
        o._tick()
    assert len(o.frames) == frames and o.waits[-1] == wait


def test_hidden_orb_draws_nothing():
    o = bare_orb("thinking")
    o.hide()
    for _ in range(5):
        o._tick()
    assert o.frames == [] and set(o.waits) == {100}


# --- risky actions ---
@pytest.mark.parametrize("tool", ["shutdown", "shutdown()", " shutdown ", "shutdown(now)"])
def test_risky_tool_asks_however_the_model_spells_it(ui, monkeypatch, tool):
    reply = {"say": "", "actions": [{"tool": tool, "args": {}}]}
    assert talk(monkeypatch, reply, "band karo", "nahi") == []
    assert any(s == "confirm" for s, _ in ui.seen)
    assert talk(monkeypatch, reply, "band karo", "") == []  # silence is a no
    assert talk(monkeypatch, reply, "band karo", "haan") == ["shutdown"]


def test_every_risky_tool_still_needs_a_yes(ui, monkeypatch):
    assert main.CONFIRM >= {"run_command", "whatsapp", "close_app", "lock_pc", "shutdown", "restart_pc"}
    for tool in main.CONFIRM:
        assert talk(monkeypatch, {"say": "", "actions": [{"tool": tool}]}, "kar do isko", "kya?") == []


def test_question_shows_exactly_what_will_happen(ui, monkeypatch):
    talk(monkeypatch, {"say": "", "actions": [{"tool": "run_command", "args": {"command": "Remove-Item x.txt"}}]}, "kar do isko", "na")
    _, text = [s for s in ui.seen if s[0] == "confirm"][-1]
    assert "Remove-Item x.txt" in text and "haan / na" in text
    ask, exact = tools.question({"tool": "whatsapp", "args": {"name": "Rahul", "message": "kal milte hain"}})
    assert "Rahul" in ask and exact == "kal milte hain"
    long = tools.question({"tool": "run_command", "args": {"command": "a" * 500 + "\n\n\n; hidden"}})[1]
    assert "\n" not in long and "aur akshar" in long  # a cut is never silent


def test_hindi_no_beats_ok():
    assert not voice.is_yes("ok मत करो") and not voice.is_yes("haan नहीं")


def test_parse_reply_drops_malformed_actions():
    r = brain.parse_reply('{"say": "ok", "actions": [null, "x", {"tool": "note", "args": [["text", "y"]]}]}')
    assert r["actions"] == [{"tool": "note", "args": {}}]
    assert brain.parse_reply('{"say": "ok", "actions": null}')["actions"] == []


def test_one_word_answer_is_not_taken_for_her_name(ui, monkeypatch):
    thought = []
    replies = iter([{"say": "Kya karu?", "actions": [], "expect_reply": True}, {"say": "", "actions": []}])
    fake = types.SimpleNamespace(think=lambda t: thought.append(t) or next(replies), tell=lambda t: None)
    main.converse(FakeEars("ek kaam hai", "karo"), fake, trusted=True)
    assert thought == ["ek kaam hai", "karo"]


# --- problems ---
def test_failed_action_is_not_ticked_off(ui, monkeypatch):
    monkeypatch.setattr(tools, "TOOLS", {"volume": lambda: 1 / 0})
    fake = types.SimpleNamespace(think=lambda t: {"say": "Kar diya", "actions": [{"tool": "volume", "args": {}}]}, tell=lambda t: None)
    main.converse(FakeEars("volume"), fake, trusted=True)
    assert ui.said[-1] == "Volume nahi ho paya. Ek baar phir bolo." and ui.current == "error"
    assert tools.trouble("open_app", "Opened chrome (now in front: x nahi mila)") == ""


@pytest.mark.parametrize("err,key,want", [
    (requests.ConnectionError("x"), "k", "no_internet"), (requests.Timeout("x"), "k", "no_internet"), (401, "k", "bad_key"),
    (429, "k", "busy"), (503, "k", "busy"), (None, "", "no_key")])
def test_brain_says_why_it_cannot_answer(monkeypatch, tmp_path, err, key, want):
    from memory import Memory
    b = brain.Brain({"name": "Astra", "llm": {"provider": "aether"}}, Memory(tmp_path / "kb.json"))
    monkeypatch.setattr(keys, "keys", lambda p: [key] if key and p == "AETHER_API_KEY" else [])
    monkeypatch.setattr(keys, "load_user_keys", lambda: None)

    def post(*a, **k):
        if isinstance(err, int):
            r = requests.Response()
            r.status_code = err
            return r
        raise err
    monkeypatch.setattr(requests, "post", post)
    monkeypatch.setattr(b, "_ollama", lambda m: (_ for _ in ()).throw(requests.ConnectionError("no ollama")))
    monkeypatch.setattr(brain, "screen", lambda: "")
    reply = b.think("hello")
    assert reply["problem"] == want and reply["say"] == doctor.PROBLEMS[want] and reply["actions"] == []


def test_problems_have_an_orb_sign_and_a_next_step(ui):
    for kind, text in doctor.PROBLEMS.items():
        main.problem(kind, FakeEars())
        assert ui.current in orb.PROBLEM and ui.seen[-1][1] == text
        assert "." in text.rstrip(".") and len(text) < 150  # what happened, then what to do


def test_missing_mic_is_explained_once_then_she_recovers(ui, monkeypatch):
    tries = iter([voice.MicError("none"), voice.MicError("none"), None])

    class Ears(FakeEars):
        def open_mic(self):
            if e := next(tries):
                raise e
    monkeypatch.setattr(main, "mic_blocked", lambda: False)
    monkeypatch.setattr(main, "manual", types.SimpleNamespace(is_set=lambda: False, clear=lambda: None, wait=lambda s: None))
    main.need_mic(Ears())
    assert ui.said == [doctor.PROBLEMS["no_mic"]] and ui.current == "done"


def ears_with(blocks):
    e = voice.Ears.__new__(voice.Ears)
    e.cfg, e.q, e.stream, e.paused = {"silence_seconds": 0.5, "max_listen_seconds": 15}, voice.queue.Queue(), object(), False
    e.vad = types.SimpleNamespace(is_speech=lambda *_: False)
    e.wake = types.SimpleNamespace(Reset=lambda: None)
    for b in blocks:
        e.q.put(b)
    return e


def test_unplugged_mic_never_hangs(monkeypatch):
    monkeypatch.setattr(voice, "STALL", 0.05)
    with pytest.raises(voice.MicError):
        ears_with([]).listen(keep=True)
    with pytest.raises(voice.MicError):
        ears_with([]).wait_for_wake()


def test_muted_mic_is_noticed_but_a_quiet_room_is_not(monkeypatch):
    clock = iter(range(0, 100, 2))
    monkeypatch.setattr(voice.time, "time", lambda: next(clock))
    with pytest.raises(voice.MicError, match="only silence"):
        ears_with([bytes(8000)] * 9).listen(keep=True)
    clock = iter(range(0, 100, 2))
    assert ears_with([b"\x01\x00" * 4000] * 9).listen(keep=True) == ""


def test_no_speaker_still_shows_the_words_and_hears_again(monkeypatch):
    o = FakeOrb()
    monkeypatch.setattr(main, "orb", o, raising=False)
    monkeypatch.setattr(main.time, "sleep", lambda s: None)
    monkeypatch.setattr(main.mouth, "synth", lambda t: (None, None))
    monkeypatch.setattr(main.Mouth, "offline_say", staticmethod(lambda t: 1 / 0))
    ears = FakeEars()
    assert main.say("Theek hai.", ears) is False
    assert ("speaking", "Theek hai.") in o.seen and ears.paused is False


def test_ready_text_owns_up_to_taken_hotkeys(monkeypatch):
    monkeypatch.delenv("ASTRA_NO_SWITCH_KEY", raising=False)
    assert main.ready_text("ctrl+alt+n") == 'Main ready hoon. "Astra" bolo ya Ctrl+Alt+N dabao.'
    monkeypatch.setattr(main, "no_hotkey", types.SimpleNamespace(is_set=lambda: True))
    monkeypatch.setenv("ASTRA_NO_SWITCH_KEY", "1")
    text = main.ready_text("ctrl+alt+n")
    assert "dabao" not in text and "koi aur app" in text and "right-click" in text


# --- doctor and switch ---
def test_doctor_separates_must_fix_from_optional(monkeypatch, capsys):
    monkeypatch.setattr(doctor, "checks", lambda: iter([("Brain", True, "", True), ("Groq key", False, "get one", False)]))
    assert doctor.main() == 0
    assert "everything she needs" in capsys.readouterr().out
    monkeypatch.setattr(doctor, "checks", lambda: iter([("Microphone", False, "plug one in", True)]))
    assert doctor.main() == 1
    out = capsys.readouterr().out
    assert "FIX" in out and "-> plug one in" in out


def test_switch(monkeypatch):
    calls = []
    monkeypatch.setattr(switch, "turn_on", lambda: calls.append("on"))
    monkeypatch.setattr(switch, "turn_off", lambda: calls.append("off"))
    monkeypatch.setattr(switch.winsound, "Beep", lambda *a: calls.append("beep"))
    for running in (False, True):
        monkeypatch.setattr(switch, "running", lambda r=running: r)
        switch.on_message(switch.WM_HOTKEY)
        switch.on_message(switch.WM_OPEN)
    assert calls == ["on", "on", "off", "beep"]  # the Start menu never turns her off


def test_switch_reports_a_crash_but_not_a_normal_stop(monkeypatch):
    warned = []
    monkeypatch.setattr(switch, "warn", warned.append)
    crashed, quit_ok = types.SimpleNamespace(wait=lambda: 1), types.SimpleNamespace(wait=lambda: 0)
    for proc, current in ((crashed, crashed), (quit_ok, quit_ok), (crashed, None)):
        monkeypatch.setattr(switch, "astra", current)
        switch.watch(proc)
    assert len(warned) == 1 and "doctor.py" in warned[0]

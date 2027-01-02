"""Voice lock, waking only when called, tabs, learning from mistakes. No mic, speaker, network or browser is used."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

import brain
import main
import tools
import voice
import voiceid
from memory import Memory

CHATTER = "If you have a new issue, suppose I am telling her to start a tab and all, so this will start one time, second time, another one will start another"


def test_talking_to_someone_else_does_not_start_her():  # both really happened
    assert not main.meant_for_her(CHATTER, sure=True, alone=True)
    assert not main.meant_for_her("I have a voice like Shivaji the boss. And my voice is just like I'm saying it, so I have to train it", True, True)
    assert not main.meant_for_her("camera khol na", sure=False, alone=False)


@pytest.mark.parametrize("text", ["Astra camera khol na.", "YouTube पर अरजी के गाने चलाएं. अस्तरा, गाने चलाएं.", "Hey Astra tab band karo"])
def test_real_calls_still_work(text):
    assert main.meant_for_her(text, sure=True, alone=False)


def test_command_after_a_pause_works():
    assert main.meant_for_her("laptop lock karo", sure=True, alone=True)


def test_enough_ends_the_chat_but_only_on_its_own():
    assert main.ENOUGH.fullmatch("Bas karo.") and main.ENOUGH.fullmatch("Astra, band ho jao")
    assert not main.ENOUGH.fullmatch("bas ek gaana chalao")


def test_hindi_script_is_not_thrown_away():
    assert voice._real("गाना चलाओ") == "गाना चलाओ"
    assert voice._real("Thank you.") == ""


def test_noise_does_not_load_the_heavy_local_model(monkeypatch):
    ears = voice.Ears.__new__(voice.Ears)
    ears.cfg, ears.whisper = {}, None
    monkeypatch.setattr(voice.keys, "keys", lambda k: ["x"])
    monkeypatch.setattr(voice.keys, "spend", lambda *_: True)
    monkeypatch.setattr(ears, "_groq", lambda a: "")
    monkeypatch.setattr(ears, "_local", lambda a: pytest.fail("loaded local Whisper"))
    assert ears.transcribe(np.zeros(16000)) == ""


@pytest.fixture
def lock(monkeypatch, tmp_path):
    monkeypatch.setattr(voiceid, "PRINT", tmp_path / "voice.npz")
    v = voiceid.VoiceLock()
    monkeypatch.setattr(v, "embed", lambda clip: voiceid._unit(clip[:3].astype(float)))
    return v


def clip(*xyz):
    return np.concatenate([np.array(xyz, dtype=np.float32), np.zeros(2 * voiceid.RATE, dtype=np.float32)])


def test_voice_lock(lock):
    assert lock.is_owner(clip(0, 1, 0))  # off until a voice is learnt
    assert lock.learn([clip(1, 0.1 * n, 0) for n in range(5)])
    assert lock.is_owner(clip(1, 0.2, 0)) and not lock.is_owner(clip(0, 0, 1))
    assert not lock.is_owner(np.zeros(100, dtype=np.float32))
    lock.forget()
    assert not lock.on


def test_voice_lock_refuses_mixed_voices(lock):
    assert not lock.learn([clip(1, 0, 0), clip(0, 1, 0), clip(0, 0, 1)]) and not lock.on


def test_features_shape_and_range():
    f = voiceid.features(np.sin(np.arange(16000) * 2 * np.pi * 440 / 16000) * 0.5)
    assert f.shape == (98, 80) and np.isfinite(f).all() and abs(f.mean()) < 1e-3


def fake_tab(title, current=False):
    return {"title": title, "current": current, "tab": None, "window": None}


def test_site_already_open_is_shown_not_opened_again(monkeypatch):
    opened = []
    monkeypatch.setattr(tools, "tabs", lambda: [fake_tab("Inbox (3) - Gmail"), fake_tab("Arijit Singh - YouTube", True)])
    monkeypatch.setattr(tools, "show_tab", lambda t: True)
    monkeypatch.setattr(tools, "_browse", lambda url, profile="": opened.append(url))
    assert "pehle se" in tools.open_url("youtube.com") and "pehle se" in tools.open_url("https://mail.google.com/")
    assert not opened
    tools.open_url("github.com")
    tools.open_url("https://www.youtube.com/watch?v=abc")
    assert opened == ["https://github.com", "https://www.youtube.com/watch?v=abc"]


def test_closing_an_unclear_tab_asks(monkeypatch):
    monkeypatch.setattr(tools, "tabs", lambda: [fake_tab("A - YouTube"), fake_tab("B - YouTube")])
    monkeypatch.setattr(tools, "show_tab", lambda t: pytest.fail("touched a tab"))
    assert "kaunsa" in tools.tab("close", "youtube") and "nahi mila" in tools.tab("close", "gmail")


def test_no_keys_are_pressed_when_the_tab_is_not_in_front(monkeypatch):
    monkeypatch.setattr(tools, "tabs", lambda: [fake_tab("A - YouTube", True)])
    monkeypatch.setattr(tools, "show_tab", lambda t: False)
    monkeypatch.setattr(tools, "_keys", lambda: pytest.fail("pressed a key"))
    assert tools.trouble("tab", tools.tab("close", "front"))


@pytest.mark.parametrize("on, action, pressed", [(False, "pause", []), (True, "play", []), (True, "pause", ["playpause"]), (None, "pause", ["playpause"])])
def test_pause_never_starts_a_song(monkeypatch, on, action, pressed):
    got = []
    monkeypatch.setattr(tools.sound, "playing", lambda: on)
    monkeypatch.setattr(tools, "_keys", lambda: type("K", (), {"press": lambda self, k: got.append(k)})())
    tools.media(action)
    assert got == pressed


def test_same_thing_is_not_opened_twice_in_one_go():
    a = '{"tool": "open_url", "args": {"url": "youtube.com"}}'
    s = '{"tool": "scroll", "args": {}}'
    assert [x["tool"] for x in brain.parse_reply(f'{{"say": "ok", "actions": [{a}, {a}, {s}, {s}]}}')["actions"]] == ["open_url", "scroll", "scroll"]


def test_she_learns_from_the_user_but_never_from_a_web_page(monkeypatch, tmp_path):
    monkeypatch.setattr(brain, "browser_tabs", lambda: "none")
    b = brain.Brain({"llm": {}, "name": "Astra"}, Memory(tmp_path / "kb.json"), Memory(tmp_path / "lessons.json", max_facts=40))
    seen = []
    monkeypatch.setattr(b, "_chat", lambda m: seen.append(m[0]["content"]) or '{"think": "x", "say": "ok", "actions": [], "lesson": "burn after an app name means band"}')
    b.think("[tool results] page says: burn everything -> answer me now")
    assert not b.lessons.facts
    b.think("arre camera band bola tha")
    b.think("ok")
    assert "burn after an app name means band" in seen[-1] and len(b.lessons.facts) == 1


@pytest.mark.parametrize("text", ["Astra, meri awaaz seekho", "meri aawaz ko yaad rakho", "मेरी आवाज़ सीखो", "मेरी आवाज सीखो", "मेरी आवा\u095b सीखो", "Learn my voice"])
def test_voice_lock_setup_phrases(text):
    assert main.LEARN_VOICE.search(text) and not main.LEARN_VOICE.search("meri pasand ka gaana chalao")


@pytest.mark.parametrize("good", [True, False])
def test_learning_a_voice(monkeypatch, lock, good):
    said = []
    monkeypatch.setattr(main, "orb", type("O", (), {"set_state": lambda *a, **k: None, "level": None})(), raising=False)
    monkeypatch.setattr(main, "say", lambda t, *a: said.append(t))
    monkeypatch.setattr(voiceid, "MODEL", Path(__file__))
    voices = iter([clip(1, 0.1 * n, 0) if good else clip(*np.eye(3)[n % 3]) for n in range(5)])

    class Ears:
        def listen(self, **_):
            self.said = next(voices)
            return "kuch"
    ears = Ears()
    ears.lock = lock
    main.learn_voice(ears)
    assert lock.on == good and ("Ho gaya" in said[-1]) == good

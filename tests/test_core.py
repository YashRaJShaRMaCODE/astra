import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import tools
from brain import parse_reply
from voice import is_yes


def test_parse_reply_json_inside_text():
    r = parse_reply('sure {"say": "Opening", "actions": [{"tool": "open_app", "args": {"name": "chrome"}}]}')
    assert r["say"] == "Opening" and r["actions"][0]["tool"] == "open_app" and r["expect_reply"] is False


def test_parse_reply_garbage_falls_back_to_speech():
    assert parse_reply("hello there") == {"say": "hello there", "actions": [], "expect_reply": False}


def test_yes_no_hinglish():
    assert is_yes("haan kar do") and is_yes("Yes please")
    assert not is_yes("nahi") and not is_yes("no don't")
    assert not is_yes("what?") and is_yes("haan abhi karo now")


def test_risky_tools_marked():
    assert {"run_command", "shutdown", "close_app", "lock_pc"} <= tools.RISKY
    assert "open_app" not in tools.RISKY


def test_execute_note_and_unknown(tmp_path):
    f = tmp_path / "n.md"
    assert tools.execute({"tool": "note", "args": {"text": "buy milk"}}, notes_file=str(f)) == "Note saved"
    assert "buy milk" in f.read_text(encoding="utf-8")
    assert tools.execute({"tool": "hack"}).startswith("Unknown tool")


def test_execute_reports_errors():
    assert "failed" in tools.execute({"tool": "volume", "args": {"direction": "sideways"}})


def test_media_tool_registered():
    assert "media" in tools.TOOLS and "media(" in tools.TOOL_DOCS


def test_memory_learns_recalls_and_compacts(tmp_path):
    from memory import Memory
    m = Memory(tmp_path / "kb.json", max_facts=2)
    m.learn(["Yash loves Honey Singh songs", "Yash drinks cold coffee"])
    assert "Yash loves Honey Singh songs" in m.recall("play honey singh")
    m.learn(["Yash loves Arijit Singh songs now"], forget=["Yash loves Honey Singh songs"])
    texts = [f["text"] for f in Memory(tmp_path / "kb.json").facts]
    assert "Yash loves Honey Singh songs" not in texts and len(texts) <= 2
    m.learn(["Yash uses VS Code", "Yash wakes at 7"])
    assert len(m.facts) == 2 and list((tmp_path / "archive").glob("kb-*.jsonl"))


def test_answer_tools_registered():
    assert {"lookup", "weather"} <= set(tools.TOOLS)


def test_calc_is_exact_and_safe():
    assert tools.calc("245 x 18") == "245 x 18 = 4,410"
    assert "failed" in tools.execute({"tool": "calc", "args": {"expression": "__import__('os')"}})


def test_called_only_when_sentence_opens_with_name():
    from main import called
    for yes in ["Hey Astra, calculator kholo", "हे एस्ट्रा कैमरा खोलो", "K-Astra gaana band karo", "Jarvis volume kam karo", "wake up Astra youtube kholo"]:
        assert called(yes), yes
    for no in ["maine bola ye extra dekh lo", "आज Iron Man देखी, Jarvis कूल था", "The delivery area is large", "मम्मी ने बोला"]:
        assert not called(no), no


def test_howto_finds_recipe():
    import brain
    assert "Get-PSDrive" in brain.howto("disk space kitni bachi hai").splitlines()[0]
    assert "personal profile" in brain.howto("youtube kholo personal chrome se")


def test_reply_keeps_hindi_matras():
    import brain
    assert brain.parse_reply('{"say": "ठीक है, कर दिया"}')["say"] == "ठीक है, कर दिया"


def test_opening_things_cannot_run_commands(monkeypatch, tmp_path):
    ran = []
    monkeypatch.setattr(tools.subprocess, "Popen", lambda *a, **k: ran.append(a))
    monkeypatch.setattr(tools.os, "startfile", lambda p: ran.append(p), raising=False)
    for bad in ['notepad & del x', 'x" & calc "', "a|b", "%COMSPEC% /c calc", "x > y"]:
        tools.open_app(bad)
    bat = tmp_path / "evil.bat"
    bat.write_text("calc")
    tools.open_path(str(bat))
    assert ran == []
    tools.open_app("notepad")
    assert ran == [('start "" "notepad"',)]

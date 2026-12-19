# Aria — savage Gen-Z voice buddy for your laptop

Aria stays hidden. Say **"Aria"** or press **Ctrl+Alt+N** and a tiny orb pops up at the bottom-centre; it hides again when done. Talk while you keep working. 100% free and works without internet: brain (Ollama), ears (Vosk + Whisper) and offline voice (Piper) all run on your laptop. With internet she uses the nicer edge-tts voice.

## Start
Double-click `start.bat`. It starts only a tiny switch (~20 MB). Press **Ctrl+Esc** to turn Aria on (high beep), Ctrl+Esc again to turn her off (low beep): Aria and Ollama are killed, the mic is released and the RAM is freed.
Auto-start with Windows: press Win+R, type `shell:startup`, and drop a shortcut to `start.bat` there.

## What she can do
Open apps and sites, Google/YouTube search, type text into the open window, press shortcuts (e.g. "save karo" → ctrl+s), volume, screenshots, notes (`Documents/nova_notes.md`), reminders, PowerShell commands.
Full access: she runs PowerShell, closes apps, locks etc. without asking. Only tools in `confirm_tools` (default: shutdown) need a spoken "haan". Music: "gaana band karo", "agla gaana".
If she needs more details she asks and keeps listening — no need to say "Nova" again.

## Orb
Tiny native orb (Tkinter): truly transparent, no taskbar button, works over every app. Soft "ting" when she wakes. Click to talk, right-click to quit. Hotkey in `config.json` (`hotkey`).

## Ring colours
purple idle · teal listening · purple thinking · pink speaking · orange working · red error

## Settings (`config.json`)
- `name`, `wake_words` — rename her (wake words must be English words the Vosk model knows)
- `ollama_model` — `qwen2.5:3b` (default, ~2 GB RAM). Lighter: `qwen2.5:1.5b`
- `voice`, `voice_rate`, `voice_pitch` — online voice; `offline_voice` — Piper model path
- `keep_alive` / `num_ctx` — brain unloads after idle time (saves RAM); smaller context = less RAM
- old `voice` example — e.g. `hi-IN-SwaraNeural` for Hindi, `en-IN-PrabhatNeural` male
- `whisper_model` — `base` (fast) or `small` (better Hinglish, slower)
- Optional cloud brain: set `provider` to `groq` and env var `GROQ_API_KEY` (free tier)

## Built on (open source)
[Vosk](https://github.com/alphacep/vosk-api) wake word · [faster-whisper](https://github.com/SYSTRAN/faster-whisper) speech-to-text · [Ollama](https://github.com/ollama/ollama) local LLM · [edge-tts](https://github.com/rany2/edge-tts) voice · [Piper](https://github.com/rhasspy/piper) offline voice · [miniaudio](https://github.com/irmen/pyminiaudio) playback · [PyAutoGUI](https://github.com/asweigart/pyautogui) keyboard control.
Looked at and not used: [RealtimeSTT](https://github.com/KoljaB/RealtimeSTT) and [openWakeWord](https://github.com/dscripka/openWakeWord) (custom names need model training; Vosk grammar spotting works for any name instantly).

## Dev
`.venv\Scripts\python -m pytest -q` · `.venv\Scripts\ruff check .`

## Memory (knowledge base)
- `data/kb.json` holds what Aria remembers. She adds facts herself while you talk ("yaad rakhna ...") and drops wrong ones.
- Max 400 live facts; older unused ones move to `data/archive/kb-YYYY-MM.jsonl`.
- GitHub backup (optional, one-time): create a **private** repo, then
  `cd data/archive && git init && git remote add origin <repo-url> && git branch -M main`.
  After that every archive is committed and pushed automatically.

## Captions
Shown only when no earphones/headphones are the default speaker.

## Knowledge playbook
`knowledge/playbook.md` holds ~150 laptop recipes (`keywords :: how`). For each request the brain adds the
best-matching lines to its prompt, so new skills are one line of text: add a line, restart Aria.

## Browser profile
Everything opens in the Chrome profile set by `chrome_profile` in config.json (default `Default`).
Say a profile's name ("EatItAll wale profile se") to use another one.

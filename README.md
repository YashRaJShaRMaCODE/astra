# Astra

A voice agent for your Windows laptop. Say **"Astra"**, tell her what you want in Hindi, English or Hinglish, and she does it: opens apps and sites, plays music, types for you, reads your screen, takes notes, runs your own routines, reminds you, runs PowerShell, and remembers what matters to you.

Astra is part of the [Aether](https://aether-yrs.vercel.app) family: chat in the browser, talk to Astra on your desktop, one account and one API key for both.

## Install

Open PowerShell and run:

```powershell
irm https://raw.githubusercontent.com/YashRaJShaRMaCODE/astra/main/install.ps1 | iex
```

The installer sets up Python, downloads the offline wake-word model and voice, asks for your Aether API key (make one at [aether-yrs.vercel.app/keys](https://aether-yrs.vercel.app/keys)), adds Astra to the Start menu and to Windows startup, and starts her. Run it again to update: your memory and `config.json` stay.

## Use

- Astra starts with Windows. **Ctrl+Alt+A** turns her off (low beep) or on (high beep). Off means no mic and no RAM used. Opening Astra from the Start menu also turns her on.
- Click her picture to talk again; right-click it for your plan or to turn her off.
- Say **"Astra"** (or "Hey Astra", or "Jarvis"), or press **Ctrl+Alt+N**. She appears at the bottom corner of the screen while she listens and hides when she is done.
- Talk while you work. If she needs a detail she asks and keeps listening.
- Risky actions (shutdown, restart, lock, closing an app, PowerShell, WhatsApp messages) wait for a spoken "haan". The orb shows exactly what will run or be sent while she waits; silence or anything unclear means no.
- **"Astra so jao"** / "chup raho" puts her to sleep: she ignores everything until **"Astra jaag jao"** or the hotkey.
- She knows which window is in front: "ise band karo" closes it, "X search karo" on YouTube searches right there.
- **Routines**: "jab main bolu kaam shuru, to VS Code kholo aur gaana chalao". From then on "kaam shuru karo" does both.
- **Reminders**: "har ghante paani yaad dilana", "20 minute baad chai". They survive a restart. "Paani wala reminder band karo" stops one.
- "Mera din kya hai" reads out what is saved; "is hafte kya kiya" counts what she did. Only the names of the jobs are counted, on your laptop.
- Something not working? The orb says what is wrong and what to do. For a full checklist run `.venv\Scripts\python doctor.py` in `%LOCALAPPDATA%\Astra`.

What the sign beside her face means (each has its own shape, so you never need the colour):

| Sign | Means |
|---|---|
| no sign | ready |
| ring of dots | waking up |
| ball with sound waves | listening |
| three dots | thinking |
| voice bars | speaking |
| ball with a travelling arc | working |
| tick | done |
| yellow question mark | waiting for your "haan" or "na" |
| moon | asleep |
| red triangle | something went wrong |
| crossed-out mic, Wi-Fi or key | no microphone, no internet, no working AI key |

With Windows' "Animation effects" switched off, the orb stays still. With earphones on, it hides captions you can already hear, but always shows questions and problems.

## Free and Pro

Everything above is free, with up to 3 routines and 3 repeating reminders. Pro takes those two limits away and lets a routine run by itself at a set time each day. A new Aether key starts with 14 days of Pro, no card asked. When Pro ends nothing is deleted: the first 3 of each keep working and the rest wait.

Your Aether account decides the plan. Right-click her and choose "My plan" to see it.

## How she works

| Part | Online | Offline fallback |
|---|---|---|
| Wake word | | [Vosk](https://github.com/alphacep/vosk-api) grammar spotting (any name, no training) |
| Ears | Groq Whisper (if `GROQ_API_KEY` is set) | [faster-whisper](https://github.com/SYSTRAN/faster-whisper) |
| Brain | Aether API (`AETHER_API_KEY`), then Groq | [Ollama](https://github.com/ollama/ollama) (`qwen2.5:3b`) |
| Voice | edge-tts (online, no RAM) | Piper on-device. Optional: put [Kokoro](https://github.com/thewh1teagle/kokoro-onnx) in `models/kokoro` and set `"local_voice": true` (over 1 GB of RAM) |
| Voice lock | | [WeSpeaker](https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM) ResNet34-LM (CC BY 4.0) on-device |
| Hands | ~40 tools: apps, browser, keyboard, volume, screenshots, screen OCR, camera, PowerShell | same |

With an Aether key every request counts against your Aether account, so usage shows up on the Aether usage page.

`knowledge/playbook.md` holds ~150 laptop recipes (`keywords :: how`). For each request the best-matching lines go into the prompt, so a new skill is one line of text.

## Settings (`config.json`)

- `name`, `wake_words`, `wake_variants`: rename her. Wake words must be English words the Vosk model knows.
- `llm.aether_model`: `auto/best-fast` (default), `auto/best`, or any model name Aether lists.
- `llm.ollama_model`: local brain. Lighter: `qwen2.5:1.5b`.
- `voice`, `voice_rate`, `voice_pitch`: online voice (e.g. `hi-IN-SwaraNeural`). `offline_voice`: Piper model path.
- `whisper_model`: `base` (fast) or `small` (better Hinglish).
- `chrome_profile`: which Chrome profile links open in. Say a profile's name to use another one.

## Memory

`data/kb.json` holds what Astra remembers. She adds facts herself ("yaad rakhna ...") and drops wrong ones. Up to 400 live facts; older ones move to `data/archive/`. Your memory never leaves your laptop unless you set up the optional private Git backup in `data/archive`.

## Develop

```powershell
py -3.12 -m venv .venv; .venv\Scripts\pip install -r requirements.txt ruff
.venv\Scripts\python -m pytest -q tests
.venv\Scripts\ruff check .
```

`tests/sim.py` speaks commands into her ears with TTS and checks the whole pipeline end to end.

## Credits

Built on open-source work: Vosk, faster-whisper, Ollama, edge-tts, Piper, miniaudio, PyAutoGUI, webrtcvad. Ideas studied from [pipecat](https://github.com/pipecat-ai/pipecat), [RealtimeSTT](https://github.com/KoljaB/RealtimeSTT), [openWakeWord](https://github.com/dscripka/openWakeWord), [Agent-S](https://github.com/simular-ai/Agent-S) and [Handy](https://github.com/cjpais/Handy). Each keeps its own license.

MIT License. Built by [Yash Raj Sharma](https://yashrajsharma.is-a.dev).

## Only your voice

Say **"Astra, meri awaaz seekho"** and read five lines aloud. After that she ignores other people, the TV and songs. "Astra, voice lock hatao" turns it off. The voiceprint stays in `data/voice.npz` on your laptop. It is a filter, not a password: a good recording of you can pass it, so risky actions still ask first.

## Learning from mistakes

When you correct her ("ye nahi, Gmail bola tha") she writes herself a short rule in `data/lessons.json` and follows it next time. Delete a line there to make her forget it. Rules can never skip the question before a risky action.

What you say, the titles of open windows and tabs (never private ones), and the memories and rules that matter are sent to the AI service that answers (Groq or Aether).

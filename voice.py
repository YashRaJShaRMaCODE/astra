"""Ears (wake word + speech-to-text) and mouth (text-to-speech). All free."""
import asyncio
import io
import json
import queue
import re
import time
import wave
from pathlib import Path

import numpy as np
import webrtcvad

import keys
from voiceid import VoiceLock

RATE, BLOCK = 16000, 4000  # 0.25 s blocks
STALL = 4  # seconds without a block: the mic is gone

YES = ("yes", "yeah", "yep", "sure", "ok", "okay", "haan", "ha", "han", "kar do", "go ahead", "allow", "theek")


NO = ("no", "nahi", "nahin", "mat", "don't", "dont", "cancel", "ruko", "nope")
NO_HINDI = ("नहीं", "नही", "मत", "रुको", "कैंसल")  # "ok, मत करो" is a no


def is_yes(text):
    t = " " + " ".join(re.findall(r"[a-z']+", text.lower())) + " "
    return any(f" {w} " in t for w in YES) and not any(f" {n} " in t for n in NO) and not any(n in text for n in NO_HINDI)


class MicError(Exception):
    """No usable microphone: missing, unplugged, blocked or sending pure silence."""


class Ears:
    def __init__(self, cfg):
        from vosk import KaldiRecognizer, Model, SetLogLevel

        if not Path(cfg["vosk_model"]).exists():
            raise FileNotFoundError(cfg["vosk_model"])
        SetLogLevel(-1)
        self.cfg = cfg
        self.wake_words = [w.lower() for w in cfg["wake_words"]]
        # Grammar-limited recognizer: only listens for the wake words -> very cheap on CPU
        self.wake = KaldiRecognizer(Model(cfg["vosk_model"]), RATE,
                                    json.dumps(self.wake_words + ["[unk]"]))
        self.wake.SetWords(True)  # per-word confidence: grammar mode otherwise hears "astra" in any chatter
        self.min_conf = cfg.get("wake_confidence", 0.6)
        self.whisper = None  # loaded only if cloud STT fails (saves ~300 MB RAM)
        self.q = queue.Queue()
        self.stream, self.tried = None, False  # open_mic() starts it
        self.paused = False
        self.barge = 0
        self.vad = webrtcvad.Vad(2)
        self.lock = VoiceLock()

    def open_mic(self):
        """Start (or restart) the microphone; raises MicError if there is none."""
        import sounddevice as sd
        try:
            if self.tried:  # PortAudio lists devices only once: start afresh (closes the old stream) to see a new mic
                sd._terminate()
                sd._initialize()
            self.tried = True
            self.stream = sd.RawInputStream(samplerate=RATE, blocksize=BLOCK, dtype="int16", channels=1,
                                            callback=lambda d, *_: self.q.put(bytes(d)))
            self.stream.start()
        except Exception as e:
            self.stream = None
            raise MicError(str(e)) from e

    def talking_over(self):
        """Non-blocking barge-in check while Astra speaks: True once the user has talked for ~0.5 s."""
        while not self.q.empty():
            raw = self.q.get_nowait()
            voiced = sum(self.vad.is_speech(raw[i:i + 960], RATE) for i in range(0, len(raw) - 959, 960))
            self.barge = self.barge + 1 if voiced >= 5 else 0
            self.recent = (getattr(self, "recent", []) + [raw])[-8:]  # keep what they said so listen() hears it
        return self.barge >= 2

    def _drain(self):
        while not self.q.empty():
            self.q.get_nowait()

    def flush(self):
        """Forget audio heard while Astra was talking, so she never wakes herself."""
        self._drain()
        self.wake.Reset()

    def wait_for_wake(self, stop=lambda: False):
        self.flush()  # drop audio + half-heard words from the last conversation
        self.recent, self.sure, self.alone = [], False, False  # audio of the current utterance, so "Astra, calculator kholo" in one breath works
        last = time.time()
        while not stop():
            try:
                data = self.q.get(timeout=0.3)
            except queue.Empty:
                if self.stream and time.time() - last > STALL:
                    raise MicError("no sound blocks") from None
                continue
            last = time.time()
            if self.paused:
                continue
            self.recent = (self.recent + [data])[-28:]
            if not self.wake.AcceptWaveform(data):
                continue
            res = json.loads(self.wake.Result()).get("result", [])
            names = {w.split()[-1] for w in self.wake_words}
            hit = [r for r in res if r["word"] in names and r["conf"] >= self.min_conf]
            opener = hit and len(res[:res.index(hit[0])]) <= 4 and all(
                r["word"] in ("hey", "ok", "[unk]") for r in res[:res.index(hit[0])])  # name opens the sentence
            if any(r["word"] in names for r in res) and not opener:
                print("wake rejected:", [(r["word"], round(r["conf"], 2)) for r in res], flush=True)
            if opener:  # name must open the sentence; chatter mentioning it is ignored
                long = hit[0].get("end", 0.5) - hit[0].get("start", 0)
                print("wake:", [(r["word"], round(r["conf"], 2)) for r in res], f"{long:.1f}s", flush=True)
                self.sure = hit[0]["conf"] >= 0.9
                # Only her name was said, at a normal pace (a whole sentence can also be squeezed into "astra"): answer at once
                self.alone = self.sure and long <= 1.0 and all(r["word"] != "[unk]" for r in res)
                return True
            self.recent = self.recent[-4:]  # sentence over: keep 1 s pre-roll, older chatter never leaks in
        return False

    def listen(self, on_level=lambda lvl: None, keep=False, on_end=lambda: None):
        """Record until the user stops talking (WebRTC VAD endpointing), then transcribe.
        keep=True keeps audio already buffered (user often starts talking right after "Astra").
        on_end runs when recording stops, before the slower speech-to-text."""
        if not keep:
            self._drain()
        frames = [np.frombuffer(b, dtype=np.int16) for b in getattr(self, "recent", [])] if keep else []
        self.recent = []  # use the wake audio once, never re-send it
        quiet, spoke, start = 0.0, bool(frames), time.time()
        silence, limit = self.cfg["silence_seconds"], self.cfg["max_listen_seconds"]
        while time.time() - start < limit:
            try:
                raw = self.q.get(timeout=STALL)
            except queue.Empty:
                raise MicError("no sound blocks") from None
            chunk = np.frombuffer(raw, dtype=np.int16)
            frames.append(chunk)
            on_level(min(1.0, float(np.sqrt(np.mean(chunk.astype(np.float32) ** 2))) / 3000))
            if self._speech(raw):
                spoke, quiet = True, 0.0
            else:
                quiet += BLOCK / RATE
            if (spoke and quiet >= silence) or (not spoke and time.time() - start > 6):
                break
        if not spoke:
            if frames and not any(f.any() for f in frames):  # a working mic always has a little noise
                raise MicError("only silence")
            return ""
        speech = [f for f in frames if self._speech(f.tobytes())]
        self.said = np.concatenate(speech or frames).astype(np.float32) / 32768
        if not self.lock.is_owner(self.said):  # someone else, or a song
            print("not the owner's voice, ignored", flush=True)
            return ""
        on_end()
        return self.transcribe(np.concatenate(frames).astype(np.float32) / 32768)

    def _speech(self, raw):
        """At least 90 ms of real speech in this 250 ms block (checked in 30 ms frames)."""
        return sum(self.vad.is_speech(raw[i:i + 960], RATE) for i in range(0, len(raw) - 959, 960)) >= 3

    def transcribe(self, audio):
        """Best available first: Groq Whisper (fastest, Roman Hinglish) -> Deepgram -> local Whisper. Cloud steps need keys + internet."""
        cloud = [fn for fn, key in ((self._groq, "GROQ_API_KEY"), (self._deepgram, "DEEPGRAM_API_KEY")) if keys.keys(key)]
        if not cloud or not keys.spend("stt", self.cfg.get("stt_daily_limit", 600)):
            return self._local(audio)
        for fn in cloud:
            try:
                text = fn(audio)
                self.whisper = None  # internet is back: free the ~1 GB local model
                return text  # "" is an answer too: just noise. The heavy local model is only for when the cloud is unreachable
            except Exception as e:
                print("stt fallback:", fn.__name__, e, flush=True)
        return self._local(audio)

    @staticmethod
    def _wav(audio):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes((audio * 32767).astype(np.int16).tobytes())
        return buf.getvalue()

    def _deepgram(self, audio):
        if not keys.keys("DEEPGRAM_API_KEY"):
            return ""
        r = keys.post("DEEPGRAM_API_KEY", "https://api.deepgram.com/v1/listen?model=nova-3&language=multi&smart_format=true",
                      auth="Token", headers={"Content-Type": "audio/wav"}, data=self._wav(audio), timeout=10)
        return r.json()["results"]["channels"][0]["alternatives"][0]["transcript"].strip()

    def _groq(self, audio):
        if not keys.keys("GROQ_API_KEY"):
            return ""
        def ask(**extra):
            return keys.post("GROQ_API_KEY", "https://api.groq.com/openai/v1/audio/transcriptions", timeout=15,
                             files={"file": ("a.wav", self._wav(audio), "audio/wav")},
                             data={"model": "whisper-large-v3-turbo", "prompt": "Astra, haan yaar, gaana chalao. Camera band karo, tab kholo.",
                                   "response_format": "verbose_json", **extra})
        r = ask()
        if r.json().get("language", "english").lower() not in self.cfg.get("languages", ["english", "hindi"]):
            r = ask(language="hi")  # Hinglish misdetected as Bangla/Urdu/Spanish -> force Hindi
        return _real(re.sub(r"^\W*hinglish\W*", "", r.json()["text"].strip(), flags=re.IGNORECASE))

    def _local(self, audio):
        if self.whisper is None:
            from faster_whisper import WhisperModel
            self.whisper = WhisperModel(self.cfg["whisper_model"], device="cpu", compute_type="int8", cpu_threads=4)
        return self._whisper(audio)

    def _whisper(self, audio):
        """Hinglish-aware: let Whisper pick, but only between English and Hindi (no 'Japanese' or 'Portuguese')."""
        kw = {"beam_size": 1, "vad_filter": True, "initial_prompt": "Haan yaar, Chrome kholo aur YouTube pe gaana chalao."}
        segments, info = self.whisper.transcribe(audio, **kw)
        if info.language not in ("en", "hi"):
            probs = dict(info.all_language_probs or [])
            segments, info = self.whisper.transcribe(audio, language=max(("en", "hi"), key=lambda k: probs.get(k, 0)), **kw)
        return _real(" ".join(s.text for s in segments).strip())


HINTS = ("astra haan yaar gaana chalao camera band karo tab kholo", "astra haan yaar gaana chalao", "camera band karo tab kholo", "haan yaar chrome kholo aur youtube pe gaana chalao")


def _real(text):
    """Whisper repeats its hint prompt when it hears only silence or noise; drop that."""
    plain = " ".join(re.findall(r"[a-z]+", text.lower()))
    if re.search(r"[\u0900-\u097F]", text):  # Hindi script is real speech, not an empty result
        return text
    return "" if not plain or plain in HINTS or plain in ("thank you", "thanks for watching") else text


class Mouth:
    def __init__(self, voice, rate="+0%", pitch="+0Hz", offline_voice=None, on_device=False):
        self.voice, self.rate, self.pitch, self.on_device = voice, rate, pitch, on_device
        self.offline_voice, self.piper, self.kokoro = offline_voice, None, None

    def voice_for(self, text):
        """Hindi/English/Hinglish -> Indian voice; any other script -> a voice that speaks 90+ languages."""
        letters = [ch for ch in text if ch.isalpha()] or ["a"]
        hindi = sum("ऀ" <= ch <= "ॿ" for ch in letters)
        other = sum(not ch.isascii() for ch in letters) - hindi
        if other > 0:
            return "en-US-EmmaMultilingualNeural"
        return "hi-IN-SwaraNeural" if hindi > len(letters) * 0.3 else self.voice

    def synth(self, text):
        """Return (audio bytes, mime): edge-tts (online, no RAM), then Piper; (None, None) if all fail.
        "local_voice": true in config.json puts on-device Kokoro first; it takes over 1 GB of RAM."""
        if self.on_device and self.voice_for(text) != "en-US-EmmaMultilingualNeural":  # Kokoro speaks Hindi + Hinglish, not other scripts
            wav = self.local(text)
            if wav:
                return wav, "audio/wav"
        try:
            import edge_tts

            async def run(voice):
                buf = b""
                async for c in edge_tts.Communicate(text, voice, rate=self.rate, pitch=self.pitch).stream():
                    if c["type"] == "audio":
                        buf += c["data"]
                return buf
            mp3 = asyncio.run(run(self.voice_for(text)))
            if mp3:
                return mp3, "audio/mp3"
        except Exception:  # offline or edge-tts down -> Piper
            mp3 = None
        return self.offline(text)

    def local(self, text):
        """Kokoro-82M, natural on-device voice; None if the model isn't downloaded."""
        try:
            if self.kokoro is None:
                from kokoro_onnx import Kokoro
                d = Path(__file__).parent / "models" / "kokoro"
                self.kokoro = Kokoro(str(d / "kokoro-v1.0.onnx"), str(d / "voices-v1.0.bin"))
            hindi = any("\u0900" <= ch <= "\u097f" for ch in text)
            samples, sr = self.kokoro.create(text, voice="hf_alpha", lang="hi" if hindi else "en-us")
            buf = io.BytesIO()
            with wave.open(buf, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
                w.writeframes((samples.clip(-1, 1) * 32767).astype("<i2").tobytes())
            return buf.getvalue()
        except Exception:
            return None

    def offline(self, text):
        """Piper neural voice, fully on-device; loaded only the first time we're offline."""
        try:
            if self.piper is None:
                from piper_tts import PiperVoice
                self.piper = PiperVoice.load(self.offline_voice)
            buf = io.BytesIO()
            with wave.open(buf, "wb") as w:
                self.piper.synthesize_wav(text, w)
            return buf.getvalue(), "audio/wav"
        except Exception:
            return None, None

    @staticmethod
    def offline_say(text):
        import pyttsx3
        eng = pyttsx3.init()
        eng.say(text)
        eng.runAndWait()

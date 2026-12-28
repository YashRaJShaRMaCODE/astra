"""Voice lock: tells the owner's voice from other people and from songs. Runs on the laptop; the voiceprint never leaves it.
It is a filter, not a password: a good recording of the owner can pass, so risky actions still ask first."""
from pathlib import Path

import numpy as np

ROOT = Path(__file__).parent
MODEL, PRINT = ROOT / "models" / "speaker.onnx", ROOT / "data" / "voice.npz"
RATE = 16000


def _mel_filters(n=80, fft=512, low=20.0):
    mel = lambda f: 1127 * np.log(1 + f / 700)
    edges = np.linspace(mel(low), mel(RATE / 2), n + 2)
    bins = mel(np.arange(fft // 2) * RATE / fft)
    left, mid, right = edges[:-2, None], edges[1:-1, None], edges[2:, None]
    return np.maximum(0, np.minimum((bins - left) / (mid - left), (right - bins) / (right - mid))).astype(np.float32)


FILTERS = _mel_filters()


def features(audio):
    """Log-mel features the way the model was trained (Kaldi fbank, 25 ms windows every 10 ms, mean removed). audio: float -1..1"""
    x = audio.astype(np.float32) * 32768
    frames = np.lib.stride_tricks.sliding_window_view(x, 400)[::160]
    frames = frames - frames.mean(1, keepdims=True)
    frames = np.concatenate([frames[:, :1] * 0.03, frames[:, 1:] - 0.97 * frames[:, :-1]], 1) * np.hamming(400)
    power = np.abs(np.fft.rfft(frames, 512)[:, :256]) ** 2
    f = np.log(np.maximum(power @ FILTERS.T, 1.1920929e-07)).astype(np.float32)
    return f - f.mean(0)


class VoiceLock:
    def __init__(self):
        self.net, self.owner, self.limit = None, None, 0.0
        if PRINT.exists() and MODEL.exists():
            d = np.load(PRINT)
            self.owner, self.limit = d["owner"], float(d["limit"])

    @property
    def on(self):
        return self.owner is not None

    def embed(self, audio):
        if self.net is None:
            import onnxruntime as ort
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = 2
            self.net = ort.InferenceSession(str(MODEL), opts, providers=["CPUExecutionProvider"])
        e = self.net.run(None, {self.net.get_inputs()[0].name: features(audio)[None]})[0][0]
        return e / np.linalg.norm(e)

    def learn(self, clips):
        """Make the voiceprint from a few sentences. The limit follows how alike the owner's own sentences are."""
        es = np.stack([self.embed(c) for c in clips])
        alike = [float(e @ _unit(np.delete(es, i, 0).mean(0))) for i, e in enumerate(es)]
        if min(alike) < 0.4:  # noise, or two people talking
            return False
        self.owner, self.limit = _unit(es.mean(0)), float(np.clip(min(alike) - 0.2, 0.35, 0.55))
        PRINT.parent.mkdir(exist_ok=True)
        np.savez(PRINT, owner=self.owner, limit=self.limit)
        print("voice learnt:", [round(a, 2) for a in alike], "limit", round(self.limit, 2), flush=True)
        return True

    def forget(self):
        PRINT.unlink(missing_ok=True)
        self.owner = None

    def is_owner(self, audio):
        """audio: only the parts with speech. A word or two carries less of a voice, so it gets a little slack."""
        if not self.on:
            return True
        if len(audio) < RATE * 0.2:
            return False
        limit = self.limit - (0.1 if len(audio) < RATE * 1.2 else 0)
        score = float(self.embed(audio) @ self.owner)
        print(f"voice: {score:.2f} need {limit:.2f}", flush=True)
        return score >= limit


def _unit(v):
    return v / np.linalg.norm(v)

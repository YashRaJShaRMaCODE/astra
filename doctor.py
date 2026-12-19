"""python doctor.py: what Astra needs, and what is missing, in plain words."""
import json
import os
from pathlib import Path

import keys

ROOT = Path(__file__).parent


def checks():
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    keys.load_user_keys()
    yield "Groq key (fast brain + hearing)", bool(keys.keys("GROQ_API_KEY")), "setx GROQ_API_KEY <key> (free at console.groq.com)"
    yield "Aether key (backup brain)", bool(keys.keys("AETHER_API_KEY")), "create one at aether-yrs.vercel.app/keys, then setx AETHER_API_KEY <key>"
    yield "Wake-word model", (ROOT / cfg["vosk_model"]).exists(), "re-run the installer"
    yield "Natural voice (Kokoro)", (ROOT / "models/kokoro/kokoro-v1.0.onnx").exists(), "re-run the installer"
    yield "Offline voice (Piper)", (ROOT / cfg["offline_voice"]).exists(), "re-run the installer"
    try:
        import sounddevice as sd
        mic, spk = sd.query_devices(kind="input")["name"], sd.query_devices(kind="output")["name"]
        yield f"Microphone: {mic}", True, ""
        yield f"Speakers: {spk}", True, ""
    except Exception as e:
        yield "Microphone and speakers", False, f"plug one in or allow mic access in Windows Settings ({e})"
    try:
        import requests
        yield "Internet", requests.get("https://api.groq.com", timeout=5).status_code < 500, "check Wi-Fi; offline she still works, slower"
    except Exception:
        yield "Internet", False, "check Wi-Fi; offline she still works, slower"
    yield "Chrome", bool(__import__("tools").CHROME_EXE), "install Chrome, or links open in your default browser"


if __name__ == "__main__":
    os.system("")  # enable colours in old consoles
    bad = 0
    for name, ok, fix in checks():
        print(("  ok   " if ok else "  MISS ") + name + ("" if ok else f"\n         fix: {fix}"))
        bad += not ok
    print("\nAll good." if not bad else f"\n{bad} thing(s) to fix.")

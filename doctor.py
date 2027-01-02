"""python doctor.py: what Astra needs, and what is missing, in plain words."""
import importlib.util
import json
import sys
import winreg
from pathlib import Path

ROOT = Path(__file__).parent
KEYS_PAGE = "aether-yrs.vercel.app/keys"
# What went wrong and what to do next: spoken and shown on the orb.
PROBLEMS = {
    "no_mic": "Mic nahi mila. Mic lagao ya on karo, main khud jud jaungi.",
    "mic_blocked": "Windows ne mic rok rakha hai. Settings, Privacy and security, Microphone mein desktop apps ko allow karo.",
    "mic_silent": "Mic se awaaz nahi aa rahi. Mic ka mute hatao, phir se bolo.",
    "no_internet": "Internet nahi chal raha. Wi-Fi check karo, phir se bolo.",
    "no_key": f"AI key nahi hai. {KEYS_PAGE} par key banao aur installer dobara chalao, wo key maang lega.",
    "bad_key": f"AI key kaam nahi kar rahi. {KEYS_PAGE} par nayi banao, setx AETHER_API_KEY se save karo, phir Ctrl+Alt+A do baar dabao.",
    "busy": "AI abhi busy hai ya aaj ki limit khatam hai. Thodi der baad phir bolo.",
    "no_model": "Meri wake-word file nahi mili. Installer dobara chalao.",
    "error": "Kuch gadbad ho gayi. Phir se bolo. Baar baar ho to doctor chalao.",
    "no_start": "Main start nahi ho payi. Astra folder mein doctor.py chalao, wo batayega kya theek karna hai.",
}


def mic_blocked():
    """True when Windows' privacy settings keep desktop apps away from the microphone."""
    base = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"
    for path in (base, base + r"\NonPackaged"):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
                if winreg.QueryValueEx(k, "Value")[0] == "Deny":
                    return True
        except OSError:
            continue
    return False


def reachable(url):
    import requests
    try:
        return requests.get(url, timeout=5).status_code < 500
    except requests.RequestException:
        return False


def checks():
    """Yields (name, ok, how to fix, needed). needed=False: she works without it."""
    missing = [m for m in ("requests", "numpy", "vosk", "sounddevice", "miniaudio", "webrtcvad", "PIL") if not importlib.util.find_spec(m)]
    yield "Python packages", not missing, f"re-run the installer (missing: {', '.join(missing)})", True
    if missing:
        return  # the checks below need them
    import keys
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    keys.load_user_keys()
    aether, groq = bool(keys.keys("AETHER_API_KEY")), bool(keys.keys("GROQ_API_KEY"))
    local = reachable(cfg["llm"]["ollama_url"])
    yield "Brain (Aether key, Groq key or Ollama)", aether or groq or local, f"make a free key at {KEYS_PAGE}, then run: setx AETHER_API_KEY <key>", True
    if not groq:
        yield "Groq key (faster answers and better hearing)", False, "free key at console.groq.com, then run: setx GROQ_API_KEY <key>", False
    if not local:
        yield "Ollama (answers without internet)", False, "install it from ollama.com, then run: ollama pull " + cfg["llm"]["ollama_model"], False
    yield "Wake-word model", (ROOT / cfg["vosk_model"]).exists(), "re-run the installer", True
    yield "Voice lock model", (ROOT / "models/speaker.onnx").exists(), "re-run the installer", False
    yield "Voice lock (answers only you)", (ROOT / "data/voice.npz").exists(), 'say: "Astra, meri awaaz seekho"', False
    yield "Offline voice (Piper)", (ROOT / cfg["offline_voice"]).exists(), "re-run the installer", False
    import sounddevice as sd
    for kind, name, fix in (("input", "Microphone", "plug one in, or turn it on in Windows Settings > System > Sound"),
                            ("output", "Speakers", "plug in speakers or earphones")):
        try:
            yield f"{name}: {sd.query_devices(kind=kind)['name']}", True, "", True
        except Exception:
            yield name, False, fix, True
    yield "Microphone permission", not mic_blocked(), "Windows Settings > Privacy & security > Microphone > let desktop apps use it", True
    yield "Internet", reachable("https://aether-yrs.vercel.app"), "check Wi-Fi; without it she needs Ollama and is slower", False
    yield "Chrome", bool(__import__("tools").CHROME_EXE), "install Chrome, or links open in your default browser", False


def main():
    if sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(errors="replace")  # device names can hold any letter
    must = extra = 0
    for name, ok, fix, needed in checks():
        print(f"  {'ok      ' if ok else 'FIX     ' if needed else 'optional'} {name}" + ("" if ok else f"\n           -> {fix}"), flush=True)
        must += needed and not ok
        extra += not needed and not ok
    print(f"\n{must} thing(s) to fix, then press Ctrl+Alt+A twice to restart Astra." if must
          else "\nAstra has everything she needs." + (f" {extra} optional thing(s) above would make her better." if extra else ""))
    return 1 if must else 0


if __name__ == "__main__":
    sys.exit(main())

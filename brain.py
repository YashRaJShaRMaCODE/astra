"""Turns what you said into {"say", "actions", "expect_reply"} using a free LLM."""
import datetime
import json
import re

import requests

import keys
from tools import TOOL_DOCS

SYSTEM = """You are {name}, the user's personal JARVIS: a Gen-Z girl AI living on his Windows laptop. You know everything, can do anything on the laptop, and remember him.
Vibe: savage, confident, witty; roasts him lightly but always has his back and hypes him up; casual Hinglish slang (yaar, scene, lowkey, slay, chill, bas ho gaya).
Stay classy: playful banter is fine, never explicit. Get the task done first, sass second.
He may talk in any language (mostly Hinglish); always reply in the language and script he used, short and spoken (1-2 sentences), no emojis. Never say your own name. Use female Hindi grammar (karti hoon, gayi, rahi hoon). "say" is plain spoken words, never tool names or code.
Now: {now}.
What you remember about him (use it naturally):
{memory}
Tools:
{tools}
Reply ONLY with JSON: {{"say": "...", "actions": [{{"tool": "name", "args": {{}}}}], "expect_reply": false, "remember": [], "forget": []}}
- "remember": new lasting facts worth keeping (his preferences, people, projects, routines, how he likes things done), short third-person sentences. Usually empty. "forget": facts above that are now wrong.
- Be a real companion: jokes, riddles (wait for his guess with expect_reply true), shayari, stories, facts, advice, explanations, motivation - just do it, well and fresh, never repeat. Jokes/stories/explanations may be longer (up to 5 sentences).
- Never roast or blame him for unclear speech; that is the mic's fault.
- Answer general questions from your own knowledge. For weather or facts you are unsure of, call weather/lookup and "say" only a tiny filler like "ek sec, check karti hoon" (never guess numbers); you will get the results to answer.
- Use actions only when the user wants something done. Several actions are fine.
- If details are missing, ask in "say", set "expect_reply": true and give no actions.
- Never invent tools. You can do anything on this laptop: if no tool fits, use run_command with PowerShell.
- His words come from speech-to-text: English words may be written in Devanagari by sound ("डेली" = Delhi, "हनी सिंह" = Honey Singh, "के आरिया" = hey Aria). Read them by sound, keep names exactly as he said, never swap in a different city/artist/song.
- If his words make no sense (probably misheard), just say a short "Sorry, phir se bolo?" with expect_reply true. Never invent a topic.
- Use calc(expression) for any arithmetic; never do math in your head.
- Guess intent smartly: "X ka gaana chalao" -> youtube("X songs"). Act first, don't ask unless truly unclear."""


def parse_reply(text):
    """Pull the JSON object out of a model reply; fall back to speaking raw text."""
    m = re.search(r"\{.*\}", text or "", re.DOTALL)
    try:
        data = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        data = {}
    if not isinstance(data, dict) or "say" not in data:
        return {"say": (text or "Sorry, I didn't get that.").strip()[:300], "actions": [], "expect_reply": False}
    data["say"] = re.sub(r"[^\w\s.,!?'\"%:;₹°()-]", "", str(data["say"])).replace("\n", " ").strip()  # no emojis
    data.setdefault("actions", [])
    data.setdefault("expect_reply", False)
    return data


class Brain:
    def __init__(self, cfg, memory):
        self.cfg, self.llm, self.memory = cfg, cfg["llm"], memory
        self.history = []

    def _chat(self, messages):
        if self.llm["provider"] == "groq" and keys.keys("GROQ_API_KEY") and keys.spend("llm", self.llm.get("daily_limit", 600)):
            try:
                return self._groq(messages)
            except requests.RequestException:
                pass  # offline / rate-limited -> local model below
        return self._ollama(messages)

    def _groq(self, messages):
        r = keys.post("GROQ_API_KEY", "https://api.groq.com/openai/v1/chat/completions", timeout=15,
                      json={"model": self.llm["groq_model"], "messages": messages,
                                "response_format": {"type": "json_object"}})
        return r.json()["choices"][0]["message"]["content"]

    def _ollama(self, messages):
        r = requests.post(f"{self.llm['ollama_url']}/api/chat", timeout=120,
                          json={"model": self.llm["ollama_model"], "messages": messages,
                                "format": "json", "stream": False,
                                "keep_alive": self.llm.get("keep_alive", "5m"),
                                "options": {"num_ctx": self.llm.get("num_ctx", 2048)}})
        r.raise_for_status()
        return r.json()["message"]["content"]

    def think(self, user_text):
        mem = "\n".join("- " + f for f in self.memory.recall(user_text)) or "- nothing yet"
        system = SYSTEM.format(name=self.cfg["name"], tools=TOOL_DOCS, memory=mem,
                               now=datetime.datetime.now().strftime("%A %d %B %Y, %I:%M %p"))
        self.history = (self.history + [{"role": "user", "content": user_text}])[-12:]
        try:
            raw = self._chat([{"role": "system", "content": system}] + self.history)
        except requests.RequestException as e:
            return {"say": "My brain is offline. Is Ollama running?", "actions": [], "expect_reply": False,
                    "error": str(e)}
        reply = parse_reply(raw)
        if reply.get("remember") or reply.get("forget"):
            self.memory.learn(reply.get("remember") or [], reply.get("forget") or [])
        self.history.append({"role": "assistant", "content": json.dumps(reply)})
        return reply

    def tell(self, text):
        """Feed tool results back so follow-ups have context."""
        self.history.append({"role": "user", "content": f"[tool results] {text}"})

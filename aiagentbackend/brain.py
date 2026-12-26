"""One door to every text brain (the LLMs that write the words, the script and the picture descriptions).

A brain is switched on by ONE line in .env. Nothing else is needed:

    OPENAI_API_KEY      ChatGPT    https://platform.openai.com/api-keys              OPENAI_MODEL     (default gpt-6-luna)
    LLM_1_* ... LLM_5_*            Gemini, Groq and every other service that speaks the OpenAI language (key, URL, models)

BRAIN_ORDER says who is asked first, for example  BRAIN_ORDER=1,openai,2 . Without it ChatGPT comes first, because it is
paid and never "used up for today", then LLM_1, LLM_2 ... When a brain is busy, has no credit or refuses, the next one goes on with the same post.

client(brain, timeout) gives an object with chat.completions.create(...) for all of them. The small differences between the services are handled here.
"""
import os
from types import SimpleNamespace
from urllib.parse import urlparse

import openai
from openai import OpenAI

# id, name on the screen, line in .env with the key, line with the models, default models, address
NAMED = [
    ("openai", "ChatGPT (OpenAI)", "OPENAI_API_KEY", "OPENAI_MODEL", "gpt-6-luna", "https://api.openai.com/v1"),
]
GONE = ("api-inference.huggingface.co",)          # addresses that were switched off by their owner
NAMES = (("googleapis", "Google Gemini"), ("openai.com", "ChatGPT (OpenAI)"), ("groq", "Groq"),
         ("huggingface", "Hugging Face"), ("cerebras", "Cerebras"), ("openrouter", "OpenRouter"), ("mistral", "Mistral"))
MAX_ANSWER = 16000                                # tokens; a whole post with a video script needs about 3,000


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or "").strip() or default


def _list(text: str) -> list[str]:
    return [m.strip() for m in text.split(",") if m.strip()]


def configured() -> list[dict]:
    """Every brain whose key is in .env, in the order in which they are asked."""
    out = [{"idx": i, "key": _env(key), "url": url, "models": _list(_env(model, default))}
           for i, _, key, model, default, url in NAMED if _env(key)]
    for i in range(1, 6):
        key, url, models = _env(f"LLM_{i}_KEY"), _env(f"LLM_{i}_URL"), _list(_env(f"LLM_{i}_MODEL"))
        if key and url and models and urlparse(url).hostname not in GONE:
            out.append({"idx": i, "key": key, "url": url, "models": models})
    if not out and _env("LLM_API_KEY") and _env("LLM_BASE_URL"):         # the old names
        out.append({"idx": 0, "key": _env("LLM_API_KEY"), "url": _env("LLM_BASE_URL"), "models": _list(_env("LLM_MODEL"))})
    order = [x.lower().removeprefix("llm_") for x in _list(_env("BRAIN_ORDER"))]
    return sorted(out, key=lambda b: order.index(str(b["idx"])) if str(b["idx"]) in order else len(order))


def problems() -> list[str]:
    """Lines of .env that can never work, in plain words for the owner."""
    out = []
    for i in range(1, 6):
        if not _env(f"LLM_{i}_KEY"):
            continue
        url = _env(f"LLM_{i}_URL")
        if not url or not _env(f"LLM_{i}_MODEL"):
            out.append(f"LLM_{i}_KEY is in .env, but LLM_{i}_URL or LLM_{i}_MODEL is missing, so this brain is skipped.")
        elif urlparse(url).hostname in GONE:
            out.append(f"LLM_{i}_URL uses an old Hugging Face address that was switched off, so this brain is skipped. Remove the LLM_{i} lines or put another service there.")
    return out


def name_of(url: str) -> str:
    host = urlparse(url).netloc
    return next((name for needle, name in NAMES if needle in host), host or "Custom")


def kind(b: dict) -> str:
    host = urlparse(b["url"]).netloc
    return "google" if "googleapis" in host else "openai" if "api.openai.com" in host else "other"


def can_see(b: dict, model: str) -> bool:
    """This brain can look at a picture."""
    return kind(b) in ("google", "openai")


# ---------------- one conversation for all: what each service wants to read ----------------
def _fit(messages: list, who: str) -> list:
    """The messages without the extras of another service. A post can change its brain in the middle of the work."""
    out = []
    for m in messages:
        n = {k: m[k] for k in ("role", "content", "tool_call_id", "name") if m.get(k) is not None}
        if m.get("tool_calls"):
            calls = []
            for c in m["tool_calls"]:
                one = {"id": c["id"], "type": "function", "function": {"name": c["function"]["name"], "arguments": c["function"]["arguments"] or "{}"}}
                if who == "google":              # Gemini wants a signature on every call; this one says "written by another model"
                    one["extra_content"] = c.get("extra_content") or {"google": {"thought_signature": "skip_thought_signature_validator"}}
                calls.append(one)
            n["tool_calls"] = calls
            n.setdefault("content", None if who == "openai" else "")
        out.append(n)
    return out


class _Compatible:
    """OpenAI, Gemini, Groq and all others that speak the OpenAI language."""

    def __init__(self, b, timeout, max_retries):
        self.who = kind(b)
        self.api = OpenAI(api_key=b["key"], base_url=b["url"], timeout=timeout, max_retries=max_retries)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, *, model, messages, **more):
        if self.who == "openai":                 # the thinking models take no temperature, and tools only without thinking
            more.pop("temperature", None)
            more.setdefault("reasoning_effort", "none")
        messages = _fit(messages, self.who)
        try:
            return self.api.chat.completions.create(model=model, messages=messages, **more)
        except openai.BadRequestError as e:
            extra = [k for k in ("reasoning_effort", "temperature") if k in more and k in str(e)]
            if not extra:
                raise
            return self.api.chat.completions.create(model=model, messages=messages, **{k: v for k, v in more.items() if k not in extra})


def client(b: dict, timeout: float = 40.0, max_retries: int = 0):
    return _Compatible(b, timeout, max_retries)

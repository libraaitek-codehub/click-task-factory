"""One small interface over several (free) model backends.

    ask(system, user, purpose) -> text

Backends
  gemini       Google AI Studio free tier   env GEMINI_API_KEY
  openrouter   OpenRouter ':free' models    env OPENROUTER_API_KEY
  groq         Groq free plan               env GROQ_API_KEY
  nvidia       NVIDIA build.nvidia.com free API (per-minute limit, no daily cap)
               env NVIDIA_API_KEY
  openai-compat any OpenAI-style server (Cerebras, NVIDIA, Cloudflare, local)
               env FACTORY_BASE_URL + FACTORY_API_KEY
  claude-code  `claude -p` on the user's existing Claude plan (no API key)
  anthropic    Claude API via the official `anthropic` SDK   env ANTHROPIC_API_KEY
               (paid: a hard dollar cap FACTORY_MAX_USD is enforced across ALL runs)
  replay       answers saved by an earlier run only (no network, no key)

Every answer is saved under .cache/llm/<hash>.json, keyed by
(backend, model, system, user). A later run with the same inputs replays the
saved answer, so judges can reproduce a whole factory run without any key.
Every call (or replay) is also appended to the run's call log.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .config import CACHE, DEFAULT_MODELS


OPENAI_STYLE = {  # backend -> (base url, key env var)
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "nvidia": ("https://integrate.api.nvidia.com/v1", "NVIDIA_API_KEY"),
    "openai-compat": ("", "FACTORY_API_KEY"),
}


class LLMError(RuntimeError):
    pass


class RateLimited(LLMError):
    pass


class QuotaExhausted(LLMError):
    """The free DAILY quota of this model is used up (Gemini free tier: 20 requests per
    model per day, Dec 2026). Waiting will not help today, so switch model at once."""


# models whose daily quota ran out during this process: skipped straight to the backup
EXHAUSTED: set[str] = set()


# ---------------------------------------------------------------- dollar guard (paid APIs)
# USD per 1M tokens (input, output incl. thinking). Claude Haiku 5.5: prompts up to 100K tokens.
PAID_PRICES = {"anthropic:claude-haiku-5-5": (0.10, 0.50)}
# Longer prompts use a second rate card: Claude Haiku 5.5 costs $0.50 / $2.50 per 1M tokens
# when the prompt is above 100K tokens (3 Dec 2026 review: the counter used the low card only)
LONG_PROMPT = {"anthropic:claude-haiku-5-5": (100_000, 0.50, 2.50)}
SPEND_FILE = CACHE.parent / "spend.json"  # cumulative real spend, shared by every run


class SpendCapReached(LLMError):
    """The paid-API dollar cap (FACTORY_MAX_USD) is reached: no more paid calls, ever,
    until the user raises the cap. Saved answers still replay for free."""


def spent_usd() -> float:
    try:
        return float(json.loads(SPEND_FILE.read_text()).get("total_usd", 0.0))
    except (OSError, ValueError):
        return 0.0


def _add_spend(model_name: str, usage: dict) -> float:
    pi, po = PAID_PRICES.get(model_name, (0.0, 0.0))
    if model_name in LONG_PROMPT and usage.get("input", 0) > LONG_PROMPT[model_name][0]:
        pi, po = LONG_PROMPT[model_name][1:]
    cost = usage.get("input", 0) / 1e6 * pi + (usage.get("output", 0)) / 1e6 * po
    return add_spend_usd(cost)


def add_spend_usd(cost: float) -> float:
    """Add a cost to the shared total. A file lock makes two runs at once (e.g. an evolve
    and a bench) never lose each other's update, so the total is never under-counted."""
    import fcntl
    SPEND_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(SPEND_FILE.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = {"total_usd": 0.0, "calls": 0}
        try:
            data.update(json.loads(SPEND_FILE.read_text()))
        except (OSError, ValueError):
            pass
        data["total_usd"] = round(data["total_usd"] + cost, 6)
        data["calls"] = data.get("calls", 0) + 1
        tmp = SPEND_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data))
        tmp.replace(SPEND_FILE)  # atomic: a crash never leaves a half-written file
    return cost


def is_paid_unknown(model_name: str) -> bool:
    """True for a model that costs money but has no price here (3 Dec 2026 review: such a model
    was treated as free, so the cap never saw its spend). Anthropic models are always paid;
    OpenRouter models are paid unless their id ends in ':free'."""
    backend, _, model = model_name.partition(":")
    return (backend == "anthropic" or (backend == "openrouter" and not model.endswith(":free"))) \
        and model_name not in PAID_PRICES


def _check_cap(model_name: str, max_out_tokens: int) -> None:
    """Refuse a paid call that COULD push the total over the cap (worst case: the
    full output allowance is used), so the cap is never crossed, not even by one call."""
    cap = float(os.environ.get("FACTORY_MAX_USD", "0") or 0)
    if model_name not in PAID_PRICES:
        if is_paid_unknown(model_name):  # a paid model we cannot price would spend unseen
            raise SpendCapReached(f"{model_name} is a paid model with no price in PAID_PRICES: "
                                  "add its price first, so the dollar cap can count it")
        return
    if cap <= 0:
        raise SpendCapReached("paid model used but FACTORY_MAX_USD is not set: refusing to spend")
    pi, po = LONG_PROMPT[model_name][1:] if model_name in LONG_PROMPT else PAID_PRICES[model_name]
    worst = 200_000 / 1e6 * pi + max_out_tokens / 1e6 * po  # the dearer card: never under-estimate
    if spent_usd() + worst > cap:
        raise SpendCapReached(f"spent ${spent_usd():.3f} of ${cap:.2f} cap; next call could cost up to "
                              f"${worst:.3f}, so it is not sent")


class BadAnswer(LLMError):
    """The model answered, but not in the requested format (counts as one failed attempt)."""


class BudgetExhausted(LLMError):
    """Jugaad / frugal mode: the run used its allowance of live (non-replayed) calls.
    Everything answered so far is saved, so the next run continues from the cache for free."""


class CallBudget:
    """Shared counter of LIVE model calls for one run (replays are free and not counted)."""

    def __init__(self, limit: int = 0):
        self.limit, self.used = limit, 0

    def spend(self, purpose: str) -> None:
        if self.limit and self.used >= self.limit:
            raise BudgetExhausted(f"live-call budget of {self.limit} used up (at {purpose}); "
                                  "re-run later: saved answers replay for free")
        self.used += 1


@dataclass
class LLM:
    backend: str
    model: str = ""
    call_log: Path | None = None
    replay_only: bool = False
    temperature: float = 0.2
    # Redundancy (failure-based design): backup models tried in order if this one fails
    fallbacks: list = None
    budget: "CallBudget | None" = None

    def __post_init__(self) -> None:
        self.model = self.model or DEFAULT_MODELS.get(self.backend, "")

    @property
    def name(self) -> str:
        return f"{self.backend}:{self.model or 'default'}"

    # ------------------------------------------------------------------ public
    def ask(self, system: str, user: str, purpose: str) -> str:
        key = hashlib.sha256(
            json.dumps([self.backend, self.model, system, user]).encode()
        ).hexdigest()[:24]
        cached = CACHE / f"{key}.json"
        if cached.exists():
            text = json.loads(cached.read_text())["text"]
            self._log(purpose, key, replayed=True, seconds=0.0, chars=len(text))
            return text
        if self.replay_only or self.backend == "replay":
            raise LLMError(f"no saved answer for {purpose} ({key}) and replay-only mode is on")

        if self.budget:
            self.budget.spend(purpose)
        start = time.time()
        try:
            if self.name in EXHAUSTED:
                raise QuotaExhausted(f"{self.name}: daily free quota already used up today")
            text = self._call_with_retry(system, user)
        except LLMError as err:
            if isinstance(err, (BudgetExhausted, SpendCapReached)):
                raise
            if isinstance(err, QuotaExhausted) and self.name not in EXHAUSTED:
                EXHAUSTED.add(self.name)
                print(f"  ! {self.name}: daily free quota used up; skipping it for the rest of this run")
            for backup in self.fallbacks or []:
                try:
                    print(f"  ! {self.name} failed ({str(err)[:80]}); switching to backup {backup.name}")
                    return backup.ask(system, user, purpose + ":fallback")
                except (BudgetExhausted, SpendCapReached):
                    raise  # a budget stop must stop the run, not look like one model failing
                except LLMError as err2:
                    err = err2
            raise err  # the LAST failure (a bare `raise` would re-raise the first one)
        CACHE.mkdir(parents=True, exist_ok=True)
        cached.write_text(json.dumps({"backend": self.backend, "model": self.model,
                                      "purpose": purpose, "text": text}))
        self._log(purpose, key, replayed=False, seconds=time.time() - start, chars=len(text),
                  usage=getattr(self, "last_usage", None))
        return text

    def ask_json(self, system: str, user: str, purpose: str):
        """Ask for JSON. One automatic retry if the answer does not parse."""
        text = self.ask(system, user, purpose)
        try:
            return extract_json(text)
        except ValueError as err:
            fix = (user + "\n\nYour previous answer was not valid JSON "
                   f"({err}). Reply again with ONLY the JSON object.")
            try:
                return extract_json(self.ask(system, fix, purpose + ":json-retry"))
            except ValueError as err2:
                raise BadAnswer(f"model did not return valid JSON twice ({err2})") from err2

    # ---------------------------------------------------------------- backends
    def _call_with_retry(self, system: str, user: str) -> str:
        # 429 (rate limit) clears with time: wait patiently, up to 6 tries.
        # 503 ("high demand") can last an hour on free servers: try 3 times, then
        # give up so the caller switches to a backup model instead of stalling the run.
        delay = 20.0
        for attempt in range(6):
            try:
                return self._call(system, user)
            except RateLimited as err:
                overloaded = "HTTP 503" in str(err)
                if attempt == 5 or (overloaded and attempt >= 2):
                    raise
                time.sleep(delay)
                delay = min(delay * 2, 300)
        raise LLMError("unreachable")

    def _call(self, system: str, user: str) -> str:
        if self.backend == "gemini":
            return self._gemini(system, user)
        if self.backend in OPENAI_STYLE:
            _check_cap(self.name, self.ANTHROPIC_MAX_TOKENS)  # refuses a paid model with no price
            url, key_env = OPENAI_STYLE[self.backend]
            return self._openai_style(url or os.environ.get("FACTORY_BASE_URL", ""), key_env, system, user)
        if self.backend == "claude-code":
            return self._claude_code(system, user)
        if self.backend == "anthropic":
            return self._anthropic(system, user)
        raise LLMError(f"unknown backend {self.backend!r}")

    ANTHROPIC_MAX_TOKENS = 32000  # enough for a whole file edit plus thinking; caps worst-case cost

    def _anthropic(self, system: str, user: str) -> str:
        """Claude API through the official SDK. Streaming (long answers), adaptive thinking
        is on by default on Claude Haiku 5.5, effort from FACTORY_EFFORT (default medium).
        No temperature: current Claude models reject non-default sampling parameters."""
        try:
            import anthropic
        except ImportError as err:
            raise LLMError("pip install anthropic (official Claude SDK)") from err
        _check_cap(self.name, self.ANTHROPIC_MAX_TOKENS)
        client = anthropic.Anthropic(max_retries=2)  # reads ANTHROPIC_API_KEY
        effort = os.environ.get("FACTORY_EFFORT", "medium")
        try:
            with client.messages.stream(
                model=self.model,
                max_tokens=self.ANTHROPIC_MAX_TOKENS,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config={"effort": effort},
            ) as stream:
                msg = stream.get_final_message()
        except anthropic.RateLimitError as err:
            raise RateLimited(f"HTTP 429: {err}") from err
        except anthropic.APIStatusError as err:
            if err.status_code == 402 or getattr(err, "type", "") == "billing_error":
                raise SpendCapReached(f"Anthropic billing: credits used up ({err})") from err
            if err.status_code >= 500:
                raise RateLimited(f"HTTP 503 (Anthropic {err.status_code}): {err}") from err
            raise LLMError(f"Anthropic HTTP {err.status_code}: {err}") from err
        except anthropic.APIConnectionError as err:
            raise RateLimited(f"HTTP 503 (network): {err}") from err
        u = msg.usage
        self.last_usage = {"input": (u.input_tokens or 0) + (getattr(u, "cache_read_input_tokens", 0) or 0)
                           + (getattr(u, "cache_creation_input_tokens", 0) or 0),
                           "output": u.output_tokens or 0, "thinking": 0}  # thinking is inside output_tokens
        cost = _add_spend(self.name, self.last_usage)
        self.last_usage["usd"] = round(cost, 5)
        if msg.stop_reason == "refusal":
            raise LLMError(f"Claude declined (refusal): {getattr(msg, 'stop_details', None)}")
        if msg.stop_reason == "max_tokens":
            raise LLMError("Claude answer cut off at max_tokens")
        return "".join(b.text for b in msg.content if b.type == "text")

    def _post(self, url: str, headers: dict, body: dict) -> dict:
        req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     # a plain client name: Cloudflare (Groq) blocks Python's default
                                     # "Python-urllib" agent with HTTP 403 "error code: 1010" (3 Dec 2026)
                                     headers={"Content-Type": "application/json",
                                              "User-Agent": "task-factory/1.0", **headers})
        try:
            with urllib.request.urlopen(req, timeout=480) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as err:
            body = err.read().decode(errors="replace")
            detail = body[:500]
            # the quota id (e.g. GenerateRequestsPerDayPerProjectPerModel-FreeTier) sits deep in the body
            if err.code == 429 and re.search(r"PerDay|per day|daily|free-models-per-day", body, re.I):
                raise QuotaExhausted(f"HTTP 429 daily quota: {detail}") from err
            if err.code in (429, 503):
                raise RateLimited(f"HTTP {err.code}: {detail}") from err
            raise LLMError(f"HTTP {err.code}: {detail}") from err
        except (TimeoutError, urllib.error.URLError, ConnectionError, OSError) as err:
            # seen live 2 Dec: a free Gemini call hung until the read timeout and the bare
            # TimeoutError crashed the whole run. Treat it like "server busy" (503).
            raise RateLimited(f"HTTP 503 (network/timeout): {err}") from err

    def _gemini(self, system: str, user: str) -> str:
        key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not key:
            raise LLMError("set GEMINI_API_KEY (free key from aistudio.google.com)")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        data = self._post(url, {"x-goog-api-key": key}, {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": self.temperature, "maxOutputTokens": 65536},
        })
        u = data.get("usageMetadata", {}) or {}
        self.last_usage = {"input": u.get("promptTokenCount", 0), "output": u.get("candidatesTokenCount", 0),
                           "thinking": u.get("thoughtsTokenCount", 0)}
        try:
            parts = data["candidates"][0]["content"]["parts"]
        except (KeyError, IndexError) as err:
            raise LLMError(f"unexpected Gemini answer: {str(data)[:400]}") from err
        return "".join(p.get("text", "") for p in parts if not p.get("thought"))

    def _openai_style(self, base_url: str, key_env: str, system: str, user: str) -> str:
        key = os.environ.get(key_env)
        if not key or not base_url:
            raise LLMError(f"set {key_env}" + ("" if base_url else " and FACTORY_BASE_URL"))
        data = self._post(base_url.rstrip("/") + "/chat/completions",
                          {"Authorization": f"Bearer {key}"}, {
            "model": self.model,
            "temperature": self.temperature,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
        })
        u = data.get("usage", {}) or {}
        self.last_usage = {"input": u.get("prompt_tokens", 0), "output": u.get("completion_tokens", 0),
                           "thinking": (u.get("completion_tokens_details") or {}).get("reasoning_tokens", 0)}
        if "error" in data:
            raise LLMError(f"{self.backend} error: {data['error']}")
        return data["choices"][0]["message"]["content"] or ""

    def _claude_code(self, system: str, user: str) -> str:
        cmd = ["claude", "-p", "--output-format", "json", "--no-session-persistence",
               "--disallowedTools", "Bash,Edit,Write,Read,WebFetch,WebSearch,Glob,Grep",
               "--append-system-prompt", system]
        if self.model:
            cmd += ["--model", self.model]
        proc = subprocess.run(cmd, input=user, text=True, capture_output=True, timeout=1800)
        if proc.returncode != 0:
            msg = (proc.stderr or proc.stdout)[-500:]
            if "limit" in msg.lower():
                raise RateLimited(msg)
            raise LLMError(f"claude -p failed: {msg}")
        out = json.loads(proc.stdout)
        if out.get("is_error"):
            raise LLMError(f"claude -p error: {str(out)[:400]}")
        return out.get("result", "")

    # ------------------------------------------------------------------- log
    def _log(self, purpose: str, key: str, replayed: bool, seconds: float, chars: int,
             usage: dict | None = None) -> None:
        if not self.call_log:
            return
        self.call_log.parent.mkdir(parents=True, exist_ok=True)
        row = {"time": time.strftime("%H:%M:%S"), "model": self.name,
               "purpose": purpose, "cache_key": key, "replayed": replayed,
               "seconds": round(seconds, 1), "answer_chars": chars}
        if usage:  # real token counts from the provider, used by scripts/cost_estimate.py
            row["tokens"] = usage
        with self.call_log.open("a") as f:
            f.write(json.dumps(row) + "\n")


def _all_objects(text: str) -> list:
    """Every top-level JSON value in the text, in order (models sometimes emit several)."""
    dec, out, i = json.JSONDecoder(), [], 0
    while True:
        j = min([k for k in (text.find("{", i), text.find("[", i)) if k != -1], default=-1)
        if j == -1:
            return out
        try:
            obj, i = dec.raw_decode(text, j)
            out.append(obj)
        except json.JSONDecodeError:
            i = j + 1


def _merge_objects(objs: list):
    """Several objects with the same single list key (e.g. {"edits": [...]} per file) are one answer:
    join the lists; a later item with the same (file, search) replaces the earlier one (a correction)."""
    dicts = [o for o in objs if isinstance(o, dict)]
    if len(dicts) < 2:
        return None
    keys = set(dicts[0])
    if not all(set(d) == keys for d in dicts) or len(keys) != 1:
        return None
    key = next(iter(keys))
    if not all(isinstance(d[key], list) for d in dicts):
        return None
    merged: dict = {}
    for d in dicts:
        for item in d[key]:
            ident = (item.get("file"), item.get("search")) if isinstance(item, dict) else None
            merged[ident if ident and ident != (None, None) else len(merged)] = item
    return {key: list(merged.values())}


def extract_json(text: str):
    """Pull the JSON answer out of a model reply (handles ``` fences, and replies that emit
    several {"edits": [...]} objects in a row, which are merged)."""
    fences = re.findall(r"```(?:json)?\s*(.*?)```", text, re.S)
    for chunk in fences + [text]:
        objs = _all_objects(chunk.strip())
        if not objs:
            continue
        merged = _merge_objects(objs)
        if merged is not None:
            return merged
        return max(objs, key=lambda o: len(json.dumps(o))) if len(objs) > 1 and fences == [] else objs[0]
    raise ValueError("no JSON object found in the answer")


def extract_code(text: str, lang: str = "python") -> str:
    """Pull a fenced code block out of an answer (or return the text itself)."""
    m = re.search(rf"```(?:{lang})?\s*\n(.*?)```", text, re.S)
    return (m.group(1) if m else text).strip() + "\n"


def make_llm(backend: str, model: str = "", call_log: Path | None = None,
             replay_only: bool = False, fallbacks_spec: str = "") -> LLM:
    """fallbacks_spec: "openrouter:model-a,groq:model-b" (tried in order on failure)."""
    backups = [LLM(b.strip(), m.strip(), call_log, replay_only)
               for b, _, m in (x.partition(":") for x in fallbacks_spec.split(",") if x.strip())]
    return LLM(backend=backend, model=model, call_log=call_log, replay_only=replay_only, fallbacks=backups)

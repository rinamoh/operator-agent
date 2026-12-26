"""Asks a model for its next actions. Adapted from harness/llm.py in the Week 2 delivery harness.

The model answers with JSON that names tools, instead of each provider's own tool format. That way
every provider works the same, and any model can stand in for another.
"""

import json
import logging
import os
import re
import time

import httpx

from .defaults import value
from .executor import ModelAnswer, ToolCall

PROVIDERS = {
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY"),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
}

# US dollars for a million tokens in and out, at list price. Read on 24 December 2026 from
# https://aistudio.google.com/docs/pricing and https://console.groq.com/docs/models
LIST_PRICES = {
    "gemini-3.8-flash": (0.75, 3.75),
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "gemma-4-31b-it": (0.10, 0.34),  # free at Google; the price is from https://openrouter.ai/google/gemma-4-31b-it
    "openai/gpt-oss-120b": (0.33, 0.71),
    "openai/gpt-oss-20b": (0.17, 0.36),
}

# The models for each size, in the order we try them. Only OpenRouter costs money, so it is used once the free Gemini
# quota is gone. It has the same model.
PAID = "openrouter:google/gemini-3.5-flash-lite"
CHOICES = {
    "main": ["gemini:gemini-3.5-flash-lite", "gemini:gemini-3.1-flash-lite", PAID, "groq:openai/gpt-oss-120b",
             "gemini:gemma-4-31b-it"],
    "small": ["gemini:gemini-3.1-flash-lite", PAID, "groq:openai/gpt-oss-20b", "gemini:gemma-4-31b-it"],
}

# Gemma thinks in its answer before the JSON, so it gets no JSON setting and more room. Its free limit is on tokens
# a minute, read on 24 December 2026 from https://aistudio.google.com/rate-limit
THINKS_ALOUD = {"gemma-4-31b-it"}
TOKENS_A_MINUTE = {"gemma-4-31b-it": 16_000}

log = logging.getLogger(__name__)

ANSWER_FORMAT = """Answer with one JSON object and nothing else:
{"reason": "one short sentence", "actions": [{"tool": "tool_name", "args": {"parameter": "value"}}], "finished": true}
Fill in every parameter a tool lists. You can put several actions in one answer. "finished" is true when these actions complete your work, and false when you need a result first. Your tools:
"""


class ModelUnavailable(Exception):
    """No model could answer. The event stays open and is tried again later."""


class ChatModel:
    def __init__(self, choices: dict[str, list[str]] = CHOICES,
                 transport: httpx.BaseTransport | None = None, pause: float = 5.0, sleep=time.sleep):
        self.choices = choices
        self.http = httpx.Client(timeout=120, transport=transport)
        self.pause = pause
        self.sleep = sleep
        self.used: dict[str, list[tuple[float, int]]] = {}  # when each limited model read how many tokens
        self.resting: dict[str, float] = {}  # models that failed, and until when they go last

    def ask(self, size: str, messages: list[dict], tools: list[dict]) -> ModelAnswer:
        """Goes on to the next model at once when one fails. Waits only when all of them failed."""
        chat = _as_chat(messages, tools)
        problems = {}
        left = [c for c in self.choices[size] if os.environ.get(PROVIDERS[c.partition(":")[0]][1])]
        for attempt in range(1, value("model_tries") + 1):
            for choice in sorted(left, key=self._rests_until):
                provider, _, model = choice.partition(":")
                try:
                    return self._ask_one(provider, model, os.environ[PROVIDERS[provider][1]], chat)
                except _TryAgain as problem:
                    problems[choice] = problem
                    self.resting[choice] = time.monotonic() + value("model_short_rest_seconds")
                except _TryAnother as problem:
                    problems[choice] = problem
                    self.resting[choice] = time.monotonic() + value("model_rest_seconds")
                    left.remove(choice)
                    log.warning("%s: %s. Using other models for a while", choice, problem)
            if not left:
                break
            if attempt < value("model_tries"):
                log.warning("All models are busy. Trying again in %d s", self.pause * attempt)
                self.sleep(self.pause * attempt)
        raise ModelUnavailable("; ".join(f"{c}: {problems.get(c, 'no key')}" for c in self.choices[size]))

    def _rests_until(self, choice: str) -> float:
        until = self.resting.get(choice, 0)
        return until if until > time.monotonic() else 0  # equal numbers keep the order of CHOICES

    def _wait_for_room(self, model: str, chat: list[dict]) -> None:
        """Stays under a limit on tokens a minute, instead of being refused for it."""
        limit = TOKENS_A_MINUTE.get(model)
        if limit is None:
            return
        size = sum(len(message["content"]) for message in chat) // value("characters_per_token")
        now = time.monotonic()
        recent = [(at, tokens) for at, tokens in self.used.get(model, []) if at > now - 60]
        wait, total = 0.0, size + sum(tokens for _, tokens in recent)
        for at, tokens in recent:
            if total <= limit:
                break
            wait, total = at + 60 - now, total - tokens
        if wait:
            self.sleep(wait)
        self.used[model] = [*recent, (now + wait, size)]

    def _ask_one(self, provider: str, model: str, key: str, chat: list[dict]) -> ModelAnswer:
        aloud = model in THINKS_ALOUD
        self._wait_for_room(model, chat)
        try:
            response = self.http.post(
                f"{PROVIDERS[provider][0]}/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json={"model": model, "messages": chat, "temperature": 0,
                      "max_tokens": value("answer_tokens") * (2 if aloud else 1),
                      **({} if aloud else {"response_format": {"type": "json_object"}})},
            )
        except httpx.HTTPError as error:
            raise _TryAgain(type(error).__name__) from error
        if response.status_code == 429 and "day" in response.text.lower():
            raise _TryAnother("today's free quota is used up")
        if response.status_code == 429 or response.status_code >= 500:
            raise _TryAgain(f"HTTP {response.status_code}")
        if response.status_code >= 400:
            code = _error_code(response)
            problem = f"HTTP {response.status_code} {code}".strip()
            # The provider checked the model's JSON and refused it. The next answer may be fine.
            raise _TryAgain(problem) if code == "json_validate_failed" else _TryAnother(problem)
        data = response.json()
        choice = data["choices"][0]
        if choice.get("finish_reason") == "length":
            raise _TryAgain("the answer was cut off")
        text = choice["message"].get("content") or ""
        reason, calls, finished = _read_answer(text)
        usage = data.get("usage") or {}
        tokens_in, tokens_out = usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
        price_in, price_out = LIST_PRICES[model.removeprefix("google/")]
        list_price = (tokens_in * price_in + tokens_out * price_out) / 1_000_000
        paid = provider == "openrouter"
        return ModelAnswer(reason, calls, f"{provider}:{model}", tokens_in, tokens_out,
                           list_price if paid else 0.0, list_price, text, finished)


def _error_code(response: httpx.Response) -> str:
    """The provider's short code only. The full text can hold what we sent."""
    try:
        error = response.json()["error"]
        return str(error.get("code") or error.get("status") or "")[:60]
    except (ValueError, KeyError, TypeError, AttributeError):
        return ""


class _TryAgain(Exception):
    pass


class _TryAnother(Exception):
    pass


def _as_chat(messages: list[dict], tools: list[dict]) -> list[dict]:
    chat = []
    for message in messages:
        if message["role"] == "system":
            text = f"{message['content']}\n\n{ANSWER_FORMAT}" + "\n".join(json.dumps(tool) for tool in tools)
            chat.append({"role": "system", "content": text})
        elif message["role"] == "assistant":
            actions = [{"tool": call["name"], "args": call["args"]} for call in message["calls"]]
            chat.append({"role": "assistant",
                         "content": json.dumps({"reason": message["content"], "actions": actions})})
        elif message["role"] == "tool":
            chat.append({"role": "user", "content": f"Result of {message['name']}: {message['content']}"})
        else:
            chat.append(message)
    return chat


def _parameters(action: dict) -> dict:
    """Small models put the parameters in "args", under another name, or beside "tool"."""
    for name in ("args", "arguments", "parameters", "input"):
        if isinstance(action.get(name), dict) and action[name]:
            return action[name]
    return {k: v for k, v in action.items() if k not in ("tool", "args", "arguments", "parameters", "input")}


def _first_answer(text: str) -> dict:
    """The first object that names actions. A model may write its thoughts before it, or a second answer after it."""
    text = re.sub(r"<(thought|think)>.*?</\1>", "", text, flags=re.S)
    first = None
    for place in re.finditer(r"\{", text):
        try:
            found, _ = json.JSONDecoder().raw_decode(text, place.start())
        except ValueError:
            continue
        if "actions" in found:
            return found
        first = first or found
    if first is None or "tool" in first or "parameter" in first:
        raise ValueError("no answer in the text")
    return first


def _read_answer(text: str) -> tuple[str, list[ToolCall], bool]:
    """An answer we cannot read is asked for again. It is never treated as "finished"."""
    try:
        answer = _first_answer(text)
        calls = [ToolCall(str(action["tool"]), _parameters(action)) for action in answer.get("actions") or []]
        return str(answer.get("reason", "")), calls, answer.get("finished") is True
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise _TryAgain("the answer was not the JSON we asked for") from error

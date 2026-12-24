"""Asks a model for its next actions. Adapted from harness/llm.py in the Week 2 delivery harness.

The model answers with JSON that names tools, instead of each provider's own tool format. That way
every provider works the same, and any model can stand in for another.
"""

import json
import logging
import os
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
    "openai/gpt-oss-120b": (0.33, 0.71),
    "openai/gpt-oss-20b": (0.17, 0.36),
}

# The models for each size, in the order we try them. All of these run on free keys.
CHOICES = {
    "main": ["gemini:gemini-3.5-flash-lite", "gemini:gemini-3.1-flash-lite", "groq:openai/gpt-oss-120b"],
    "small": ["gemini:gemini-3.1-flash-lite", "groq:openai/gpt-oss-20b"],
}

log = logging.getLogger(__name__)

ANSWER_FORMAT = """Answer with one JSON object and nothing else:
{"reason": "one short sentence", "actions": [{"tool": "tool_name", "args": {"parameter": "value"}}]}
Fill in every parameter a tool lists. You can put several actions in one answer. An empty list of actions means you are finished. Your tools:
"""


class ModelUnavailable(Exception):
    """No model could answer. The event stays open and is tried again later."""


class ChatModel:
    def __init__(self, choices: dict[str, list[str]] = CHOICES,
                 transport: httpx.BaseTransport | None = None, pause: float = 5.0):
        self.choices = choices
        self.http = httpx.Client(timeout=60, transport=transport)
        self.pause = pause
        self.resting: dict[str, float] = {}  # models that just failed, and until when they go last

    def ask(self, size: str, messages: list[dict], tools: list[dict]) -> ModelAnswer:
        chat = _as_chat(messages, tools)
        problems = []
        now = time.monotonic()
        for choice in sorted(self.choices[size], key=lambda c: self.resting.get(c, 0) > now):
            provider, _, model = choice.partition(":")
            key = os.environ.get(PROVIDERS[provider][1])
            if not key:
                problems.append(f"{choice}: no key")
                continue
            for attempt in range(1, value("model_tries") + 1):
                try:
                    return self._ask_one(provider, model, key, chat)
                except _TryAgain as problem:
                    problems.append(f"{choice}: {problem}")
                    if attempt < value("model_tries"):
                        log.warning("%s: %s. Trying again in %d s", choice, problem, self.pause * attempt)
                        time.sleep(self.pause * attempt)
                except _TryAnother as problem:
                    problems.append(f"{choice}: {problem}")
                    break
            log.warning("%s. It goes last for a while", problems[-1])
            self.resting[choice] = time.monotonic() + value("model_rest_seconds")
        raise ModelUnavailable("; ".join(problems))

    def _ask_one(self, provider: str, model: str, key: str, chat: list[dict]) -> ModelAnswer:
        try:
            response = self.http.post(
                f"{PROVIDERS[provider][0]}/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json={"model": model, "messages": chat, "temperature": 0,
                      "max_tokens": value("answer_tokens"), "response_format": {"type": "json_object"}},
            )
        except httpx.HTTPError as error:
            raise _TryAgain(type(error).__name__) from error
        if response.status_code == 429 and "day" in response.text.lower():
            raise _TryAnother("today's free quota is used up")
        if response.status_code == 429 or response.status_code >= 500:
            raise _TryAgain(f"HTTP {response.status_code}")
        if response.status_code >= 400:
            raise _TryAnother(f"HTTP {response.status_code}")
        data = response.json()
        reason, calls = _read_answer(data["choices"][0]["message"].get("content") or "")
        usage = data.get("usage") or {}
        tokens_in, tokens_out = usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
        price_in, price_out = LIST_PRICES[model.removeprefix("google/")]
        list_price = (tokens_in * price_in + tokens_out * price_out) / 1_000_000
        paid = provider == "openrouter"
        return ModelAnswer(reason, calls, f"{provider}:{model}", tokens_in, tokens_out,
                           list_price if paid else 0.0, list_price)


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


def _read_answer(text: str) -> tuple[str, list[ToolCall]]:
    """An answer we cannot read is asked for again. It is never treated as "finished"."""
    start, end = text.find("{"), text.rfind("}")
    try:
        answer = json.loads(text[start:end + 1])
        calls = [ToolCall(str(action["tool"]), dict(action.get("args") or {}))
                 for action in answer.get("actions") or []]
        return str(answer.get("reason", "")), calls
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise _TryAgain("the answer was not the JSON we asked for") from error

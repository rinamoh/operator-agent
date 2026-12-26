import json

import httpx
import pytest

from operator_agent.models import CHOICES, LIST_PRICES, ChatModel, ModelUnavailable

MESSAGES = [
    {"role": "system", "content": "You are an agent."}, {"role": "user", "content": "Context"},
    {"role": "assistant", "content": "why", "calls": [{"name": "answer", "args": {"text": "hi"}}]},
    {"role": "tool", "name": "answer", "content": "{}"},
]
GOOD = '{"reason": "they asked", "actions": [{"tool": "answer", "args": {"text": "Yes"}}]}'


def said(text):
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}],
                                     "usage": {"prompt_tokens": 1_000_000, "completion_tokens": 1_000_000}})


@pytest.fixture
def ask(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("GROQ_API_KEY", "k")
    seen = []

    def run(*responses):
        queue = list(responses)

        def respond(request):
            seen.append(json.loads(request.content))
            return queue.pop(0)
        model = ChatModel({"main": ["gemini:gemini-3.5-flash-lite", "groq:openai/gpt-oss-120b"]},
                          httpx.MockTransport(respond), pause=0)
        return model.ask("main", MESSAGES, [{"name": "answer"}]), seen
    return run


def test_a_good_answer_with_its_cost(ask):
    answer, seen = ask(said(GOOD))
    assert (answer.calls[0].name, answer.calls[0].args) == ("answer", {"text": "Yes"})
    assert answer.actual_usd == 0
    assert answer.list_price_usd == pytest.approx(sum(LIST_PRICES["gemini-3.5-flash-lite"]))
    assert [m["role"] for m in seen[0]["messages"]] == ["system", "user", "assistant", "user"]


def test_an_answer_that_cannot_be_read_is_asked_for_again(ask):
    answer, seen = ask(said("I will answer them now."), said(GOOD))
    assert len(seen) == 2 and answer.calls


def test_a_used_up_quota_moves_to_the_next_model(ask):
    answer, _ = ask(httpx.Response(429, text="requests per day"), said(GOOD))
    assert answer.model == "groq:openai/gpt-oss-120b"


def test_a_used_up_model_does_not_slow_down_the_next_call(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("GROQ_API_KEY", "k")
    asked = []

    def respond(request):
        asked.append(request.url.host)
        return httpx.Response(429, text="per day") if "google" in request.url.host else said(GOOD)
    model = ChatModel({"main": ["gemini:gemini-3.5-flash-lite", "groq:openai/gpt-oss-120b"]},
                      httpx.MockTransport(respond), pause=0)
    model.ask("main", MESSAGES, [])
    model.ask("main", MESSAGES, [])
    assert [("google" in host) for host in asked] == [True, False, False]


def test_no_model_at_all_is_an_error_not_an_empty_answer(ask):
    with pytest.raises(ModelUnavailable):
        ask(httpx.Response(400), httpx.Response(400))


def test_every_model_we_may_use_has_a_price():
    assert all(choice.partition(":")[2].removeprefix("google/") in LIST_PRICES for choices in CHOICES.values() for choice in choices)


def test_a_busy_model_is_not_waited_for(ask):
    answer, seen = ask(httpx.Response(503), said(GOOD))
    assert answer.model == "groq:openai/gpt-oss-120b" and len(seen) == 2


def test_when_all_are_busy_it_tries_them_again(ask):
    answer, seen = ask(httpx.Response(503), httpx.Response(429), said(GOOD))
    assert answer.calls and len(seen) == 3


def test_only_the_first_of_two_objects_is_used(ask):
    answer, _ = ask(said(GOOD + "\n" + GOOD))
    assert len(answer.calls) == 1


def test_a_cut_off_answer_is_never_used(ask):
    cut = httpx.Response(200, json={"choices": [{"message": {"content": GOOD}, "finish_reason": "length"}]})
    answer, seen = ask(cut, said(GOOD))
    assert len(seen) == 2 and answer.calls


@pytest.mark.parametrize("action", [
    '{"tool": "answer", "args": {"text": "Yes"}}', '{"tool": "answer", "parameters": {"text": "Yes"}}',
    '{"tool": "answer", "args": {}, "text": "Yes"}', '{"tool": "answer", "text": "Yes"}',
])
def test_parameters_are_read_wherever_they_are(ask, action):
    answer, _ = ask(said(f'{{"reason": "r", "actions": [{action}]}}'))
    assert answer.calls[0].args == {"text": "Yes"} and action in answer.raw


def test_json_refused_by_the_provider_is_asked_for_again(ask):
    refused = httpx.Response(400, json={"error": {"code": "json_validate_failed", "message": "bad"}})
    answer, seen = ask(httpx.Response(429, text="requests per day"), refused, said(GOOD))
    assert len(seen) == 3 and answer.model == "groq:openai/gpt-oss-120b"


def test_the_reason_of_another_refusal_is_shown_without_what_we_sent(ask):
    refused = httpx.Response(400, json={"error": {"code": "context_length_exceeded", "message": "secret words"}})
    with pytest.raises(ModelUnavailable, match="HTTP 400 context_length_exceeded") as problem:
        ask(refused, refused)
    assert "secret" not in str(problem.value)


def test_thoughts_before_the_answer_are_skipped(ask):
    thoughts = '<thought>I could use {"tool": "answer"} or {"actions": []}.</thought> Maybe {so}. ' + GOOD
    answer, _ = ask(said(thoughts))
    assert answer.calls[0].args == {"text": "Yes"}


def test_gemma_gets_no_json_setting_and_waits_for_its_tokens_a_minute(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    seen, waits = [], []

    def respond(request):
        seen.append(json.loads(request.content))
        return said(GOOD)
    model = ChatModel({"main": ["gemini:gemma-4-31b-it"]}, httpx.MockTransport(respond), sleep=waits.append)
    long = [{"role": "user", "content": "x" * 40_000}]  # about 10,000 tokens, and 16,000 a minute are allowed
    model.ask("main", long, [])
    assert waits == [] and "response_format" not in seen[0]
    model.ask("main", long, [])
    assert len(waits) == 1 and 55 < waits[0] <= 60

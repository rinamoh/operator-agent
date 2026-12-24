"""Run with: python -m operator_agent.try_model

Asks each model with a key one small question, so a wrong key or an old model name shows up now and
not in the middle of a run. It sends no real data.
"""

import os
import sys
import time

from .models import CHOICES, PROVIDERS, ChatModel, ModelUnavailable

MESSAGES = [
    {"role": "system", "content": "You are testing a connection. Use the tool once."},
    {"role": "user", "content": "Say hello."},
]
TOOLS = [{"name": "say", "description": "Say something.", "parameters": {"text": {"type": "string"}}}]


def main() -> int:
    worked = 0
    for choice in dict.fromkeys(choice for choices in CHOICES.values() for choice in choices):
        key_name = PROVIDERS[choice.partition(":")[0]][1]
        if not os.environ.get(key_name):
            print(f"SKIPPED {choice}: {key_name} is not set")
            continue
        started = time.monotonic()
        try:
            answer = ChatModel({"main": [choice]}).ask("main", MESSAGES, TOOLS)
        except ModelUnavailable as problem:
            print(f"FAILED  {problem}")
            continue
        used_tool = [call.name for call in answer.calls] == ["say"]
        worked += used_tool
        print(f"{'OK     ' if used_tool else 'WRONG  '} {choice}: {time.monotonic() - started:.1f} s, "
              f"{answer.tokens_in} tokens in, {answer.tokens_out} out")
    return 0 if worked else 1


if __name__ == "__main__":
    sys.exit(main())

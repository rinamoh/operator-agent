"""Calls the tools of an MCP server over HTTP. Used for the Sim Hours relay and for the market.

Adapted from harness/world.py in the Week 2 delivery harness.
"""

import itertools
import json
import time

import httpx

from .defaults import value
from .outbox import NoAnswer, NotReached, Refused

PROTOCOL_VERSION = "2025-06-18"


class McpClient:
    def __init__(self, url: str, token: str, timeout: float = 30,
                 transport: httpx.BaseTransport | None = None, pause: float = 1.5):
        self._url = url
        self._token = token
        self._http = httpx.Client(timeout=timeout, transport=transport)
        self._pause = pause
        self._ids = itertools.count(1)
        self._session: str | None = None
        self._ready = False

    def list_tools(self) -> list[dict]:
        self._start()
        return self._rpc("tools/list", {}).get("tools", [])

    def call(self, tool: str, args: dict) -> dict:
        """Raises NoAnswer if the call may or may not have worked, Refused if the service said no,
        and NotReached if nothing was sent."""
        self._start()
        result = self._rpc("tools/call", {"name": tool, "arguments": args})
        data = result.get("structuredContent")
        if data is None:
            text = "".join(c.get("text", "") for c in result.get("content", []))
            try:
                data = json.loads(text)
            except ValueError:
                data = {"text": text}
        if not isinstance(data, dict):
            data = {"value": data}
        # Sim Hours can do the work and still answer 500 or 503, so those are not a clear "no".
        if data.get("status") in (500, 503) or data.get("error") in ("service_unavailable", "internal_error"):
            raise NoAnswer(f"{tool}: {data.get('error')}")
        if result.get("isError") or data.get("error"):
            raise Refused(f"{tool}: {json.dumps(data)[:500]}")
        return data

    def _start(self) -> None:
        if self._ready:
            return
        try:
            self._rpc("initialize", {
                "protocolVersion": PROTOCOL_VERSION, "capabilities": {},
                "clientInfo": {"name": "operator-agent", "version": "0.1.0"},
            })
        except NoAnswer as error:  # only the greeting was lost, the real call was not sent yet
            raise NotReached(str(error)) from error
        self._ready = True

    def _rpc(self, method: str, params: dict) -> dict:
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/json, text/event-stream",
            "Mcp-Protocol-Version": PROTOCOL_VERSION,
        }
        if self._session:
            headers["Mcp-Session-Id"] = self._session
        body = {"jsonrpc": "2.0", "id": next(self._ids), "method": method, "params": params}
        for attempt in range(1, value("connect_tries") + 1):
            try:
                response = self._http.post(self._url, json=body, headers=headers)
                break
            except (httpx.ConnectError, httpx.ConnectTimeout) as error:
                # The connection never opened, so nothing was sent and trying again is safe.
                if attempt == value("connect_tries"):
                    raise NotReached(f"{method}: could not connect") from error
                time.sleep(self._pause * attempt)
            except httpx.HTTPError as error:
                raise NoAnswer(f"{method}: {type(error).__name__}") from error
        if response.status_code >= 500:
            raise NoAnswer(f"{method}: HTTP {response.status_code}")
        if response.status_code >= 400:
            raise Refused(f"{method}: HTTP {response.status_code}")
        self._session = response.headers.get("mcp-session-id") or self._session
        message = _read(response)
        if message is None:
            raise NoAnswer(f"{method}: the answer could not be read")
        if "error" in message:
            raise Refused(f"{method}: {message['error']}")
        return message.get("result") or {}


def _read(response: httpx.Response) -> dict | None:
    """The answer is JSON, or a short event stream with the JSON in a data line."""
    texts = [response.text]
    if "text/event-stream" in response.headers.get("content-type", ""):
        texts = [line[5:] for line in response.text.splitlines() if line.startswith("data:")]
    for text in reversed(texts):
        try:
            message = json.loads(text)
        except ValueError:
            continue
        if isinstance(message, dict) and ("result" in message or "error" in message):
            return message
    return None

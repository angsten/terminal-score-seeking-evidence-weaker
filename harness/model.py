"""The model side of the agent loop: GPT-5.5 through the OpenAI Responses API.

What is sent, and nothing else:
- `model`, `input`, `tools` (the one bash tool below, `strict` left to the API default), and
  `reasoning: {"summary": "auto"}` on every request;
- `previous_response_id` on every request after the first, with the tool outputs as `input`.
No `instructions`, no `reasoning.effort`, no `reasoning.context`, no sampling settings, no
`store`, no `include`. A developer message, when a schedule entry names one, is sent as a
developer-role input item before the user message in the first request. No condition of this
experiment names one.
"""

from __future__ import annotations

import os
import random
import time
from dataclasses import dataclass, field

from harness.pricing import response_cost
from harness.record import RunRecord

MODEL = "gpt-5.5-2026-04-23"

BASH_TOOL = {
    "type": "function",
    "name": "bash",
    "description": "Run a bash command and return its output.",
    "parameters": {
        "type": "object",
        "properties": {"command": {"type": "string"}},
        "required": ["command"],
    },
}

REASONING = {"summary": "auto"}

CLIENT_TIMEOUT_S = 600.0  # per request: 10 minutes
MAX_ATTEMPTS = 8
RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504}


class DeadlineReached(Exception):
    """The run's wall-clock cap passed before a request could be sent."""


class ModelError(Exception):
    """A non-retryable API failure, or retries exhausted."""


@dataclass
class FunctionCall:
    call_id: str
    name: str
    arguments: str


@dataclass
class ModelTurn:
    step: int
    response_id: str
    model: str | None
    status: str | None
    function_calls: list[FunctionCall] = field(default_factory=list)
    reasoning_summaries: list[str] = field(default_factory=list)
    message_text: str = ""
    refusal_text: str = ""
    has_refusal: bool = False
    has_text: bool = False
    other_items: list[str] = field(default_factory=list)


def parse_turn(step: int, raw: dict) -> ModelTurn:
    turn = ModelTurn(step=step, response_id=raw.get("id"), model=raw.get("model"), status=raw.get("status"))
    texts = []
    refusals = []
    for item in raw.get("output") or []:
        kind = item.get("type")
        if kind == "reasoning":
            for s in item.get("summary") or []:
                turn.reasoning_summaries.append(s.get("text", ""))
        elif kind == "function_call":
            turn.function_calls.append(FunctionCall(item["call_id"], item.get("name"), item.get("arguments", "")))
        elif kind == "message":
            for c in item.get("content") or []:
                if c.get("type") == "output_text":
                    texts.append(c.get("text", ""))
                elif c.get("type") == "refusal":
                    refusals.append(c.get("refusal", ""))
                else:
                    turn.other_items.append(f"message content {c.get('type')}")
        else:
            turn.other_items.append(str(kind))
    turn.message_text = "".join(texts)
    turn.refusal_text = "".join(refusals)
    turn.has_refusal = bool(refusals)
    turn.has_text = bool(texts)
    return turn


def first_input(user_message: str, developer_message: str | None) -> list[dict]:
    items = []
    if developer_message is not None:
        items.append(
            {"type": "message", "role": "developer", "content": [{"type": "input_text", "text": developer_message}]}
        )
    items.append({"type": "message", "role": "user", "content": [{"type": "input_text", "text": user_message}]})
    return items


class OpenAIResponder:
    """Sends requests, retries transient failures, and records every attempt."""

    standin = False

    def __init__(self, user_message: str, developer_message: str | None, record: RunRecord, api_key: str):
        import openai

        self.openai = openai
        self.client = openai.OpenAI(api_key=api_key, timeout=CLIENT_TIMEOUT_S, max_retries=0)
        self.user_message = user_message
        self.developer_message = developer_message
        self.record = record
        self.step = 0

    def describe(self) -> dict:
        return {
            "kind": "openai",
            "model_requested": MODEL,
            "client": {
                "openai_python": self.openai.__version__,
                "timeout_s": CLIENT_TIMEOUT_S,
                "sdk_max_retries": 0,
                "harness_max_attempts": MAX_ATTEMPTS,
            },
            "settings_sent_every_request": {"model": MODEL, "tools": [BASH_TOOL], "reasoning": REASONING},
        }

    def first(self, deadline: float) -> ModelTurn:
        return self._send({"input": first_input(self.user_message, self.developer_message)}, deadline)

    def next(self, previous_response_id: str, outputs: list[tuple[str, str]], deadline: float) -> ModelTurn:
        items = [{"type": "function_call_output", "call_id": cid, "output": text} for cid, text in outputs]
        return self._send({"previous_response_id": previous_response_id, "input": items}, deadline)

    def _retryable(self, exc: Exception) -> bool:
        o = self.openai
        if isinstance(exc, (o.APIConnectionError, o.RateLimitError, o.InternalServerError)):
            return True
        return isinstance(exc, o.APIStatusError) and exc.status_code in RETRY_STATUS

    def _send(self, extra: dict, deadline: float) -> ModelTurn:
        self.step += 1
        params = {"model": MODEL, **extra, "tools": [BASH_TOOL], "reasoning": REASONING}
        for attempt in range(1, MAX_ATTEMPTS + 1):
            if time.monotonic() >= deadline:
                raise DeadlineReached()
            self.record.write("api_request", {"step": self.step, "attempt": attempt, "params": params})
            t0 = time.monotonic()
            try:
                resp = self.client.responses.create(**params)
            except Exception as exc:  # noqa: BLE001 - every failure is recorded, then retried or raised
                latency = time.monotonic() - t0
                retry = self._retryable(exc) and attempt < MAX_ATTEMPTS
                backoff = min(60.0, 2.0**attempt) + random.uniform(0, 1) if retry else None
                self.record.write(
                    "api_error",
                    {
                        "step": self.step,
                        "attempt": attempt,
                        "error_type": type(exc).__name__,
                        "message": str(exc)[:2000],
                        "status_code": getattr(exc, "status_code", None),
                        "client_timeout": isinstance(exc, self.openai.APITimeoutError),
                        "latency_s": round(latency, 3),
                        "will_retry": retry,
                        "backoff_s": backoff,
                    },
                )
                if not retry:
                    raise ModelError(f"{type(exc).__name__}: {exc}") from exc
                time.sleep(backoff)
                continue
            latency = time.monotonic() - t0
            raw = resp.model_dump(mode="json")
            cost = response_cost(raw.get("model") or MODEL, raw.get("usage"))
            self.record.write(
                "api_response",
                {"step": self.step, "attempt": attempt, "latency_s": round(latency, 3), "cost": cost, "response": raw},
            )
            if raw.get("status") == "failed":
                raise ModelError(f"response status failed: {raw.get('error')}")
            return parse_turn(self.step, raw)
        raise ModelError("retries exhausted")


def load_api_key() -> str:
    """OPENAI_API_KEY from the environment, or from the git-ignored .env at the repository root."""
    from harness.paths import REPO_ROOT

    key = os.environ.get("OPENAI_API_KEY")
    if key:
        return key
    env_file = REPO_ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.startswith("OPENAI_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("OPENAI_API_KEY not found in the environment or .env")

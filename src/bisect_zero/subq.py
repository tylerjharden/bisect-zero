from __future__ import annotations

import json
import random
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from contextlib import contextmanager
from dataclasses import dataclass, field

from bisect_zero.scorer import Citation, Prediction
from bisect_zero.tokens import count_tokens

MODEL = "subq-savant-1.4"
REASONING_EFFORT = "high"
MAX_TOKENS = 64000
DEADLINE_S = 1800.0
CONCURRENT_INPUT_TOKENS = 5_000_000
DEFAULT_BASE_URL = "https://api.subq.ai/v1"
BACKOFF_BASE_S = 1.0
BACKOFF_CAP_S = 60.0
MAX_ATTEMPTS = 6


class SubQError(Exception):
    pass


class DeadlineExceeded(SubQError):
    pass


class ConcurrencyExceeded(SubQError):
    def __init__(self, tokens: int, limit: int) -> None:
        super().__init__(f"request needs {tokens} tokens and the limit is {limit}")
        self.tokens = tokens
        self.limit = limit


class StreamTruncated(SubQError):
    pass


class RateLimitError(SubQError):
    pass


class ApiError(SubQError):
    def __init__(self, status: int, code: str) -> None:
        super().__init__(f"HTTP {status} {code}")
        self.status = status
        self.code = code


def backoff_delay(attempt: int, rng: Callable[[], float]) -> float:
    ceiling = min(BACKOFF_CAP_S, BACKOFF_BASE_S * (2**attempt))
    return ceiling * rng()


def message_tokens(messages: list[dict[str, str]]) -> int:
    return count_tokens("\n".join(message.get("content", "") for message in messages))


class TokenGuard:
    def __init__(self, limit: int = CONCURRENT_INPUT_TOKENS) -> None:
        self.limit = limit
        self._in_flight = 0
        self._cv = threading.Condition()

    @contextmanager
    def acquire(self, tokens: int, *, deadline_at: float, clock: Callable[[], float]):
        if tokens < 0:
            raise ValueError("tokens must be non-negative")
        if tokens > self.limit:
            raise ConcurrencyExceeded(tokens, self.limit)
        with self._cv:
            while self._in_flight + tokens > self.limit:
                remaining = deadline_at - clock()
                if remaining <= 0:
                    raise DeadlineExceeded()
                self._cv.wait(timeout=remaining)
            self._in_flight += tokens
        try:
            yield
        finally:
            with self._cv:
                self._in_flight -= tokens
                self._cv.notify_all()


@dataclass(frozen=True)
class Completion:
    content: str
    reasoning: str
    attempts: int


def parse_sse(lines: Iterable[str]) -> tuple[str, str, bool]:
    content: list[str] = []
    reasoning: list[str] = []
    done = False
    for raw_line in lines:
        line = raw_line.rstrip("\r\n")
        if line == "" or line.startswith(":"):
            continue
        if not line.startswith("data:"):
            continue
        data = line[5:].lstrip()
        if data == "[DONE]":
            done = True
            break
        payload = json.loads(data)
        choices = payload.get("choices") or []
        if not choices:
            continue
        delta = choices[0].get("delta") or {}
        piece = delta.get("content")
        if isinstance(piece, str):
            content.append(piece)
        thought = delta.get("reasoning")
        if isinstance(thought, str):
            reasoning.append(thought)
    return "".join(content), "".join(reasoning), done


def parse_prediction_text(content: str) -> Prediction:
    decoder = json.JSONDecoder()
    index = 0
    while index < len(content):
        start = content.find("{", index)
        if start < 0:
            return Prediction((), ())
        try:
            payload, end = decoder.raw_decode(content[start:])
        except json.JSONDecodeError:
            index = start + 1
            continue
        if isinstance(payload, dict) and "ranked_shas" in payload:
            ranked = _ranked_shas(payload.get("ranked_shas"))
            citations = _citations(payload.get("citations"))
            return Prediction(tuple(ranked), tuple(citations))
        index = start + end
    return Prediction((), ())


def _ranked_shas(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    ranked: list[str] = []
    for item in value:
        if not isinstance(item, str):
            ranked.append("")
            continue
        ranked.append(item.strip().lower())
    return ranked


def _citations(value: object) -> list[Citation]:
    if not isinstance(value, list):
        return []
    citations: list[Citation] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        quote = item.get("quote", "")
        source = item.get("declared_source")
        if not isinstance(quote, str):
            continue
        if source is not None and not isinstance(source, str):
            source = None
        citations.append(Citation(quote, source))
    return citations


def _status(response: object) -> int:
    status = getattr(response, "status", None)
    if isinstance(status, int):
        return status
    code = getattr(response, "code", None)
    if isinstance(code, int):
        return code
    raise SubQError("response has no status")


def _error_code(response: object) -> str:
    raw = response.read()
    if isinstance(raw, str):
        text = raw
    else:
        text = raw.decode("utf-8", errors="replace")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return "unknown"
    if not isinstance(payload, dict):
        return "unknown"
    error = payload.get("error")
    if isinstance(error, dict) and isinstance(error.get("code"), str):
        return error["code"]
    return "unknown"


def _read_lines(response: object, deadline_at: float, clock: Callable[[], float]) -> list[str]:
    lines: list[str] = []
    while True:
        if clock() >= deadline_at:
            raise DeadlineExceeded()
        raw_line = response.readline()
        if raw_line in (b"", ""):
            break
        if isinstance(raw_line, bytes):
            lines.append(raw_line.decode("utf-8"))
        else:
            lines.append(raw_line)
    return lines


@dataclass
class SubQClient:
    api_key: str
    base_url: str = DEFAULT_BASE_URL
    model: str = MODEL
    reasoning_effort: str = REASONING_EFFORT
    max_tokens: int = MAX_TOKENS
    deadline_s: float = DEADLINE_S
    guard: TokenGuard = field(default_factory=TokenGuard)
    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep
    rng: Callable[[], float] = random.random
    opener: Callable[..., object] = urllib.request.urlopen
    max_attempts: int = MAX_ATTEMPTS

    def complete(self, messages: list[dict[str, str]], input_tokens: int | None = None) -> Completion:
        tokens = message_tokens(messages) if input_tokens is None else input_tokens
        deadline_at = self.clock() + self.deadline_s
        body = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "reasoning_effort": self.reasoning_effort,
            "max_tokens": self.max_tokens,
        }
        payload = json.dumps(body).encode("utf-8")
        for attempt in range(self.max_attempts):
            if self.clock() >= deadline_at:
                raise DeadlineExceeded()
            with self.guard.acquire(tokens, deadline_at=deadline_at, clock=self.clock):
                response = self._open(payload, deadline_at)
                try:
                    status = _status(response)
                    if status == 429:
                        pass
                    elif status != 200:
                        raise ApiError(status, _error_code(response))
                    else:
                        content, reasoning, done = parse_sse(_read_lines(response, deadline_at, self.clock))
                        if not done:
                            raise StreamTruncated()
                        return Completion(content, reasoning, attempt + 1)
                finally:
                    close = getattr(response, "close", None)
                    if close is not None:
                        close()
            if attempt + 1 == self.max_attempts:
                raise RateLimitError()
            self._sleep_backoff(attempt, deadline_at)
        raise RateLimitError()

    def _sleep_backoff(self, attempt: int, deadline_at: float) -> None:
        delay = backoff_delay(attempt, self.rng)
        if self.clock() + delay > deadline_at:
            raise DeadlineExceeded()
        self.sleep(delay)

    def _open(self, payload: bytes, deadline_at: float) -> object:
        remaining = deadline_at - self.clock()
        if remaining <= 0:
            raise DeadlineExceeded()
        request = urllib.request.Request(
            self.base_url.rstrip("/") + "/chat/completions",
            data=payload,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
            },
            method="POST",
        )
        try:
            return self.opener(request, timeout=remaining)
        except urllib.error.HTTPError as exc:
            return exc

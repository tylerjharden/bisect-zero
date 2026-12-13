from __future__ import annotations

import json
import threading
import time
import urllib.request

import pytest

from bisect_zero.subq import (
    CONCURRENT_INPUT_TOKENS,
    MAX_TOKENS,
    MODEL,
    REASONING_EFFORT,
    ApiError,
    DeadlineExceeded,
    RateLimitError,
    StreamTruncated,
    SubQClient,
    TokenGuard,
    backoff_delay,
)


class _Response:
    def __init__(self, status: int, body: bytes) -> None:
        self.status = status
        self._body = body
        self._lines = iter(body.splitlines(keepends=True))
        self.closed = False

    def readline(self) -> bytes:
        return next(self._lines, b"")

    def read(self) -> bytes:
        return self._body

    def close(self) -> None:
        self.closed = True


def _sse(content: str) -> bytes:
    payload = json.dumps({"choices": [{"delta": {"content": content}}]})
    return f"data: {payload}\n\ndata: [DONE]\n".encode()


def test_backoff_is_full_jitter_capped_at_sixty() -> None:
    assert backoff_delay(0, lambda: 1.0) == 1.0
    assert backoff_delay(3, lambda: 1.0) == 8.0
    assert backoff_delay(10, lambda: 0.5) == 30.0


def test_retries_429_then_reads_the_answer() -> None:
    requests: list[urllib.request.Request] = []
    opened: list[_Response] = []
    bodies = [
        _Response(429, b'{"error":{"code":"rate_limit_exceeded"}}'),
        _Response(200, _sse('{"ranked_shas":[]}')),
    ]
    delays: list[float] = []

    def opener(request: urllib.request.Request, timeout: float) -> _Response:
        assert timeout > 0
        requests.append(request)
        response = bodies.pop(0)
        opened.append(response)
        return response

    client = SubQClient(
        api_key="local-test",
        clock=lambda: 0.0,
        sleep=delays.append,
        rng=lambda: 1.0,
        opener=opener,
        deadline_s=30.0,
    )
    completion = client.complete([{"role": "user", "content": "report"}])
    assert completion.content == '{"ranked_shas":[]}'
    assert completion.attempts == 2
    assert delays == [1.0]
    assert bodies == []
    sent = json.loads(requests[0].data.decode())
    assert sent["model"] == MODEL
    assert sent["stream"] is True
    assert sent["reasoning_effort"] == REASONING_EFFORT
    assert sent["max_tokens"] == MAX_TOKENS
    assert requests[0].get_header("Authorization") == "Bearer local-test"
    assert requests[0].full_url.endswith("/chat/completions")
    assert all(response.closed for response in opened)


def test_truncated_stream_is_not_retried() -> None:
    delays: list[float] = []

    def opener(_request: object, timeout: float) -> _Response:
        assert timeout > 0
        return _Response(200, b'data: {"choices":[{"delta":{"content":"{"}}]}\n')

    client = SubQClient(
        api_key="local-test",
        clock=lambda: 0.0,
        sleep=delays.append,
        rng=lambda: 1.0,
        opener=opener,
        deadline_s=30.0,
    )
    with pytest.raises(StreamTruncated):
        client.complete([{"role": "user", "content": "report"}])
    assert delays == []


def test_deadline_is_raised_before_sleeping_on_429() -> None:
    delays: list[float] = []

    def opener(_request: object, timeout: float) -> _Response:
        assert timeout > 0
        return _Response(429, b"{}")

    client = SubQClient(
        api_key="local-test",
        clock=lambda: 0.0,
        sleep=delays.append,
        rng=lambda: 1.0,
        opener=opener,
        deadline_s=0.5,
    )
    with pytest.raises(DeadlineExceeded):
        client.complete([{"role": "user", "content": "report"}])
    assert delays == []


def test_other_http_errors_are_not_retried() -> None:
    calls = {"n": 0}

    def opener(_request: object, timeout: float) -> _Response:
        assert timeout > 0
        calls["n"] += 1
        return _Response(500, b'{"error":{"code":"server_error"}}')

    client = SubQClient(api_key="local-test", clock=lambda: 0.0, opener=opener, deadline_s=30.0)
    with pytest.raises(ApiError) as caught:
        client.complete([{"role": "user", "content": "report"}])
    assert caught.value.status == 500
    assert calls["n"] == 1


def test_guard_rejects_a_request_over_the_limit() -> None:
    guard = TokenGuard(10)
    with pytest.raises(Exception) as caught:
        with guard.acquire(11, deadline_at=1.0, clock=lambda: 0.0):
            pass
    assert "11" in str(caught.value)
    assert CONCURRENT_INPUT_TOKENS == 5_000_000


def test_guard_releases_the_budget_for_the_next_request() -> None:
    guard = TokenGuard(10)
    started = threading.Event()
    release = threading.Event()
    acquired = threading.Event()

    def hold() -> None:
        with guard.acquire(10, deadline_at=time.monotonic() + 2, clock=time.monotonic):
            started.set()
            assert release.wait(2)

    def follow() -> None:
        assert started.wait(2)
        with guard.acquire(10, deadline_at=time.monotonic() + 2, clock=time.monotonic):
            acquired.set()

    first = threading.Thread(target=hold)
    second = threading.Thread(target=follow)
    first.start()
    second.start()
    assert started.wait(2)
    release.set()
    first.join(2)
    second.join(2)
    assert acquired.is_set()

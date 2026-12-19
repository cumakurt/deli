"""Lightweight async execution engine. Speed and minimal overhead first.

This module provides the core HTTP request execution logic:
- execute_request: Single request execution with timing
- run_worker: Continuous request loop until stop event
- create_client: Shared async HTTP client factory
- collect_results: Async generator for consuming results from queue

Performance optimizations:
- Body bytes cached per ParsedRequest (avoid repeated encode())
- perf_counter_ns for timing (faster than perf_counter)
- Minimal object allocation in hot path
- Queue.put_nowait when possible to avoid await overhead
"""

from __future__ import annotations

import asyncio
import time
from contextlib import nullcontext
from contextvars import ContextVar
from typing import AsyncIterator

import httpx

from .http_options import options
from .models import ParsedRequest, RequestResult
from .postman import (
    apply_post_response_assignments,
    build_runtime_env,
    render_runtime_request,
)
from .progress import active_count

# Tuned for throughput: high connection limits, shared client, no per-request allocation beyond result.
DEFAULT_MAX_CONNECTIONS = 1000
DEFAULT_MAX_KEEPALIVE = 200
DEFAULT_KEEPALIVE_EXPIRY = 30.0
# Default timeout for HTTP requests (seconds)
DEFAULT_TIMEOUT_SEC = 30.0
# Sleep interval when requests list is empty (seconds)
EMPTY_REQUESTS_SLEEP_SEC = 0.1
# Nanoseconds to milliseconds conversion
NS_TO_MS = 1_000_000


def worker_semaphore(peak_users: int) -> asyncio.Semaphore:
    """Allow two in-flight slots per user, bounded by the shared client limit."""
    limit = min(DEFAULT_MAX_CONNECTIONS, max(50, 2 * peak_users))
    return asyncio.Semaphore(limit)


class Pacer:
    """Reserve start times across all workers, never accumulate unused credits."""

    def __init__(self, rate: float) -> None:
        self.interval = 1 / rate
        self.next = time.monotonic()
        self.lock = asyncio.Lock()

    async def wait(self, stop: asyncio.Event) -> bool:
        async with self.lock:
            if stop.is_set():
                return False
            delay = self.next - time.monotonic()
            if delay > 0:
                try:
                    await asyncio.wait_for(stop.wait(), delay)
                    return False
                except TimeoutError:
                    pass
            if stop.is_set():
                return False
            self.next = time.monotonic() + self.interval
            return True


pacing: ContextVar[Pacer | None] = ContextVar("pacing", default=None)


def _get_body_bytes(req: ParsedRequest) -> bytes | None:
    """Get body bytes with caching. Avoids repeated encode() calls."""
    if req.body is None:
        return None
    if req._body_bytes is None:
        req._body_bytes = req.body.encode("utf-8")
    return req._body_bytes


def _prepare_request_payload(
    req: ParsedRequest,
    runtime_env: dict[str, str] | None,
) -> tuple[str, dict[str, str], bytes | None]:
    if runtime_env is None:
        return req.url, req.get_prepared_headers(), _get_body_bytes(req)
    return render_runtime_request(req, runtime_env)


async def execute_request(
    client: httpx.AsyncClient,
    req: ParsedRequest,
    think_time_ms: float,
    runtime_env: dict[str, str] | None = None,
) -> RequestResult:
    """Execute a single HTTP request and return result with timing.

    Args:
        client: Shared async HTTP client
        req: Parsed request with URL, method, headers, body
        think_time_ms: Delay before executing (simulates user think time)

    Returns:
        RequestResult with timing, status code, and success/failure info

    Note:
        This never raises - all errors are captured in the RequestResult.
        Uses perf_counter_ns for precise, low-overhead timing.
    """
    if think_time_ms > 0:
        await asyncio.sleep(think_time_ms / 1000.0)

    # Static requests use cached headers/body; Postman runtime requests render per worker.
    url = req.url

    # perf_counter_ns is faster than perf_counter (no float conversion)
    http = options.get()
    start_ns = time.perf_counter_ns()
    try:
        url, headers, body_bytes = _prepare_request_payload(req, runtime_env)
        if http:
            if http.rows and http.args.jmeter_path:
                url, headers, body_bytes = http.render_jmeter(url, headers, body_bytes, runtime_env)
            url = http.url(url, runtime_env, req.url)
            headers = await http.authorize(headers)
        start_ns = time.perf_counter_ns()
        r = await client.request(
            req.method,
            url,
            headers=headers,
            content=body_bytes,
        )
        if runtime_env is not None and req.post_response_assignments:
            apply_post_response_assignments(req, r.text, runtime_env)
        elapsed_ms = (time.perf_counter_ns() - start_ns) / NS_TO_MS
        error = http.check(r) if http else None
        success = error is None and (
            http is not None and http.status is not None or 200 <= r.status_code < 400
        )
        return RequestResult(
            request_name=req.name,
            folder_path=req.folder_path,
            method=req.method,
            url=req.url if http and http.rows else url,
            status_code=r.status_code,
            response_time_ms=elapsed_ms,
            success=success,
            error=error,
            timestamp=start_ns / 1_000_000_000,  # Convert to seconds
        )
    except Exception as e:  # noqa: BLE001
        elapsed_ms = (time.perf_counter_ns() - start_ns) / NS_TO_MS
        return RequestResult(
            request_name=req.name,
            folder_path=req.folder_path,
            method=req.method,
            url=req.url if http and http.rows else url,
            status_code=None,
            response_time_ms=elapsed_ms,
            success=False,
            error=(
                type(e).__name__
                if isinstance(e, httpx.TimeoutException)
                or http
                and (http.rows or http.args.auth != "none")
                else str(e) or type(e).__name__
            ),
            timestamp=start_ns / 1_000_000_000,
        )


async def run_worker(
    client: httpx.AsyncClient,
    requests: list[ParsedRequest],
    think_time_ms: float,
    result_queue: asyncio.Queue[RequestResult | None],
    stop_event: asyncio.Event,
    iterations: int,
    semaphore: asyncio.Semaphore | None = None,
) -> None:
    """
    Single worker: repeatedly executes requests in order until stop_event.

    Args:
        client: Shared async HTTP client
        requests: List of requests to cycle through
        think_time_ms: Delay between requests
        result_queue: Queue to put results into
        stop_event: Event to signal worker termination
        iterations: 0 = infinite until stop; >0 = run this many full cycles then exit
        semaphore: Optional limit on in-flight requests (backpressure)

    Note:
        Sends a None sentinel on normal exit. Cancellation must not block on a full queue.
        Uses put_nowait when queue has space for lower latency.
    """
    idx = 0
    cycle = 0
    num_requests = len(requests)
    runtime_env = build_runtime_env(requests)
    http = options.get()
    rows = http.rows if http else None
    if rows and requests and runtime_env is None:
        runtime_env = dict(requests[0].base_env or {})

    # Local references for faster access in hot loop
    guard = semaphore if semaphore is not None else nullcontext()
    pacer = pacing.get()
    active = active_count.get()
    if active is not None:
        active[0] += 1
    is_set = stop_event.is_set
    queue_put = result_queue.put
    queue_put_nowait = result_queue.put_nowait
    queue_full = result_queue.full

    try:
        while not is_set():
            if num_requests == 0:
                await asyncio.sleep(EMPTY_REQUESTS_SLEEP_SEC)
                continue

            req = requests[idx]
            if rows and idx == 0:
                runtime_env.update(next(rows))
            # Do not send another request once the test ends during think time.
            if think_time_ms > 0:
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=think_time_ms / 1000)
                    break
                except TimeoutError:
                    pass

            if pacer and not await pacer.wait(stop_event):
                break
            async with guard:
                if is_set():
                    break
                if runtime_env is None:
                    result = await execute_request(client, req, 0)
                else:
                    result = await execute_request(client, req, 0, runtime_env)

            # Use put_nowait when possible for lower latency
            if not queue_full():
                queue_put_nowait(result)
            else:
                await queue_put(result)

            idx += 1
            if idx >= num_requests:
                idx = 0
                cycle += 1
                if iterations > 0 and cycle >= iterations:
                    break
    finally:
        if active is not None:
            active[0] -= 1
        # A cancelled worker may have lost its consumer along with the rest of the group.
        if not queue_full():
            queue_put_nowait(None)
        elif not asyncio.current_task().cancelling():
            await queue_put(None)


async def create_client(
    http2: bool = True,
    timeout: float = DEFAULT_TIMEOUT_SEC,
    limits: httpx.Limits | None = None,
) -> httpx.AsyncClient:
    """Create shared async HTTP client.

    Uses high connection limits for throughput. Single client per run.

    Args:
        http2: Enable HTTP/2 protocol (recommended for multiplexing)
        timeout: Request timeout in seconds
        limits: Custom connection limits (uses high defaults if not specified)

    Returns:
        Configured AsyncClient ready for use as async context manager
    """
    limits = limits or httpx.Limits(
        max_connections=DEFAULT_MAX_CONNECTIONS,
        max_keepalive_connections=DEFAULT_MAX_KEEPALIVE,
        keepalive_expiry=DEFAULT_KEEPALIVE_EXPIRY,
    )
    return httpx.AsyncClient(
        http2=http2,
        timeout=timeout,
        limits=limits,
    )


async def collect_results(
    result_queue: asyncio.Queue[RequestResult | None],
    num_workers: int,
) -> AsyncIterator[RequestResult]:
    """Consume queue until all workers send sentinel.

    Args:
        result_queue: Queue to consume from
        num_workers: Expected number of sentinel (None) values

    Yields:
        RequestResult objects as they arrive
    """
    done = 0
    while done < num_workers:
        item = await result_queue.get()
        if item is None:
            done += 1
            continue
        yield item

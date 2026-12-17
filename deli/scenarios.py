"""Load scenarios: gradual ramp-up, constant load, spike. Minimal sleep for fast ramp."""

from __future__ import annotations

import asyncio
import time

from .config import parse_stages
from .engine import Pacer, create_client, pacing, run_worker
from .models import ParsedRequest, RequestResult, RunConfig

# Ramp loop interval (seconds). Lower = finer ramp, less delay; 0.02 keeps CPU low.
RAMP_POLL_SEC = 0.02
# Maximum in-flight requests multiplier (per user count)
MAX_IN_FLIGHT_MULTIPLIER = 2
# Minimum in-flight request limit
MIN_IN_FLIGHT_LIMIT = 50
# Maximum in-flight request limit
MAX_IN_FLIGHT_LIMIT = 1000
# Default HTTP client timeout
DEFAULT_HTTP_TIMEOUT = 30.0


def _compute_active_users_for_scenario(
    config: RunConfig,
    elapsed_seconds: float,
) -> int:
    """
    Core calculation for active virtual users at given elapsed time.

    This is the single source of truth for user count calculation.
    Used by both async scenario runner and sync dashboard helper.

    Args:
        config: Run configuration with scenario parameters
        elapsed_seconds: Time elapsed since test start

    Returns:
        Number of virtual users that should be active
    """
    if elapsed_seconds < 0:
        return 0

    scenario = config.scenario.value

    if scenario == "custom":
        for duration, users in parse_stages(config.stages):
            if elapsed_seconds < duration:
                return users
            elapsed_seconds -= duration
        return 0
    if scenario == "step":
        return min(
            config.users, config.step_users * (1 + int(elapsed_seconds / config.step_seconds))
        )
    if scenario == "wave":
        phase = (elapsed_seconds / config.step_seconds) % 2
        return 1 + round((config.users - 1) * (1 - abs(1 - phase)))
    if scenario == "recovery":
        return config.users if 0.25 <= elapsed_seconds / config.duration_seconds < 0.65 else 1

    if scenario == "constant":
        return config.users if elapsed_seconds >= 0 else 0

    if scenario == "gradual":
        if config.ramp_up_seconds <= 0:
            return config.users
        progress = min(1.0, elapsed_seconds / config.ramp_up_seconds)
        return max(1, int(config.users * progress))

    if scenario == "spike":
        ramp = config.ramp_up_seconds
        spike_start = ramp + max(
            0, (config.duration_seconds - config.spike_duration_seconds * 2) / 2
        )
        spike_end = spike_start + config.spike_duration_seconds

        if elapsed_seconds < ramp:
            if ramp <= 0:
                return config.users
            progress = elapsed_seconds / ramp
            return max(1, int(config.users * progress))
        if spike_start <= elapsed_seconds < spike_end:
            return config.users + config.spike_users
        return config.users

    # Default fallback
    return config.users


async def active_users_at(
    config: RunConfig,
    elapsed_seconds: float,
) -> int:
    """Return number of virtual users that should be active at elapsed_seconds.

    Async wrapper for dashboard and scenario coordination.
    """
    return _compute_active_users_for_scenario(config, elapsed_seconds)


async def run_scenario(
    config: RunConfig,
    requests: list[ParsedRequest],
    result_queue: asyncio.Queue[RequestResult | None],
    http2: bool = True,
    shutdown: asyncio.Event | None = None,
) -> tuple[float, float]:
    """Isolate the request pacer for this scenario and its worker tasks."""
    token = pacing.set(Pacer(config.rps) if config.rps else None)
    try:
        return await _run_scenario(config, requests, result_queue, http2, shutdown)
    finally:
        pacing.reset(token)


async def _run_scenario(
    config: RunConfig,
    requests: list[ParsedRequest],
    result_queue: asyncio.Queue[RequestResult | None],
    http2: bool = True,
    shutdown: asyncio.Event | None = None,
) -> tuple[float, float]:
    """
    Run the configured scenario; feed results into result_queue.
    Returns (start_time, end_time) for metrics.
    """
    if not requests:
        return time.perf_counter(), time.perf_counter()

    stop_event = asyncio.Event()

    async def wait_for_shutdown() -> None:
        if shutdown is not None:
            await shutdown.wait()
            stop_event.set()

    async def hold() -> None:
        try:
            await asyncio.wait_for(stop_event.wait(), config.duration_seconds)
        except TimeoutError:
            pass

    start_time = time.perf_counter()
    peak_users = (
        config.users + config.spike_users if config.scenario.value == "spike" else config.users
    )
    max_in_flight = min(
        MAX_IN_FLIGHT_LIMIT, max(peak_users * MAX_IN_FLIGHT_MULTIPLIER, MIN_IN_FLIGHT_LIMIT)
    )
    semaphore = asyncio.Semaphore(max_in_flight)

    async with (
        await create_client(http2=http2, timeout=DEFAULT_HTTP_TIMEOUT) as client,
        asyncio.TaskGroup() as tasks,
    ):
        watcher = tasks.create_task(wait_for_shutdown())
        workers: list[asyncio.Task] = []

        if config.scenario.value in ("constant", "rps", "soak"):
            for _ in range(config.users):
                t = tasks.create_task(
                    run_worker(
                        client,
                        requests,
                        config.think_time_ms,
                        result_queue,
                        stop_event,
                        config.iterations,
                        semaphore=semaphore,
                    )
                )
                workers.append(t)
            if config.iterations > 0:
                _, pending = await asyncio.wait(workers, timeout=config.duration_seconds)
                if pending:
                    stop_event.set()
                    await asyncio.gather(*pending)
            else:
                await hold()
            stop_event.set()
            if workers:
                await asyncio.gather(*workers)

        elif config.scenario.value == "gradual":
            # Ramp up: start one worker every (ramp_up_seconds / users) seconds
            interval = config.ramp_up_seconds / max(config.users, 1)
            next_start = 0.0
            started = 0
            while (
                not stop_event.is_set()
                and time.perf_counter() - start_time < config.duration_seconds
            ):
                now = time.perf_counter() - start_time
                while started < config.users and now >= next_start:
                    t = tasks.create_task(
                        run_worker(
                            client,
                            requests,
                            config.think_time_ms,
                            result_queue,
                            stop_event,
                            config.iterations,
                            semaphore=semaphore,
                        )
                    )
                    workers.append(t)
                    started += 1
                    next_start += interval
                if (
                    config.iterations > 0
                    and started == config.users
                    and all(t.done() for t in workers)
                ):
                    break
                await asyncio.sleep(RAMP_POLL_SEC)
            stop_event.set()
            if workers:
                await asyncio.gather(*workers)

        elif config.scenario.value == "spike":
            # Ramp to base users, hold, spike, then hold until end
            ramp = config.ramp_up_seconds
            mid = (config.duration_seconds - config.spike_duration_seconds * 2) / 2
            spike_start = ramp + max(0, mid)
            spike_end = spike_start + config.spike_duration_seconds
            interval = ramp / max(config.users, 1)
            next_start = 0.0
            started = 0
            spike_started = 0
            spike_stop_event = asyncio.Event()
            spike_stop_requested = False
            while (
                not stop_event.is_set()
                and time.perf_counter() - start_time < config.duration_seconds
            ):
                now = time.perf_counter() - start_time
                while started < config.users and now >= next_start:
                    t = tasks.create_task(
                        run_worker(
                            client,
                            requests,
                            config.think_time_ms,
                            result_queue,
                            stop_event,
                            config.iterations,
                            semaphore=semaphore,
                        )
                    )
                    workers.append(t)
                    started += 1
                    next_start += interval
                if now >= spike_start and spike_started < config.spike_users:
                    for _ in range(config.spike_users - spike_started):
                        t = tasks.create_task(
                            run_worker(
                                client,
                                requests,
                                config.think_time_ms,
                                result_queue,
                                spike_stop_event,
                                config.iterations,
                                semaphore=semaphore,
                            )
                        )
                        workers.append(t)
                    spike_started = config.spike_users
                if now >= spike_end and spike_started > 0 and not spike_stop_requested:
                    spike_stop_event.set()
                    spike_stop_requested = True
                if (
                    config.iterations > 0
                    and started == config.users
                    and spike_started == config.spike_users
                    and all(t.done() for t in workers)
                ):
                    break
                await asyncio.sleep(RAMP_POLL_SEC)
            stop_event.set()
            spike_stop_event.set()
            if workers:
                await asyncio.gather(*workers)

        else:
            # Each removed worker drains its in-flight request before being retired.
            active = []
            start_time = time.perf_counter()
            while not stop_event.is_set():
                elapsed = time.perf_counter() - start_time
                if elapsed >= config.duration_seconds:
                    break
                target = expected_active_users(config, elapsed)
                while len(active) > target:
                    active.pop().set()
                while len(active) < target:
                    stop = asyncio.Event()
                    active.append(stop)
                    tasks.create_task(
                        run_worker(
                            client,
                            requests,
                            config.think_time_ms,
                            result_queue,
                            stop,
                            0,
                            semaphore=semaphore,
                        )
                    )
                await asyncio.sleep(min(RAMP_POLL_SEC, config.duration_seconds - elapsed))
            for stop in active:
                stop.set()
            stop_event.set()

        watcher.cancel()

    end_time = time.perf_counter()
    return start_time, end_time


def expected_active_users(config: RunConfig, elapsed: float) -> int:
    """Synchronous helper for dashboard: expected active users at elapsed.

    Delegates to the core calculation function for consistency.
    """
    return _compute_active_users_for_scenario(config, elapsed)

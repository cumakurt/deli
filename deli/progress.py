"""Optional once-per-second telemetry for portal workers."""

import asyncio
from collections.abc import Callable
from contextvars import ContextVar

from .metrics import MetricsCollector
from .models import AggregateMetrics

active_count: ContextVar[list[int] | None] = ContextVar("active_count", default=None)
listener: ContextVar[Callable[[AggregateMetrics, int, bool], None] | None] = ContextVar(
    "progress_listener", default=None
)


def observe(collector: MetricsCollector) -> Callable[[], None]:
    emit = listener.get()
    if emit is None:
        return lambda: None

    active = [0]
    token = active_count.set(active)
    loop = asyncio.get_running_loop()
    timer: asyncio.TimerHandle

    def tick() -> None:
        nonlocal timer
        emit(collector.get_cached_aggregate(), active[0], False)
        timer = loop.call_later(1, tick)

    def finish() -> None:
        timer.cancel()
        active_count.reset(token)
        emit(collector.get_cached_aggregate(cache_ttl_sec=0), active[0], True)

    tick()
    return finish

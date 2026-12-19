"""Optional once-per-second telemetry for portal workers."""

import asyncio
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from .metrics import MetricsCollector
from .models import AggregateMetrics

active_count: ContextVar[list[int] | None] = ContextVar("active_count", default=None)
listener: ContextVar[Callable[[AggregateMetrics, int, bool], None] | None] = ContextVar(
    "progress_listener", default=None
)


@contextmanager
def observe(collector: MetricsCollector) -> Iterator[None]:
    """Keep the progress timer and worker count scoped to one run or phase."""
    emit = listener.get()
    if emit is None:
        yield
        return

    loop = asyncio.get_running_loop()
    active = [0]
    token = active_count.set(active)
    timer: asyncio.TimerHandle | None = None

    def tick() -> None:
        nonlocal timer
        emit(collector.get_cached_aggregate(), active[0], False)
        timer = loop.call_later(1, tick)

    try:
        tick()
        yield
    finally:
        if timer is not None:
            timer.cancel()
        active_count.reset(token)

    emit(collector.get_cached_aggregate(cache_ttl_sec=0), active[0], True)

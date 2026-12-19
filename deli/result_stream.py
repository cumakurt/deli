"""Collect load and stress results while their producers are running."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from .metrics import MetricsCollector
from .models import RequestResult

BATCH_SIZE = 1000
ResultQueue = asyncio.Queue[RequestResult | None]


@asynccontextmanager
async def collect_metrics(
    collector: MetricsCollector, *, queue_size: int
) -> AsyncIterator[ResultQueue]:
    """Drain the queue on exit. Keep the producer task group inside this context."""
    queue: ResultQueue = asyncio.Queue(maxsize=queue_size)
    finished = False

    async def consume() -> None:
        batch: list[RequestResult] = []
        while not finished or not queue.empty():
            item = await queue.get()
            if item is not None:
                batch.append(item)
            for _ in range(min(queue.qsize(), BATCH_SIZE - 1)):
                item = queue.get_nowait()
                if item is not None:
                    batch.append(item)
            if batch:
                collector.add_batch(batch)
                batch.clear()
            if not queue.empty():
                # A busy queue must still let timers and producers run.
                await asyncio.sleep(0)

    async with asyncio.TaskGroup() as stream:
        stream.create_task(consume())
        yield queue
        # None only wakes a waiting consumer. Individual workers also send None.
        finished = True
        if queue.empty():
            queue.put_nowait(None)

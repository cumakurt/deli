"""Lifecycle checks for the shared load and stress result stream."""

import asyncio
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, patch

import pytest

from deli.engine import run_worker
from deli.metrics import MetricsCollector
from deli.models import ParsedRequest, RequestResult
from deli.progress import active_count, listener, observe
from deli.result_stream import BATCH_SIZE, collect_metrics
from deli.stress_runner import run_phase


def sample(index: int) -> RequestResult:
    return RequestResult(str(index), "", "GET", "https://example.test", 200, 10, True)


@pytest.mark.asyncio
@pytest.mark.parametrize("queue_size", [1, BATCH_SIZE * 2])
async def test_collect_metrics_drains_after_last_producer(queue_size: int) -> None:
    collector = MetricsCollector()
    results = [sample(i) for i in range(BATCH_SIZE + 3)]

    async def produce() -> None:
        for result in results:
            await queue.put(result)
        await queue.put(None)

    async with asyncio.timeout(5):
        async with (
            collect_metrics(collector, queue_size=queue_size) as queue,
            asyncio.TaskGroup() as tasks,
        ):
            await queue.put(None)  # An earlier worker has already stopped.
            tasks.create_task(produce())

    assert list(collector.results) == results
    assert collector.total_added == len(results)
    assert queue.empty()


@pytest.mark.asyncio
async def test_cancel_worker_does_not_block_on_full_queue() -> None:
    queue = asyncio.Queue(maxsize=1)
    request = ParsedRequest("R", "GET", "https://example.test")
    with patch("deli.engine.execute_request", return_value=sample(1)):
        worker = asyncio.create_task(
            run_worker(AsyncMock(), [request], 0, queue, asyncio.Event(), 0)
        )
        await asyncio.sleep(0)
        assert queue.full()
        worker.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(worker, timeout=1)
    assert worker.cancelled()
    assert queue.get_nowait().request_name == "1"


@pytest.mark.asyncio
async def test_failed_collector_stops_producers_and_cleans_up_progress() -> None:
    collector = MetricsCollector()
    updates = []
    previous = active_count.get()
    token = listener.set(lambda agg, users, final: updates.append(final))

    async def produce() -> None:
        while True:
            await queue.put(sample(1))

    try:
        with patch.object(MetricsCollector, "add_batch", side_effect=ValueError("bad batch")):
            async with asyncio.timeout(2):
                with pytest.raises(ExceptionGroup) as exc, observe(collector):
                    async with (
                        collect_metrics(collector, queue_size=1) as queue,
                        asyncio.TaskGroup() as tasks,
                    ):
                        worker = tasks.create_task(produce())
                        await asyncio.Event().wait()
        assert exc.value.subgroup(ValueError)
        assert worker.cancelled()
        assert active_count.get() is previous
        assert updates == [False]
    finally:
        listener.reset(token)


@pytest.mark.asyncio
async def test_cancel_stress_phase_joins_workers_before_closing_client() -> None:
    request = ParsedRequest("R", "GET", "https://example.test")
    started = asyncio.Event()
    stopped = asyncio.Event()

    async def execute(*args):
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    async def close(*args):
        assert stopped.is_set()

    client = AsyncMock()
    client.__aexit__.side_effect = close
    with (
        patch("deli.stress_runner.create_client", return_value=client),
        patch("deli.engine.execute_request", side_effect=execute),
    ):
        task = asyncio.create_task(run_phase(1, 60, [request], 0))
        await asyncio.wait_for(started.wait(), timeout=2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, timeout=2)
    assert stopped.is_set()
    client.__aexit__.assert_awaited_once()


@pytest.mark.asyncio
async def test_stress_timing_excludes_final_drain() -> None:
    request = ParsedRequest("R", "GET", "https://example.test")

    async def close(*args):
        clock.perf_counter.return_value = 12

    @asynccontextmanager
    async def delayed_drain(collector, *, queue_size):
        async with collect_metrics(collector, queue_size=queue_size) as queue:
            yield queue
            clock.perf_counter.return_value = 15

    client = AsyncMock()
    client.__aexit__.side_effect = close
    with (
        patch("deli.stress_runner.time") as clock,
        patch("deli.stress_runner.create_client", return_value=client),
        patch("deli.stress_runner.run_worker"),
        patch("deli.stress_runner.collect_metrics", delayed_drain),
    ):
        clock.perf_counter.return_value = 10
        _, start, end = await run_phase(1, 0, [request], 0)
    assert end - start == 2

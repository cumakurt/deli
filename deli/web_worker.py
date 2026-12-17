"""Run the regular CLI in an isolated process with a private argument stream."""

import json
import sys
import time

from .cli import main
from .models import AggregateMetrics
from .progress import listener


def run() -> int:
    sys.argv = ["deli", *json.load(sys.stdin)]
    started = None
    previous = 0
    phase = 1

    def publish(metrics: AggregateMetrics, users: int, final: bool) -> None:
        nonlocal previous, phase, started
        now = time.monotonic()
        if started is None:
            started = now
        point = dict(
            seconds=round(now - started, 3),
            total=previous + metrics.total_requests,
            tps=metrics.tps,
            error=metrics.error_rate_pct,
            p95=metrics.p95_ms,
            p50=metrics.p50_ms,
            p99=metrics.p99_ms,
            failed=metrics.failed_requests,
            codes=metrics.status_code_counts,
            users=users,
            phase=phase,
        )
        print("@deli " + json.dumps(point, allow_nan=False), flush=True)
        if final:
            previous += metrics.total_requests
            phase += 1

    listener.set(publish)
    return main()


if __name__ == "__main__":
    sys.exit(run())

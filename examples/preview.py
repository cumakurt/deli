"""Create offline demo reports under reports/demo without sending HTTP requests."""

from datetime import datetime, timedelta, timezone
from math import sin
from pathlib import Path
from random import Random

from deli.metrics import MetricsCollector
from deli.models import (
    LoadScenario,
    RequestResult,
    RunConfig,
    StressConfig,
    StressTestResult,
)
from deli.report import generate_json_report, generate_report
from deli.stress_report import generate_stress_report
from deli.stress_runner import _phase_metrics_from_collector

OUT = Path("reports/demo")
ROUTES = [
    ("GET", "/v1/products"),
    ("GET", "/v1/categories"),
    ("POST", "/v1/cart/items"),
    ("GET", "/v1/cart"),
    ("POST", "/v1/checkout"),
    ("PUT", "/v1/profile"),
    ("DELETE", "/v1/cart/items/42"),
]


def samples(seed: int, duration: int, latency: float, failures: float) -> MetricsCollector:
    rng = Random(seed)
    c = MetricsCollector(start_time=0)
    for sec in range(duration):
        rate = int(
            (95 + 13 * sin(sec / 3) + 9 * sin(sec / 9) + rng.uniform(-12, 12))
            * min(1, (sec + 5) / 15)
        )
        for i in range(rate):
            index = rng.choices(range(len(ROUTES)), weights=[34, 20, 17, 12, 9, 6, 2])[0]
            method, path = ROUTES[index]
            ms = latency * (1 + index / 10 + sin(sec / 7) / 5) * rng.lognormvariate(0, 0.39)
            ok = rng.random() >= failures
            c.add(
                RequestResult(
                    path,
                    "",
                    method,
                    "https://shop.example.test" + path,
                    200 if ok else 503,
                    ms,
                    ok,
                    timestamp=sec + i / rate,
                )
            )
    c.set_end_time(duration)
    return c


def main() -> None:
    start = datetime(2026, 6, 18, 9, 30, tzinfo=timezone.utc)
    config = RunConfig(
        25,
        15,
        90,
        0,
        100,
        LoadScenario.GRADUAL,
        sla_p95_ms=250,
        sla_p99_ms=400,
        sla_error_rate_pct=1,
    )
    name = "Storefront API · Demo"
    generate_report(
        OUT / "load.html",
        samples(42, 90, 82, 0),
        config,
        name,
        start,
        start + timedelta(seconds=90),
    )
    previous = start - timedelta(days=1)
    generate_json_report(
        OUT / "baseline.json",
        samples(8, 90, 108, 0.009),
        config,
        name,
        previous,
        previous + timedelta(seconds=90),
    )
    stress = StressConfig(500, 800, 3, 10, 10, 10, 80)
    phases = []
    for i in range(8):
        c = samples(i, 10, 58 + i * 15, 0.001 * i * i)
        phase = _phase_metrics_from_collector(c, i, 10 * (i + 1), 10, stress)
        phases.append(phase)
        if phase.threshold_exceeded:
            break
    result = StressTestResult(
        phases,
        max((p.users for p in phases if not p.threshold_exceeded), default=0),
        next((p.users for p in phases if p.threshold_exceeded), 0),
        next((p.users for p in phases if p.failed_requests), 0),
        0,
        0,
        str(start),
        str(start + timedelta(seconds=10 * len(phases))),
        name,
        stress.scenario.value,
    )
    generate_stress_report(OUT / "stress.html", result, stress)


if __name__ == "__main__":
    main()

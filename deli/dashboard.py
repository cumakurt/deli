"""Rich live dashboard with low overhead for real-time metrics."""

from __future__ import annotations

import asyncio
import time

from rich.console import Console, Group
from rich.live import Live
from rich.panel import Panel
from rich.progress_bar import ProgressBar
from rich.table import Table
from rich.text import Text

from .logging_config import get_logger
from .metrics import MetricsCollector
from .models import RunConfig
from .scenarios import expected_active_users

logger = get_logger("dashboard")


def _safe_agg(collector: MetricsCollector, cache_ttl_sec: float = 0.5):
    """Cached aggregate for live view (low overhead, avoid full scan every frame)."""
    try:
        return collector.get_cached_aggregate(cache_ttl_sec=cache_ttl_sec)
    except Exception as e:
        logger.debug("Failed to get aggregate metrics: %s", e)
        return None


def build_metrics_table(
    collector: MetricsCollector,
    config: RunConfig,
    elapsed_seconds: float,
) -> Table:
    """Build a single Rich table with current metrics."""
    agg = _safe_agg(collector)
    table = Table.grid(expand=True, padding=(0, 3))
    for style in ("dim", "bold", "dim", "bold"):
        table.add_column(style=style, justify="right" if style == "bold" else "left")
    expected = expected_active_users(config, elapsed_seconds)
    table.add_row("Target users", f"{expected:,}", "Requests", f"{collector.total_added:,}")
    if not agg or not agg.total_requests:
        table.add_row("Waiting for data", "…", "TPS", "—")
        return table

    def reading(value: float, unit: str, limit: float | None) -> Text:
        failed = limit is not None and value > limit
        suffix = " ! SLA" if failed else ""
        return Text(f"{value:,.2f}{unit}{suffix}", style="bold red" if failed else "bold cyan")

    table.add_row("P50", f"{agg.p50_ms:,.1f} ms", "Codes", str(agg.status_code_counts))
    table.add_row("TPS", f"{agg.tps:,.1f}", "Average", f"{agg.avg_response_time_ms:,.1f} ms")
    table.add_row(
        "P95",
        reading(agg.p95_ms, " ms", config.sla_p95_ms),
        "P99",
        reading(agg.p99_ms, " ms", config.sla_p99_ms),
    )
    table.add_row(
        "Failed",
        Text(f"{agg.failed_requests:,}", style="bold red" if agg.failed_requests else "green"),
        "Error rate",
        reading(agg.error_rate_pct, "%", config.sla_error_rate_pct),
    )
    table.add_row(
        "Timeouts", str(collector.timeout_count), "Success", f"{agg.success_rate_pct:.2f}%"
    )
    return table


def _format_remaining(seconds: float) -> str:
    """Format remaining time as Xs or Xm Ys."""
    s = max(0, int(round(seconds)))
    if s >= 60:
        m, s = divmod(s, 60)
        return f"{m}m {s}s"
    return f"{s}s"


def create_live_panel(
    collector: MetricsCollector,
    config: RunConfig,
    start_time: float,
) -> Panel:
    """Create Rich Panel for live display."""
    now = time.perf_counter()
    elapsed = now - start_time if start_time else 0
    if start_time:
        remaining = max(0.0, config.duration_seconds - elapsed)
    else:
        remaining = config.duration_seconds
    table = build_metrics_table(collector, config, elapsed)
    progress = ProgressBar(
        total=config.duration_seconds,
        completed=min(elapsed, config.duration_seconds),
        complete_style="cyan",
        finished_style="green",
        style="grey30",
    )
    title = Text.assemble(("deli", "bold cyan"), ("  /  ", "dim"), config.scenario.value)
    return Panel(
        Group(progress, Text(""), table),
        title=title,
        title_align="left",
        subtitle=f"{elapsed:.1f}s / {config.duration_seconds:g}s  ·  ETA {_format_remaining(remaining)}",
        border_style="cyan",
        padding=(1, 2),
    )


async def run_live_dashboard(
    collector: MetricsCollector,
    config: RunConfig,
    start_time: float,
    refresh_interval: float = 0.5,
) -> None:
    """Run Rich Live display until duration_seconds from start_time."""
    console = Console()
    end_time = start_time + config.duration_seconds
    try:
        with Live(
            create_live_panel(collector, config, start_time),
            console=console,
            refresh_per_second=min(4, 1.0 / refresh_interval),
        ) as live:
            while time.perf_counter() < end_time:
                live.update(create_live_panel(collector, config, start_time))
                await asyncio.sleep(refresh_interval)
    except Exception as e:
        logger.debug("Live dashboard stopped: %s", e)

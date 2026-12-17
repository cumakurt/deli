"""Deterministic performance findings and comparable report metrics."""


def metrics(summary):
    if "phases" in summary:
        return {
            key: summary[key]
            for key in (
                "total_requests",
                "failed_requests",
                "duration_seconds",
                "peak_tps",
                "max_sustainable_load_users",
                "breaking_point_users",
            )
        }
    return {
        k: summary[k]
        for k in (
            "total_requests",
            "failed_requests",
            "tps",
            "error_rate_pct",
            "p50_ms",
            "p95_ms",
            "p99_ms",
            "apdex",
            "timeouts",
            "recovery_ms",
        )
        if k in summary and isinstance(summary[k], (float, int))
    }


def compare(before, after):
    if ("phases" in before) != ("phases" in after):
        raise ValueError("Select two reports of the same type")
    first = metrics(before)
    return {
        k: {
            "before": first[k],
            "after": value,
            "delta": round(value - first[k], 4),
            "percent": round((value / first[k] - 1) * 100, 2) if first[k] else None,
        }
        for k, value in metrics(after).items()
        if k in first
    }


def findings(summary):
    result = []

    def add(en, tr):
        result.append({"en": en, "tr": tr})

    if not summary["total_requests"]:
        add("No samples recorded.", "Örnek kaydedilmedi.")
        return result
    rate = 100 * summary["successful_requests"] / summary["total_requests"]
    add(f"{rate:.2f}% successful requests.", f"Başarılı istek oranı %{rate:.2f}.")
    endpoints = summary.get("endpoints", [])
    if endpoints:
        slow = max(endpoints, key=lambda e: e["p95_ms"])
        label = f"{slow['method']} {slow['url']} · {slow['p95_ms']} ms"
        add("Highest P95 · " + label, "En yüksek P95 · " + label)
        for key in ("p95_ms", "p99_ms", "error_rate_pct"):
            limit = summary["sla"].get(key)
            if limit is not None and summary[key] > limit:
                pct = f"{(summary[key] / limit - 1) * 100:.1f}%" if limit else f"{summary[key]} pp"
                add(f"{key} exceeds SLA by {pct}.", f"{key} SLA sınırını {pct} aştı.")
    if summary.get("nonlinear_latency_at_users"):
        users = summary["nonlinear_latency_at_users"]
        add(
            f"Latency growth accelerated at {users} users.",
            f"Gecikme artışı {users} kullanıcıda hızlandı.",
        )
    if summary.get("breaking_point_users"):
        n = summary["breaking_point_users"]
        add(f"Threshold crossed at {n} users.", f"{n} kullanıcıda eşik aşıldı.")
    if "recovery_ms" in summary:
        ms = summary["recovery_ms"]
        if ms is None:
            add(
                "Recovery not observed or insufficient samples.",
                "Toparlanma gözlenmedi veya örnekler yetersiz.",
            )
        else:
            add(f"P95 recovered in {ms} ms.", f"P95 {ms} ms içinde toparlandı.")
    return result

"""Detection metrics: sample-level, event-level, false alarms, delay (ticks)."""
from __future__ import annotations

from collections.abc import Iterable


def _ratio(a: float, b: float) -> float | None:
    return a / b if b else None


def detection_metrics(alert_ticks: Iterable[int], windows: list[tuple[int, int]],
                      n_ticks: int) -> dict:
    """windows: half-open fault intervals (start, end). A tick is positive if inside a window,
    flagged if it has an alert. Ratios are None when undefined."""
    alerts = set(alert_ticks)
    pos = {t for s, e in windows for t in range(s, min(e, n_ticks))}
    tp, fp, fn = len(alerts & pos), len(alerts - pos), len(pos - alerts)
    p, r = _ratio(tp, tp + fp), _ratio(tp, tp + fn)
    f1 = None if p is None or r is None or p + r == 0 else 2 * p * r / (p + r)
    delays = [min(a for a in alerts if s <= a < e) - s
              for s, e in windows if any(s <= a < e for a in alerts)]
    return {"precision": p, "recall": r, "f1": f1, "events": len(windows),
            "events_detected": len(delays), "event_recall": _ratio(len(delays), len(windows)),
            "false_alarms": fp, "delays_ticks": delays,
            "mean_delay_ticks": _ratio(sum(delays), len(delays))}

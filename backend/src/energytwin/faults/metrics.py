"""Detection metrics: sample-level, event-level, false alarms, delay (ticks)."""
from __future__ import annotations

from collections.abc import Iterable


def _ratio(a: float, b: float) -> float | None:
    return a / b if b else None


def detection_metrics(alert_ticks: Iterable[int], windows: list[tuple[int, int]],
                      n_ticks: int, window_alerts: list[Iterable[int]] | None = None) -> dict:
    """windows: half-open fault intervals (start, end). A tick is positive if inside a window,
    flagged if it has an alert. Ratios are None when undefined. window_alerts (one per window):
    the alert ticks that may detect that event, e.g. only alerts on the faulted sensor; default
    all alerts. Sample-level precision/recall stay per tick."""
    alerts = set(alert_ticks)
    pos = {t for s, e in windows for t in range(s, min(e, n_ticks))}
    tp, fp, fn = len(alerts & pos), len(alerts - pos), len(pos - alerts)
    p, r = _ratio(tp, tp + fp), _ratio(tp, tp + fn)
    f1 = None if p is None or r is None or p + r == 0 else 2 * p * r / (p + r)
    per = [alerts] * len(windows) if window_alerts is None else [set(w) for w in window_alerts]
    delays = [min(a for a in al if s <= a < e) - s
              for (s, e), al in zip(windows, per, strict=True) if any(s <= a < e for a in al)]
    return {"precision": p, "recall": r, "f1": f1, "events": len(windows),
            "events_detected": len(delays), "event_recall": _ratio(len(delays), len(windows)),
            "false_alarms": fp, "delays_ticks": delays,
            "mean_delay_ticks": _ratio(sum(delays), len(delays))}

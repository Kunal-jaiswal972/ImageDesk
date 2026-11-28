from __future__ import annotations


MIN_INTERVAL_MINUTES = 1
MAX_INTERVAL_MINUTES = 24 * 60


def clamp_interval(minutes: int) -> int:
    return max(MIN_INTERVAL_MINUTES, min(MAX_INTERVAL_MINUTES, int(minutes)))


def interval_milliseconds(minutes: int) -> int:
    return clamp_interval(minutes) * 60 * 1000

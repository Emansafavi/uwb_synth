"""Calibrate raw millimeters and smooth each range stream in meters."""

import math
import time
from collections import deque
from statistics import median

STALE_AFTER_S = 1.0


class RangeFilter:
    """Keep the median window and smoothing state for one anchor/tag pair."""

    def __init__(self, bias_mm=0, alpha=0.4):
        """Set a finite bias and an exponential smoothing weight in [0, 1]."""
        if not math.isfinite(bias_mm):
            raise ValueError("range bias must be finite")
        if not 0 <= alpha <= 1:
            raise ValueError("smoothing weight must be between 0 and 1")
        self.bias_mm = bias_mm
        self.alpha = alpha
        self.recent_mm = deque(maxlen=3)
        self.smoothed_m = None
        self.last_sample_at = None

    def update(self, raw_mm):
        """Return the bias-corrected sample and the median/EMA estimate."""
        now = time.monotonic()
        if self.last_sample_at is not None and now - self.last_sample_at >= STALE_AFTER_S:
            # Start from the returning sample after a gap in this pair's data.
            self.recent_mm.clear()
            self.smoothed_m = None
        self.last_sample_at = now

        corrected_m = max(0.0, (raw_mm - self.bias_mm) / 1000.0)

        self.recent_mm.append(raw_mm)
        median_m = max(0.0, (median(self.recent_mm) - self.bias_mm) / 1000.0)

        if self.smoothed_m is None:
            self.smoothed_m = median_m
        else:
            self.smoothed_m += self.alpha * (median_m - self.smoothed_m)

        return corrected_m, self.smoothed_m

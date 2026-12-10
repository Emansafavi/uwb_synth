from collections import deque
from statistics import median


class RangeFilter:
    def __init__(self, bias_mm=0, alpha=0.4):
        self.bias_mm = bias_mm
        self.alpha = alpha
        self.recent_mm = deque(maxlen=3)
        self.smoothed_m = None

    def update(self, raw_mm):
        corrected_m = max(0.0, (raw_mm - self.bias_mm) / 1000.0)

        self.recent_mm.append(raw_mm)
        median_m = max(0.0, (median(self.recent_mm) - self.bias_mm) / 1000.0)

        if self.smoothed_m is None:
            self.smoothed_m = median_m
        else:
            self.smoothed_m += self.alpha * (median_m - self.smoothed_m)

        return corrected_m, self.smoothed_m

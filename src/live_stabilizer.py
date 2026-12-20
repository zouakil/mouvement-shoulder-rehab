"""Calm, patient-facing display of live tracking state.

Pose detection is noisy frame to frame: a landmark dips under the visibility threshold for one
frame, the alignment check flips between "good" and "step left", a posture warning appears for
80 ms. Shown raw, the screen flashes. `Settled` sits between the analysis and the screen:

- a new value must persist for its `settle` time before it is shown (brief flickers never appear);
- a shown value stays at least `hold` seconds, unless the new one is marked `urgent`;
- urgent values (a recorded peak, a pause) show at once.

Nothing here changes measurement or counting: it only decides what the patient sees and hears.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Hashable


@dataclass
class Settled:
    """A debounced value: `update(key, value, now)` returns the value to display."""

    settle: float = .5        # seconds a new key must persist before it replaces the shown one
    hold: float = 1.2         # seconds the shown value stays before a non-urgent change
    shown_key: Hashable = None
    shown_value: Any = None
    shown_at: float = float("-inf")
    _pending_key: Hashable = None
    _pending_since: float = 0.
    _pending_value: Any = field(default=None, repr=False)

    def reset(self):
        self.shown_key = self.shown_value = self._pending_key = self._pending_value = None
        self.shown_at = float("-inf")

    def _show(self, key, value, now):
        self.shown_key, self.shown_value, self.shown_at = key, value, now
        self._pending_key = self._pending_value = None

    def update(self, key, value, now, *, settle=None, urgent=False):
        """Feed the newest raw `key`/`value`; returns the value to display now.

        `settle` overrides the default settle time for this key (e.g. warnings wait longer).
        """
        if self.shown_key is None or urgent:
            if key != self.shown_key or self.shown_key is None:
                self._show(key, value, now)
            else:
                self.shown_value = value
            return self.shown_value
        if key == self.shown_key:
            self.shown_value = value  # same message, fresher details (e.g. a countdown)
            self._pending_key = self._pending_value = None
            return self.shown_value
        if key != self._pending_key:
            self._pending_key, self._pending_since = key, now
        self._pending_value = value
        wait = self.settle if settle is None else settle
        if now - self._pending_since >= wait and now - self.shown_at >= self.hold:
            self._show(key, value, now)
        return self.shown_value


class Latch:
    """A boolean that turns on at once and stays on for `hold` seconds (toasts, flashes)."""

    def __init__(self, hold: float):
        self.hold = hold
        self.until = float("-inf")

    def fire(self, now):
        self.until = now + self.hold

    def on(self, now):
        return now < self.until

    def reset(self):
        self.until = float("-inf")


class MonotonicProgress:
    """Calibration progress for display: never jumps backwards for a single-frame dip.

    Real resets (the patient moved, the calibration restarted) still go back to 0, but only once
    the raw progress has stayed below the shown one for `drop_after` seconds.
    """

    def __init__(self, drop_after: float = .6):
        self.drop_after = drop_after
        self.value = 0.
        self._low_since = None

    def update(self, raw: float, now: float) -> float:
        raw = max(0., min(1., float(raw)))
        if raw >= self.value:
            self.value, self._low_since = raw, None
        else:
            if self._low_since is None:
                self._low_since = now
            if now - self._low_since >= self.drop_after:
                self.value, self._low_since = raw, None
        return self.value

    def reset(self):
        self.value, self._low_since = 0., None

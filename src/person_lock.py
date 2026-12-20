"""Follow only the patient when several people are in view (Phase 5.3).

When a session starts, the lock takes the most prominent person (the widest shoulders: the
one closest to the camera). Afterwards it follows whoever is closest to the patient's last
position and size, and refuses anyone too far from it: someone walking behind is ignored,
and a stranger alone in front is not the patient. Willy then says he can't see the patient
(the usual lost-tracking line) until they come back to their place.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

LEFT_SHOULDER, RIGHT_SHOULDER = 11, 12


CORE = (0, 7, 8, 11, 12, 23, 24)  # nose, ears, shoulders, hips: they stay put while the arm moves


def _torso(landmarks, min_visibility=.5):
    """(centre x, centre y, body size) in image units, or None when the patient is unclear.

    The size is the body's extent (head to hips), not the shoulder width: side-on the shoulders
    nearly overlap and their width jumps around, while the height of the body stays the same.
    One clear shoulder is enough (side-on the far one is hidden)."""
    if not landmarks or len(landmarks) < 33:
        return None
    shoulders = [landmarks[i] for i in (LEFT_SHOULDER, RIGHT_SHOULDER) if (landmarks[i].visibility or 0) >= min_visibility]
    core = [landmarks[i] for i in CORE if (landmarks[i].visibility or 0) >= min_visibility]
    if not shoulders or len(core) < 3:
        return None
    cx = sum(p.x for p in shoulders) / len(shoulders)
    cy = sum(p.y for p in shoulders) / len(shoulders)
    size = max(max(p.x for p in core) - min(p.x for p in core), max(p.y for p in core) - min(p.y for p in core))
    return cx, cy, size


@dataclass
class PersonLock:
    max_jump: float = .25        # how far (image units) the patient's chest may be from their last place
    max_size_change: float = .4  # and how much their body size may change (40%)
    center: tuple | None = None
    width: float = 0.

    def reset(self):
        self.center, self.width = None, 0.

    def choose(self, poses):
        """Index of the patient among `poses` [(landmarks, world)], or None when they're not there."""
        torsos = [(_torso(landmarks), index) for index, (landmarks, _) in enumerate(poses)]
        torsos = [(t, i) for t, i in torsos if t is not None]
        if not torsos:
            return None
        if self.center is None:
            torso, index = max(torsos, key=lambda item: item[0][2])  # the closest person
        else:
            def distance(item):
                (x, y, width), _ = item
                return math.dist((x, y), self.center) + abs(width - self.width)
            torso, index = min(torsos, key=distance)
            x, y, width = torso
            if (math.dist((x, y), self.center) > self.max_jump
                    or abs(width - self.width) > self.max_size_change * self.width):
                return None
        self.center, self.width = torso[:2], torso[2]
        return index

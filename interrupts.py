"""Deterministic, fail-closed control windows for public cast telemetry.

A delay window is opt-in, but every dispatch requires a fresh, matching public
cast observation with positive remaining time. One dispatch per cast is an
invariant, including for legacy profiles and failed or unconfirmed actions.
"""
from dataclasses import dataclass
import math


GROUPS = ("kick", "stun", "aoe")
DEFAULT_CONTROL_TIMING = dict(enabled=False, minimum=0.5, maximum=0.9,
                              margin=0.10, mode="all", priority=list(GROUPS),
                              single_action=True)


@dataclass(frozen=True)
class CastTiming:
    serial: int
    kind: int
    age: float
    remaining: float
    sampled_at: float
    latency: float | None = None

    def valid_at(self, now, cast):
        if (self.serial, self.kind) != cast:
            return False
        values = (self.age, self.remaining, self.sampled_at, now)
        if not all(isinstance(x, (float, int)) and math.isfinite(x) for x in values):
            return False
        if self.latency is not None and (
            not isinstance(self.latency, (float, int))
            or not math.isfinite(self.latency) or not 0 <= self.latency <= 60
        ):
            return False
        return (
            self.serial > 0 and self.kind in (1, 2, 3)
            and self.age >= 0 and self.remaining >= 0
            and 0 <= now - self.sampled_at <= 0.25
        )


def _number(value):
    if isinstance(value, bool):
        raise ValueError("Invalid control timing")
    try:
        number = float(str(value).replace(",", "."))
    except (ValueError, TypeError, OverflowError):
        raise ValueError("Invalid control timing") from None
    if not math.isfinite(number):
        raise ValueError("Invalid control timing")
    return number


@dataclass(frozen=True)
class ControlSettings:
    enabled: bool = False
    minimum: float = 0.5
    maximum: float = 0.9
    margin: float = 0.10
    mode: str = "all"
    priority: tuple = GROUPS
    single_action: bool = True

    @classmethod
    def from_config(cls, cfg=None):
        if cfg is not None and not isinstance(cfg, dict):
            raise ValueError("Invalid control timing")
        data = DEFAULT_CONTROL_TIMING | (cfg or {})
        if not all(isinstance(data[k], bool) for k in ("enabled", "single_action")):
            raise ValueError("Invalid control timing")
        lo, hi, margin = (_number(data[k]) for k in ("minimum", "maximum", "margin"))
        if not 0 <= lo <= hi <= 60 or not 0 <= margin <= 5:
            raise ValueError("Invalid control timing")
        mode = data["mode"]
        if mode not in ("all", "interruptible"):
            raise ValueError("Invalid control mode")
        priority = data["priority"]
        if not isinstance(priority, (list, tuple)) or any(
            not isinstance(name, str) or name not in GROUPS for name in priority
        ) or len(priority) != len(set(priority)):
            raise ValueError("Invalid control priority")
        # A two-group priority from older UI revisions keeps the listed order.
        priority = tuple(priority) + tuple(group for group in GROUPS if group not in priority)
        return cls(data["enabled"], lo, hi, margin, mode, priority, True)

    def to_config(self):
        return dict(enabled=self.enabled, minimum=self.minimum, maximum=self.maximum,
                    margin=self.margin, mode=self.mode, priority=list(self.priority),
                    single_action=self.single_action)

    def groups(self, kind):
        if kind not in (1, 2, 3) or (self.mode == "interruptible" and kind != 1):
            return ()
        return tuple(group for group in self.priority if group != "kick" or kind == 1)

    def allows(self, now, cast, timing=None):
        if not cast[0] or not self.groups(cast[1]):
            return False
        if not isinstance(timing, CastTiming) or not timing.valid_at(now, cast):
            return False
        elapsed_since_sample = now - timing.sampled_at
        age = timing.age + elapsed_since_sample
        remaining = timing.remaining - elapsed_since_sample
        # The safety margin applies even without the optional delay window.
        # Hidden timing never becomes an actionable cast.
        guard = self.margin + (timing.latency or 0)
        if remaining <= guard:
            return False
        return not self.enabled or self.minimum <= age <= self.maximum

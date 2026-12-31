"""Automatic boost decisions. Temperatures are integer millidegrees Celsius."""

from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite

HOT = 95_000
COOL = 60_000
HOLD = 45  # seconds
MAX_INTERVAL = 2  # seconds between consecutive samples


@dataclass(frozen=True)
class Temperatures:
    """User-facing limits in whole degrees Celsius."""
    cpu: int = HOT // 1000
    gpu: int = HOT // 1000
    release: int = COOL // 1000

    def __post_init__(self):
        if any(type(n) is not int for n in (self.cpu, self.gpu, self.release)):
            raise ValueError("Use whole degrees Celsius.")
        if not all(1 <= self.release < trigger <= HOT // 1000 for trigger in (self.cpu, self.gpu)):
            raise ValueError("Choose triggers up to 95°C and a positive release below both triggers.")


DEFAULTS = Temperatures()


def _valid(value: int | None) -> bool:
    # Reject booleans, malformed readings and sensor sentinel values.
    return type(value) is int and 0 < value < 128_000


class Control:
    """Release only a boost this instance successfully engaged."""

    def __init__(self, limits: Temperatures = DEFAULTS) -> None:
        self.mode = "auto"
        self.limits = limits
        self.owned = False
        self.since: float | None = None
        self.last: float | None = None

    def configure(self, limits: Temperatures) -> None:
        if limits != self.limits:
            self.limits = limits
            self.gap()  # A new threshold needs its own full cool interval.

    def gap(self) -> None:
        """Discard cool time after a delayed or skipped sample."""
        self.since = self.last = None

    def step(
        self,
        t: float,
        package: int | None,
        core: int | None,
        boost: bool | None,
        override: bool | None,
        write: Callable[[bool], bool],
    ) -> None:
        """Process one sample at boot time t in seconds.

        boost is the observed switch and override is manual intent. None
        indicates unavailable data. write must recheck the switch and manual
        intent before release, and return True only on confirmed readback.
        """
        if self.mode != "auto":
            if self.mode == "on" and boost is False:
                self.owned = write(True) is True and override is not True
            if override is True:
                self.owned = False
            return
        clock_ok = type(t) in (float, int) and 0 <= t < 2**63 and isfinite(t)
        if not clock_ok:
            self.gap()
        else:
            if self.last is not None and not 0 < t - self.last <= MAX_INTERVAL:
                self.since = None
            self.last = t

        if boost is not True:
            self.owned = False
            self.since = None
            if boost is False and any(
                _valid(v) and v >= limit * 1000
                for v, limit in ((package, self.limits.cpu), (core, self.limits.gpu))
            ):
                self.owned = write(True) is True and override is not True
            return

        if override is True:
            self.owned = False

        if (
            not self.owned
            or override is not False
            or not clock_ok
            or not all(_valid(v) and v <= self.limits.release * 1000 for v in (package, core))
        ):
            self.since = None
            return

        if self.since is None:
            self.since = t
        elif t - self.since >= HOLD:
            self.since = None
            if write(False) is True:
                self.owned = False

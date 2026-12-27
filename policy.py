"""Automatic boost decisions. Temperatures are integer millidegrees Celsius."""

from collections.abc import Callable
from math import isfinite

HOT = 95_000
COOL = 60_000
HOLD = 45  # seconds
MAX_INTERVAL = 2  # seconds between consecutive samples


def _valid(value: int | None) -> bool:
    # Reject booleans, malformed readings and sensor sentinel values.
    return type(value) is int and 0 < value < 128_000


class Control:
    """Release only a boost this instance successfully engaged."""

    def __init__(self) -> None:
        self.owned = False
        self.since: float | None = None
        self.last: float | None = None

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
                v is not None and _valid(v) and v >= HOT for v in (package, core)
            ):
                self.owned = write(True) is True and override is not True
            return

        if override is True:
            self.owned = False

        if (
            not self.owned
            or override is not False
            or not clock_ok
            or not all(v is not None and _valid(v) and v <= COOL for v in (package, core))
        ):
            self.since = None
            return

        if self.since is None:
            self.since = t
        elif t - self.since >= HOLD:
            self.since = None
            if write(False) is True:
                self.owned = False

"""Use the time of the HA that issued an event, never the event itself."""
from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from time import monotonic
from typing import Callable


class HACommandClock:
    """Bound HA time between request start and reply, accounting for Date truncation.

    Only the HA transport feeds successful, uncached replies. One immutable
    observation is safe to read from both the event loop and executor threads.
    """

    def __init__(self, wall: Callable[[], datetime], tick: Callable[[], float] = monotonic):
        self.wall = wall
        self.tick = tick
        self._sample: tuple[float, float, float] | None = None

    def observe(self, headers, started: float) -> None:
        end = self.tick()
        if not 0 <= end - started <= 1 or headers.get("Age", "0") != "0":
            return
        try:
            stamp = parsedate_to_datetime(headers.get("Date", ""))
            if stamp.tzinfo is None or abs((stamp - self.wall()).total_seconds()) > 30:
                return
            second = stamp.timestamp()
        except (ValueError, TypeError, OverflowError, OSError):
            return
        # A Date stamp can have been generated anywhere within the round trip.
        lo, hi = second - end, second + 1 - started
        previous = self._sample
        if previous is not None and end - previous[0] < 120:
            _, old_lo, old_hi = previous
            if hi < old_lo - 0.05 or lo > old_hi + 0.05:
                return  # Do not jump on a lone outlier.
            lo, hi = max(lo, old_lo - 0.05), min(hi, old_hi + 0.05)
        self._sample = (end, lo, hi)

    def _time(self) -> tuple[datetime, float, float | None]:
        sample = self._sample
        now = self.tick()
        if sample is None or not 0 <= now - sample[0] < 120:
            return self.wall(), 0, None
        at, lo, hi = sample
        center = datetime.fromtimestamp(now + (lo + hi) / 2, timezone.utc)
        return center, (hi - lo) / 2, now - at

    def __call__(self) -> datetime:
        return self._time()[0]

    def fresh(self, fired: datetime, limit: float) -> bool:
        now, error, _ = self._time()
        age = (now - fired).total_seconds()
        return age - error >= -2 and age + error < limit

    def diagnostics(self) -> dict:
        now, error, age = self._time()
        return {
            "source": "ha-date" if age is not None else "local",
            "sampleAgeMs": round(age * 1000) if age is not None else None,
            "offsetMs": round((now - self.wall()).total_seconds() * 1000) if age is not None else None,
            "uncertaintyMs": round(error * 1000) if age is not None else None,
        }


def fresh(clock: Callable[[], datetime], fired: datetime, limit: float) -> bool:
    if isinstance(clock, HACommandClock):
        return clock.fresh(fired, limit)
    return -2 <= (clock() - fired).total_seconds() < limit

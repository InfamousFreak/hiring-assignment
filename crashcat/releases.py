"""Remember which releases each app method has been seen in.

A method that stops appearing just as a new one shows up has probably been
renamed or moved. That is read from the reports, without knowing the app.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Iterable

# A release holding less than this share of a method's reports is ignored, so
# that one damaged or odd release line cannot change when a method was seen.
_NOISE_SHARE = 0.02


def release_order(release: str) -> tuple[int, ...]:
    """'4.10.0' sorts after '4.9.1'."""
    return tuple(int(number) for number in re.findall(r"\d+", release))


class ReleaseHistory:
    def __init__(self) -> None:
        self._seen: defaultdict[str, Counter] = defaultdict(Counter)

    def add(self, frames: Iterable[str], release: str) -> None:
        order = release_order(release)
        if order:
            for frame in set(frames):
                self._seen[frame][order] += 1

    def replaced(self, old: Iterable[str], new: Iterable[str]) -> bool:
        """Did every method in `old` stop before any method in `new` began?"""
        ends = [self._releases(frame) for frame in old]
        starts = [self._releases(frame) for frame in new]
        if not ends or not starts or not all(ends) or not all(starts):
            return False
        return max(map(max, ends)) < min(map(min, starts))

    def _releases(self, frame: str) -> list[tuple[int, ...]]:
        counts = self._seen.get(frame, Counter())
        floor = _NOISE_SHARE * counts.total()
        return [release for release, n in counts.items() if n >= floor]

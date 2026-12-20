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


Order = tuple[tuple[int, str], ...]


def release_order(release: str) -> Order:
    """'4.10.0' sorts after '4.9.1'.

    Numbers are compared by length and then digits, not converted, because
    Python refuses to convert a very long run of digits.
    """
    numbers = (n.lstrip("0") for n in re.findall(r"\d+", release))
    return tuple((len(n), n) for n in numbers)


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

    def _releases(self, frame: str) -> list[Order]:
        counts = self._seen.get(frame, Counter())
        floor = _NOISE_SHARE * counts.total()
        return [release for release, n in counts.items() if n >= floor]

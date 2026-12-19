"""Compare a grouping with known issue labels.

Pairwise scores ask, over every pair of reports: were pairs of the same issue
put together (recall), and were pairs put together really the same issue
(precision)?
"""

import sys
from collections import Counter
from collections.abc import Hashable, Sequence
from dataclasses import dataclass

from .group import Grouper
from .parser import Report, parse


@dataclass(frozen=True)
class Score:
    precision: float
    recall: float

    @property
    def f1(self) -> float:
        total = self.precision + self.recall
        return 2 * self.precision * self.recall / total if total else 0.0


def pairwise(labels: Sequence[Hashable], groups: Sequence[Hashable]) -> Score:
    def pairs(counts: Counter) -> int:
        return sum(n * (n - 1) // 2 for n in counts.values())

    together = pairs(Counter(zip(labels, groups, strict=True)))
    in_groups, in_labels = pairs(Counter(groups)), pairs(Counter(labels))
    return Score(
        precision=together / in_groups if in_groups else 1.0,
        recall=together / in_labels if in_labels else 1.0,
    )


def main(path: str) -> None:
    """Score the grouping on a file whose reports carry an issue_id line."""
    with open(path, encoding="utf-8-sig", errors="replace") as file:
        reports = [r for r in parse(file) if isinstance(r, Report) and r.label]
    grouper = Grouper()
    groups = [grouper.assign(r.trace) for r in reports]
    labels = [r.label for r in reports]
    score = pairwise(labels, groups)
    print(f"reports: {len(reports)}")
    print(f"labelled issues: {len(set(labels))}, found: {len(set(groups))}")
    print(f"precision: {score.precision:.3f}")
    print(f"recall:    {score.recall:.3f}")
    print(f"F1:        {score.f1:.3f}")
    for label in sorted(set(labels)):
        parts = Counter(g for l, g in zip(labels, groups) if l == label)
        if len(parts) > 1:
            print(f"split: {label} -> {dict(parts)}")


if __name__ == "__main__":
    main(sys.argv[1])

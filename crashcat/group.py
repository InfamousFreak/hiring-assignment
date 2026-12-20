"""Decide which issue a report belongs to.

Reports are placed one at a time and an issue's ID never changes afterwards:
it is derived from the first signature seen for it, and issues are never merged.
"""

import hashlib
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from .parser import Report
from .releases import ReleaseHistory
from .trace import parse_trace

# Different ways the same unhandled null is reported. Kotlin's requireNotNull()
# and checkNotNull() throw the last two.
_NULL_FAILURES = {
    ("java.lang.NullPointerException", None),
    ("java.lang.IllegalArgumentException", "Required value was null."),
    ("java.lang.IllegalStateException", "Required value was null."),
}


@dataclass(frozen=True)
class Signature:
    error: str  # type of the root cause
    frames: tuple[str, ...]  # app frames; library frames if there are none
    in_app: bool
    message: str  # root cause message with the changing values removed

    @property
    def key(self) -> tuple:
        """Reports with equal keys are the same issue.

        The message only counts when there is no app code to go by.
        """
        return (self.error, self.frames, "" if self.in_app else self.message)

    @property
    def failing_class(self) -> str:
        return self.frames[0].rsplit(".", 1)[0]


def signature(trace: str) -> Signature:
    chain = parse_trace(trace)
    root = chain[-1]
    # A root cause thrown inside a library may carry no app frames of its own,
    # so use the deepest exception in the chain that does.
    for exception in reversed(chain):
        if exception.app_frames:
            return Signature(root.type, _without_recursion(exception.app_frames),
                             True, message_template(root.message))
    frames = next((e.frames for e in reversed(chain) if e.frames), ())
    return Signature(root.type, frames[:3], False, message_template(root.message))


def _without_recursion(frames: tuple[str, ...]) -> tuple[str, ...]:
    """Reduce runaway recursion to the methods in the cycle.

    How deep the recursion got, and where the trace was cut off, say nothing
    about the mistake. A method seen three times or more is taken as a cycle.
    """
    counts = Counter(frames)
    cycle = sorted(f for f, n in counts.items() if n >= 3)
    return tuple(cycle) or frames


def message_template(message: str) -> str:
    """Remove the parts of a message that change from report to report."""
    text = message.split("\n")[0]
    text = re.sub(r"(https?://[^\s?]+)\S*", r"\1", text)  # URL query
    text = re.sub(r"\"[^\"]*\"|'[^']*'", "?", text)  # quoted values
    text = re.sub(r"[{\[].*", "", text)  # dumped objects
    return re.sub(r"\S*\d\S*", "#", text)  # numbers and IDs


class Grouper:
    def __init__(self) -> None:
        self._by_key: dict[tuple, str] = {}
        self._known: list[tuple[Signature, str]] = []
        self._history = ReleaseHistory()

    def group(self, reports: Sequence[Report]) -> list[str]:
        """Return the issue ID of each report in one file.

        All releases are recorded before any report is placed, so the order of
        reports in a file does not hide that a method has been replaced.
        """
        signatures = [signature(r.trace) for r in reports]
        for new, report in zip(signatures, reports):
            if new.in_app:
                self._history.add(new.frames, report.release)
        return [self._place(new) for new in signatures]

    def restore(self, trace: str, release: str, issue: str) -> None:
        """Relearn a report that was placed in an earlier run."""
        old = signature(trace)
        if old.in_app:
            self._history.add(old.frames, release)
        if old.key not in self._by_key:
            self._by_key[old.key] = issue
            self._known.append((old, issue))

    def assign(self, trace: str) -> str:
        """Return the issue ID for one trace, with no release information."""
        return self._place(signature(trace))

    def _place(self, new: Signature) -> str:
        issue = self._by_key.get(new.key)
        if issue is None:
            issue = self._related(new) or _issue_id(new)
            self._by_key[new.key] = issue
            self._known.append((new, issue))
        return issue

    def _related(self, new: Signature) -> str | None:
        for old, issue in self._known:
            if (_same_failure_by_another_route(old, new)
                    or self._successor(old, new)):
                return issue
        return None

    def _successor(self, old: Signature, new: Signature) -> bool:
        """Is `new` what `old` turned into in a later release?"""
        if not (old.in_app and new.in_app):
            return False
        if old.frames == new.frames:
            return (_is_null_failure(old) and _is_null_failure(new)
                    and old.error != new.error)
        if (old.error, old.message) != (new.error, new.message):
            return False
        gone = [f for f in old.frames if f not in new.frames]
        added = [f for f in new.frames if f not in old.frames]
        if not self._history.replaced(gone, added):
            return False
        # A rename leaves the other methods as they were. A move to another
        # package changes every name, but not the class and method parts.
        kept = [f for f in old.frames if f not in gone]
        return (bool(kept) and kept == [f for f in new.frames if f not in added]
                or _short_names(old.frames) == _short_names(new.frames))


def _same_failure_by_another_route(a: Signature, b: Signature) -> bool:
    """Two methods of one class, failing alike, reached from a common caller.

    Covers errors that strike whichever method happens to be running, such as
    running out of memory. Traces with the same innermost method but different
    callers are deliberately left apart: that is how a shared helper looks.
    """
    return (
        a.in_app and b.in_app
        and a.error == b.error
        and a.message == b.message
        and a.frames[0] != b.frames[0]
        and a.failing_class == b.failing_class
        and bool(set(a.frames[1:]) & set(b.frames[1:]))
    )


def _is_null_failure(s: Signature) -> bool:
    return any(s.error == error and message in (None, s.message)
               for error, message in _NULL_FAILURES)


def _short_names(frames: tuple[str, ...]) -> list[list[str]]:
    return [frame.split(".")[-2:] for frame in frames]


def _issue_id(first: Signature) -> str:
    digest = hashlib.sha256(repr(first.key).encode()).hexdigest()
    return f"CR-{digest[:8]}"

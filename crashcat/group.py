"""Decide which issue a report belongs to.

Reports are placed one at a time and an issue's ID never changes afterwards:
it is derived from the first signature seen for it, and issues are never merged.
"""

import hashlib
import re
from collections import Counter
from dataclasses import dataclass

from .trace import parse_trace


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
        self._known: dict[str, list[tuple[Signature, str]]] = {}  # by error type

    def assign(self, trace: str) -> str:
        """Return the ID of the issue this stack trace belongs to."""
        new = signature(trace)
        issue = self._by_key.get(new.key)
        if issue is None:
            issue = self._related(new) or _issue_id(new)
            self._by_key[new.key] = issue
            self._known.setdefault(new.error, []).append((new, issue))
        return issue

    def _related(self, new: Signature) -> str | None:
        for old, issue in self._known.get(new.error, []):
            if _same_failure_by_another_route(old, new):
                return issue
        return None


def _same_failure_by_another_route(a: Signature, b: Signature) -> bool:
    """Two methods of one class, failing alike, reached from a common caller.

    Covers errors that strike whichever method happens to be running, such as
    running out of memory. Traces with the same innermost method but different
    callers are deliberately left apart: that is how a shared helper looks.
    """
    return (
        a.in_app and b.in_app
        and a.message == b.message
        and a.frames[0] != b.frames[0]
        and a.failing_class == b.failing_class
        and bool(set(a.frames[1:]) & set(b.frames[1:]))
    )


def _issue_id(first: Signature) -> str:
    digest = hashlib.sha256(repr(first.key).encode()).hexdigest()
    return f"CR-{digest[:8]}"

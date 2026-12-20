"""Name an issue the way a developer would: what failed, where, and why."""

import re

from .group import Signature, signature
from .trace import parse_trace

_LIMIT = 90


def titles(examples: dict[str, str]) -> dict[str, str]:
    """A title for each issue ID, from one stack trace of each.

    Issues that would share a title, because they fail in the same shared
    helper, also name the first caller that tells them apart.
    """
    signatures = {issue: signature(trace) for issue, trace in examples.items()}
    plain = {issue: _title(examples[issue], s)
             for issue, s in signatures.items()}
    result = {}
    for issue, title in plain.items():
        twins = [signatures[other] for other, t in plain.items()
                 if t == title and other != issue]
        if twins:
            frames = signatures[issue].frames
            caller = next(
                (f for i, f in enumerate(frames)
                 if any(t.frames[i:i + 1] != (f,) for t in twins)), None)
            if caller:
                title = f"{title} (via {_short(caller)})"
        result[issue] = title
    return result


def _title(trace: str, found: Signature) -> str:
    error = found.error.rsplit(".", 1)[-1]
    title = f"{error} in {_short(found.frames[0])}" if found.frames else error
    message = parse_trace(trace)[-1].message.split("\n")[0]
    message = re.sub(r"(https?://[^\s?]+)\?\S*", r"\1", message)
    message = re.sub(r"[\w-]*\d{3,}[\w-]*", "...", message).strip()
    if len(message) > _LIMIT:
        message = message[:_LIMIT].rstrip() + "..."
    return f"{title}: {message}" if message else title


def _short(frame: str) -> str:
    """'com.app.feed.FeedAdapter.bind' becomes 'FeedAdapter.bind'."""
    return ".".join(frame.split(".")[-2:])

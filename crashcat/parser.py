"""Read report files into Report objects, one at a time.

A file is streamed line by line, so memory does not grow with file size.
Duplicates are not detected here, because that needs the IDs of earlier files.
"""

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime, timezone

_HEADER = re.compile(r"=== report (\S+) ===\s*")
_FIELD = re.compile(r"(time|release|user|device|crashed|issue_id):(.*)")
_FRAME = re.compile(r"\s*at [^\s(]+\([^)]*\)")


@dataclass(frozen=True)
class Report:
    id: str
    time: datetime
    release: str
    user: str | None
    device: str
    crashed: bool
    trace: str
    label: str | None = None  # issue_id, present only in labelled files


@dataclass(frozen=True)
class Invalid:
    reason: str


def parse(lines: Iterable[str]) -> Iterator[Report | Invalid]:
    """Yield one result for each block that starts with '=== report'.

    Text before the first such line is one more invalid entry, unless blank.
    """
    block: list[str] = []
    for line in lines:
        line = line.rstrip("\r\n")
        if line.startswith("=== report") and block:
            yield from _parse_block(block)
            block = []
        block.append(line)
    yield from _parse_block(block)


def _parse_block(block: list[str]) -> Iterator[Report | Invalid]:
    if not any(line.strip() for line in block):
        return
    header = _HEADER.fullmatch(block[0])
    if not header:
        yield Invalid("bad header")
        return

    fields: dict[str, str] = {}
    body_start = 1
    while body_start < len(block):
        field = _FIELD.fullmatch(block[body_start])
        if not field:
            break
        fields[field[1]] = field[2].strip()
        body_start += 1

    for name in ("time", "release", "device", "crashed"):
        if not fields.get(name):
            yield Invalid(f"missing {name}")
            return
    time = _parse_time(fields["time"])
    if time is None:
        yield Invalid("bad time")
        return
    if fields["crashed"] not in ("yes", "no"):
        yield Invalid("bad crashed value")
        return

    trace = "\n".join(block[body_start:]).strip("\n")
    if not any(_FRAME.match(line) for line in block[body_start:]):
        yield Invalid("no stack trace")
        return

    yield Report(
        id=header[1],
        time=time,
        release=fields["release"],
        user=fields.get("user") or None,
        device=fields["device"],
        crashed=fields["crashed"] == "yes",
        trace=trace,
        label=fields.get("issue_id"),
    )


def _parse_time(text: str) -> datetime | None:
    """Parse an ISO 8601 date-time into UTC; no zone means UTC already."""
    if "T" not in text:
        return None
    try:
        time = datetime.fromisoformat(text)
        if not time.tzinfo:
            time = time.replace(tzinfo=timezone.utc)
        return time.astimezone(timezone.utc)
    except (ValueError, OverflowError):  # overflow: year 1 east of Greenwich
        return None

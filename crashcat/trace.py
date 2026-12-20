"""Turn stack trace text into the chain of exceptions it describes.

The app's own code is told apart from platform and library code by package
prefix, so nothing here depends on which app sent the report.
"""

import re
from dataclasses import dataclass

_LIBRARY_PREFIXES = (
    "android.", "androidx.", "com.android.", "com.google.android.",
    "dalvik.", "java.", "javax.", "kotlin.", "kotlinx.", "libcore.",
    "okhttp3.", "okio.", "retrofit2.", "sun.", "com.squareup.",
)
# A message past this length adds nothing and makes pattern matching crawl.
_MESSAGE_LIMIT = 500
_FRAME = re.compile(r"\s*at ([^\s(]+)\([^)]*\)")
# A dotted class name, or a bare one that says it is an error.
_EXCEPTION = re.compile(
    r"([\w$.]*(?:Exception|Error|Throwable)|[\w$]+(?:\.[\w$]+)+)(?::\s?(.*))?")
_UNNAMED = "UnknownError"  # for a trace that starts straight at its frames
# Compiler-made parts of a name: lambda numbers, generated class suffixes.
_GENERATED = re.compile(r"\$+(?:\d+|lambda\$?\d*)(?=\$|\.|$)")


@dataclass(frozen=True)
class ExceptionInfo:
    type: str
    message: str
    frames: tuple[str, ...]  # "package.Class.method", innermost first

    @property
    def app_frames(self) -> tuple[str, ...]:
        return tuple(f for f in self.frames if not is_library(f))


def is_library(frame: str) -> bool:
    return frame.startswith(_LIBRARY_PREFIXES)


def parse_trace(text: str) -> list[ExceptionInfo]:
    """Return the exception chain, outermost first. Suppressed blocks are skipped."""
    chain: list[tuple[str, str, list[str]]] = []
    suppressed_indent: int | None = None
    for line in text.split("\n"):
        stripped = line.strip()
        indent = len(line) - len(line.lstrip())
        if suppressed_indent is not None:
            if indent > suppressed_indent or (
                indent == suppressed_indent and stripped.startswith("Caused by:")
                and indent > 0
            ):
                continue
            suppressed_indent = None
        if stripped.startswith("Suppressed:"):
            suppressed_indent = indent
            continue

        frame = _FRAME.match(line)
        if frame:
            if not chain:
                chain.append((_UNNAMED, "", []))
            chain[-1][2].append(_GENERATED.sub("", frame[1]))
            continue
        is_cause = stripped.startswith("Caused by: ")
        if is_cause or not chain:
            head = stripped.removeprefix("Caused by: ")
            match = _EXCEPTION.fullmatch(head)
            kind, message = (match[1], match[2] or "") if match else (head, "")
            chain.append((kind, message, []))
        elif not chain[-1][2] and not stripped.startswith("..."):
            # A message that runs over several lines.
            kind, message, frames = chain[-1]
            chain[-1] = (kind, f"{message}\n{stripped}", frames)
    return [ExceptionInfo(k, m[:_MESSAGE_LIMIT], tuple(f))
            for k, m, f in chain] or [ExceptionInfo(_UNNAMED, "", ())]

"""Tiny zero-dependency ANSI colour helpers.

Honours ``NO_COLOR`` and disables colour when stdout is not a TTY so piped/JSON
output stays clean. No third-party deps on purpose — KubePilot's core installs
with nothing but the standard library.
"""

from __future__ import annotations

import os
import sys

_ENABLED = (
    sys.stdout.isatty()
    and os.environ.get("NO_COLOR") is None
    and os.environ.get("TERM") != "dumb"
)


def set_enabled(value: bool) -> None:
    global _ENABLED
    _ENABLED = value


def _wrap(code: str, text: str) -> str:
    if not _ENABLED:
        return text
    return f"\x1b[{code}m{text}\x1b[0m"


def bold(t: str) -> str:
    return _wrap("1", t)


def dim(t: str) -> str:
    return _wrap("2", t)


def red(t: str) -> str:
    return _wrap("31", t)


def green(t: str) -> str:
    return _wrap("32", t)


def yellow(t: str) -> str:
    return _wrap("33", t)


def blue(t: str) -> str:
    return _wrap("34", t)


def magenta(t: str) -> str:
    return _wrap("35", t)


def cyan(t: str) -> str:
    return _wrap("36", t)


def orange(t: str) -> str:
    return _wrap("38;5;208", t)


def severity(sev: str, text: str | None = None) -> str:
    text = text if text is not None else sev
    return {
        "critical": red,
        "high": orange,
        "medium": yellow,
        "low": blue,
    }.get(sev, lambda s: s)(text)


def risk(level: str, text: str | None = None) -> str:
    text = text if text is not None else level
    return {
        "high": red,
        "medium": yellow,
        "low": green,
    }.get(level, lambda s: s)(text)


def health(score: float) -> str:
    s = f"{score:.0f}%"
    if score >= 90:
        return green(bold(s))
    if score >= 70:
        return yellow(bold(s))
    return red(bold(s))

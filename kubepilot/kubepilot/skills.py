"""The skills engine.

A *skill* is a Markdown remediation playbook with a small YAML frontmatter block
(see ``skills/README.md``). Skills are the open, extensible knowledge base that
powers KubePilot's offline diagnosis: each incident ``reason`` is matched to a
skill, and the skill supplies the fix, its risk class, and whether it is eligible
for auto-remediation.

The frontmatter parser is intentionally minimal and zero-dependency. It supports
exactly the forms documented in the skill schema:

    key: scalar              # optionally "quoted"; true/false -> bool
    key: [a, b, c]           # inline list
    key:                     # block list
      - item
      - item
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import config

_SECTION_RE = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)


def _scalar(s: str) -> Any:
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ("'", '"'):
        return s[1:-1]
    low = s.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    return s


def parse_frontmatter(text: str) -> dict[str, Any]:
    """Parse the constrained frontmatter subset into a dict."""
    data: dict[str, Any] = {}
    lines = text.splitlines()
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or line[:1] in (" ", "\t"):
            i += 1
            continue
        m = re.match(r"^([A-Za-z0-9_]+):\s*(.*)$", line)
        if not m:
            i += 1
            continue
        key, val = m.group(1), m.group(2).strip()
        if val == "":
            items: list[Any] = []
            j = i + 1
            while j < n and re.match(r"^\s+-\s+", lines[j]):
                items.append(_scalar(re.sub(r"^\s+-\s+", "", lines[j])))
                j += 1
            data[key] = items
            i = j
        elif val.startswith("[") and val.endswith("]"):
            inner = val[1:-1].strip()
            data[key] = [_scalar(x) for x in inner.split(",")] if inner else []
            i += 1
        else:
            data[key] = _scalar(val)
            i += 1
    return data


def split_skill(text: str) -> tuple[dict[str, Any], str]:
    """Split a skill file into (frontmatter dict, markdown body)."""
    if text.startswith("﻿"):
        text = text[1:]
    fm = text.lstrip()
    if fm.startswith("---"):
        rest = fm[3:]
        end = rest.find("\n---")
        if end != -1:
            front = rest[:end]
            body = rest[end + 4:]
            return parse_frontmatter(front), body.lstrip("\n")
    return {}, text


def _section(body: str, name: str) -> str:
    """Extract the text of a ``## <name>`` section from the markdown body."""
    matches = list(_SECTION_RE.finditer(body))
    for idx, m in enumerate(matches):
        if m.group(1).strip().lower() == name.lower():
            start = m.end()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body)
            return body[start:end].strip()
    return ""


@dataclass
class Skill:
    name: str
    title: str
    reasons: list[str]
    severity: str
    risk: str
    auto: bool
    summary: str
    action: str
    commands: list[str] = field(default_factory=list)
    verify: list[str] = field(default_factory=list)
    rollback: list[str] = field(default_factory=list)
    references: list[str] = field(default_factory=list)
    body: str = ""
    path: Path | None = None

    @property
    def root_cause(self) -> str:
        return _section(self.body, "Root cause") or self.summary

    @classmethod
    def from_file(cls, path: Path) -> "Skill | None":
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            return None
        fm, body = split_skill(text)
        if not fm.get("name") or not fm.get("reasons"):
            return None

        def _aslist(v: Any) -> list[str]:
            if isinstance(v, list):
                return [str(x) for x in v]
            if v in (None, ""):
                return []
            return [str(v)]

        return cls(
            name=str(fm.get("name")),
            title=str(fm.get("title", fm.get("name"))),
            reasons=_aslist(fm.get("reasons")),
            severity=str(fm.get("severity", "medium")),
            risk=str(fm.get("risk", "medium")),
            auto=bool(fm.get("auto", False)),
            summary=str(fm.get("summary", "")),
            action=str(fm.get("action", "remediate")),
            commands=_aslist(fm.get("commands")),
            verify=_aslist(fm.get("verify")),
            rollback=_aslist(fm.get("rollback")),
            references=_aslist(fm.get("references")),
            body=body,
            path=path,
        )


class SkillRegistry:
    """Loads every skill in the skills dir and indexes them by incident reason."""

    def __init__(self, skills: list[Skill]):
        self.skills = sorted(skills, key=lambda s: s.name)
        self._by_reason: dict[str, Skill] = {}
        for skill in self.skills:
            for reason in skill.reasons:
                self._by_reason.setdefault(reason, skill)

    @classmethod
    def load(cls, directory: Path | None = None) -> "SkillRegistry":
        directory = directory or config.skills_dir()
        skills: list[Skill] = []
        if directory.is_dir():
            for path in sorted(directory.glob("*.md")):
                if path.name.lower() == "readme.md":
                    continue
                skill = Skill.from_file(path)
                if skill:
                    skills.append(skill)
        return cls(skills)

    def for_reason(self, reason: str) -> Skill | None:
        return self._by_reason.get(reason)

    def get(self, name: str) -> Skill | None:
        for s in self.skills:
            if s.name == name:
                return s
        return None

    def __len__(self) -> int:
        return len(self.skills)

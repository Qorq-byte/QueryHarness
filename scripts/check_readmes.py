"""Check the four README language views stay in step.

Run from the repository root::

    python scripts/check_readmes.py

``README.md`` is the English entry; ``README.zh-CN.md``, ``README.zh-TW.md`` and
``README.ja.md`` are the Simplified Chinese, Traditional Chinese and Japanese mirrors.
The checker compares section counts and relative link targets for both the READMEs
and their localized setup guides in ``docs/guides/``. It resolves local
links, images and anchors, runs the SQLite example, rejects a duplicated English page or a
concatenated bilingual page, and verifies that the static diagram fits on one page.
Standard library only.
"""

from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
FILES = ("README.md", "README.zh-CN.md", "README.zh-TW.md", "README.ja.md")
GUIDES = {name: name.replace("README", "docs/guides/setup") for name in FILES}

LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
IMAGE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)\)")
HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
FENCE = re.compile(r"^```")


def strip_code(text: str) -> str:
    lines: list[str] = []
    inside = False
    for line in text.splitlines():
        if FENCE.match(line.strip()):
            inside = not inside
            lines.append("")
            continue
        lines.append("" if inside else line)
    return "\n".join(lines)


def headings(text: str) -> list[tuple[int, str]]:
    result: list[tuple[int, str]] = []
    for line in strip_code(text).splitlines():
        match = HEADING.match(line)
        if match:
            result.append((len(match.group(1)), match.group(2).strip()))
    return result


def slug(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"`", "", value)
    value = re.sub(r"[^\w\s\u4e00-\u9fff\u3040-\u30ff-]", "", value, flags=re.UNICODE)
    return re.sub(r"\s+", "-", value)


def anchors(text: str) -> set[str]:
    seen: dict[str, int] = {}
    result: set[str] = set()
    for _, title in headings(text):
        base = slug(title)
        count = seen.get(base, 0)
        result.add(base if count == 0 else f"{base}-{count}")
        seen[base] = count + 1
    return result


def h2(text: str) -> list[str]:
    return [title for level, title in headings(text) if level == 2]


def body_targets(text: str, readme: str) -> list[str]:
    """Compare local destinations, accounting for language switches and guide backlinks."""
    body = strip_code(text)
    localized = {GUIDES[readme]: GUIDES["README.md"], f"../../{readme}": "../../README.md"}
    targets: list[str] = []
    for raw in LINK.findall(body) + IMAGE.findall(body):
        if raw.startswith(("http://", "https://", "mailto:", "#")):
            continue
        target = urlparse(unquote(raw)).path
        if target not in FILES:
            targets.append(localized.get(target, target))
    return sorted(targets)


def check_links(path: Path, problems: list[str]) -> None:
    text = strip_code(path.read_text(encoding="utf-8"))
    local_anchors = anchors(text)
    for raw in LINK.findall(text) + IMAGE.findall(text):
        target = raw.strip()
        if target.startswith(("<", "http://", "https://", "mailto:")):
            continue
        decoded = unquote(target)
        if decoded.startswith("#"):
            name = decoded[1:]
            if name and name not in local_anchors:
                problems.append(f"{path.name}: missing anchor {target}")
            continue
        parsed = urlparse(decoded)
        candidate = (path.parent / parsed.path).resolve()
        if not candidate.exists():
            problems.append(f"{path.name}: missing file {parsed.path}")
            continue
        if parsed.fragment and candidate.suffix == ".md":
            other = strip_code(candidate.read_text(encoding="utf-8"))
            if parsed.fragment not in anchors(other):
                problems.append(f"{path.name}: missing anchor {target} in {parsed.path}")


def check_first_query(path: Path, text: str, problems: list[str]) -> None:
    """Run the displayed SQL against the same local fixture used by the setup guide."""
    examples = re.findall(r"```sql\n(.*?)\n```\s+```text\n(.*?)\n```", text, re.DOTALL)
    if not examples:
        problems.append(f"{path.name}: missing SQL and expected result")
        return
    sql, expected = examples[0]
    try:
        with closing(sqlite3.connect(":memory:")) as connection:
            connection.executescript(
                (ROOT / "tests/fixtures/test_schema.sql").read_text(encoding="utf-8")
            )
            connection.execute("PRAGMA query_only = ON")
            result = connection.execute(sql)
            actual = [[col[0] for col in result.description or ()]]
            actual.extend([str(value) for value in row] for row in result)
    except sqlite3.Error as exc:
        problems.append(f"{path.name}: invalid SQLite example ({exc})")
        return
    if actual != [line.split() for line in expected.splitlines()]:
        problems.append(f"{path.name}: SQLite result differs from the displayed table")


def check_editions(files: dict[str, str], problems: list[str]) -> None:
    expected_count: int | None = None
    expected_targets: list[str] = []
    for readme, name in files.items():
        path = ROOT / name
        if not path.is_file():
            problems.append(f"missing file {name}")
            continue
        text = path.read_text(encoding="utf-8")
        levels = [level for level, _ in headings(text)]
        if levels.count(1) != 1:
            problems.append(f"{name}: expected exactly one level-1 title, found {levels.count(1)}")
        count = len(h2(text))
        targets = body_targets(text, readme)
        if expected_count is None:
            expected_count, expected_targets = count, targets
        if count != expected_count:
            problems.append(f"{name}: expected {expected_count} sections, found {count}")
        if targets != expected_targets:
            diff = set(targets).symmetric_difference(expected_targets)
            problems.append(f"{name}: local links differ from {files['README.md']}: {sorted(diff)}")
        if name == "README.md" and re.search(r"^# 简体中文\s*$", text, re.MULTILINE):
            problems.append("README.md: Chinese section found; keep languages on separate pages")
        check_links(path, problems)
        if name == readme:
            switches = set(LINK.findall(strip_code(text))).intersection(FILES)
            if switches != set(FILES) - {name}:
                problems.append(f"{name}: missing or incorrect language switch")
            check_first_query(path, text, problems)


def main() -> None:
    problems: list[str] = []
    if (ROOT / "README.en.md").exists():
        problems.append("README.en.md is a duplicate of the English README; remove it")
    check_editions({name: name for name in FILES}, problems)
    check_editions(GUIDES, problems)

    animated = (ROOT / "assets/runtime-flow.svg").read_text(encoding="utf-8")
    static = (ROOT / "assets/runtime-flow-static.svg").read_text(encoding="utf-8")
    if "<animate" not in animated:
        problems.append("assets/runtime-flow.svg: no animation found")
    if "<animate" in static:
        problems.append("assets/runtime-flow-static.svg: still contains animation")
    box = re.search(r'viewBox="0 0 (\d+) (\d+)"', static)
    if not box or int(box.group(2)) > 500:
        problems.append(
            "assets/runtime-flow-static.svg: taller than 500 px; keep the one-page layout"
        )

    if problems:
        print("README checks failed:")
        for item in problems:
            print("  -", item)
        raise SystemExit(1)
    print(
        f"README checks passed: {len(FILES)} language views and {len(GUIDES)} setup guides, "
        "links, images and SQLite examples verified, static diagram checked."
    )


if __name__ == "__main__":
    main()

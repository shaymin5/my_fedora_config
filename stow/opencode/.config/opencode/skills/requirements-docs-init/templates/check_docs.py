"""需求文档体系检查脚本：只读、只用标准库、不 import 项目代码。

用法：uv run tools/check_docs.py [--root PATH] [--sources SUFFIXES] [--extra PATH] [--no-visual]
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

MANAGED_DOCS: tuple[str, ...] = (
    "docs/requirements.md",
    "docs/requirements-status.md",
    "docs/requirements-modified.md",
    "docs/visual-design.md",
    "docs/visual-design-status.md",
    "docs/smoke-checklist.md",
)
ROOT_DOCS: tuple[str, ...] = ("AGENTS.md", "CLAUDE.md", "README.md")
REQUIRED_DOCS: tuple[str, ...] = ("docs/requirements.md", "docs/requirements-status.md", "docs/requirements-modified.md")
OPTIONAL_DOCS: tuple[str, ...] = ("docs/smoke-checklist.md",)
STATUS_VALUES: tuple[str, ...] = ("✅ 已完成", "🚧 部分完成", "⬜ 未开始", "❓ 需求未明确", "⛔ 暂不做")
MODIFIED_FIELDS: tuple[str, ...] = ("类型", "变更内容", "原行为", "待处理实现位置", "记录日期")
PATH_SUFFIXES: frozenset[str] = frozenset(
    {
        ".md",
        ".py",
        ".qml",
        ".js",
        ".ts",
        ".tsx",
        ".jsx",
        ".json",
        ".toml",
        ".yaml",
        ".yml",
        ".svg",
        ".sh",
        ".css",
        ".html",
        ".rs",
        ".go",
        ".java",
        ".c",
        ".h",
        ".cpp",
        ".txt",
        ".ini",
        ".conf",
        ".cfg",
        ".lock",
        ".sql",
    }
)
SKIP_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        ".venv",
        "venv",
        "__pycache__",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        "dist",
        "build",
        "target",
        ".tox",
        ".idea",
        ".vscode",
    }
)
EXTRA_ROOTS: tuple[str, ...] = ()
ALLOWLIST: frozenset[str] = frozenset()

_TOC_DOCS: tuple[str, ...] = ("docs/requirements.md", "docs/visual-design.md", "docs/smoke-checklist.md")
_REQUIREMENTS = "docs/requirements.md"
_REQUIREMENTS_STATUS = "docs/requirements-status.md"
_REQUIREMENTS_MODIFIED = "docs/requirements-modified.md"
_VISUAL_DESIGN = "docs/visual-design.md"
_VISUAL_DESIGN_STATUS = "docs/visual-design-status.md"

_HEADING = re.compile(r"^(#{2,4})\s+(.+)$")
_NUMBERED_TITLE = re.compile(r"^([0-9]+(?:\.[0-9]+)*)\.?\s+(.*)$")
_H2 = re.compile(r"^##\s+(.+)$")
_TOC_HEADING = re.compile(r"^##\s+目录$")
_TOC_ENTRY = re.compile(r"^- \[(.+?)\]\(#.+?\)$")
_ZERO_VOLUME = re.compile(r"^##\s+0\.")
_STATUS_ENTRY = re.compile(r"^- \*\*(R|V)([0-9]+(?:\.[0-9]+)*)\s+(.*?)\*\*\s*——\s*(.+)$")
_ID_REF = re.compile(r"(?<![A-Za-z])(R|V)([0-9]+(?:\.[0-9]+)*)")
_BACKTICK = re.compile(r"`([^`]+)`")


@dataclass(frozen=True)
class Problem:
    path: str  # 相对 root 的 POSIX 路径
    line: int  # 1-based；无法定位时为 0
    message: str


@dataclass(frozen=True)
class Heading:
    level: int  # 2~4
    number: str  # "2.3"；非数字标题为 ""
    title: str
    line: int


@dataclass(frozen=True)
class StatusEntry:
    prefix: str  # "R" | "V"
    number: str
    title: str
    status: str
    acceptance: str
    line: int


def headings(text: str) -> list[Heading]:
    result: list[Heading] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        match = _HEADING.match(line)
        if match is None:
            continue
        title = match.group(2).strip()
        numbered = _NUMBERED_TITLE.match(title)
        if numbered is None:
            result.append(Heading(len(match.group(1)), "", title, line_no))
        else:
            result.append(Heading(len(match.group(1)), numbered.group(1), numbered.group(2), line_no))
    return result


def _toc_rows(text: str) -> list[tuple[str, int]]:
    lines = text.splitlines()
    rows: list[tuple[str, int]] = []
    for index, line in enumerate(lines):
        if _TOC_HEADING.match(line) is None:
            continue
        for line_no, candidate in enumerate(lines[index + 1 :], start=index + 2):
            if _H2.match(candidate):
                break
            entry = _TOC_ENTRY.match(candidate)
            if entry is not None:
                rows.append((entry.group(1), line_no))
    return rows


def toc_entries(text: str) -> list[str]:
    return [title for title, _ in _toc_rows(text)]


def _h2_rows(text: str) -> list[tuple[str, int]]:
    rows: list[tuple[str, int]] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        match = _H2.match(line)
        if match is not None and match.group(1).strip() != "目录":
            rows.append((match.group(1).strip(), line_no))
    return rows


def h2_titles(text: str) -> list[str]:
    return [title for title, _ in _h2_rows(text)]


def leaf_numbers(items: Sequence[Heading], skip_prefixes: Sequence[str]) -> set[str]:
    numbers = {
        item.number
        for item in items
        # 空 number 是「目录」这类非编号标题，不构成需求节；
        # skip_prefixes 形如 "0."：整棵子树连同根节号（"0"）一起跳过
        if item.number
        and not any(
            item.number.startswith(prefix) or f"{item.number}.".startswith(prefix)
            for prefix in skip_prefixes
        )
    }
    return {number for number in numbers if not any(other.startswith(f"{number}.") for other in numbers)}


def exempt_lines(text: str) -> set[int]:
    lines = text.splitlines()
    exempt: set[int] = set()
    start: int | None = None
    for line_no, line in enumerate(lines, start=1):
        if _H2.match(line) is None:
            continue
        if start is not None:
            exempt.update(range(start, line_no))
            start = None
        if _ZERO_VOLUME.match(line):
            start = line_no
    if start is not None:
        exempt.update(range(start, len(lines) + 1))
    return exempt


def status_entries(text: str, prefix: str) -> list[StatusEntry]:
    lines = text.splitlines()
    entries: list[StatusEntry] = []
    index = 0
    while index < len(lines):
        match = _STATUS_ENTRY.match(lines[index])
        if match is None or match.group(1) != prefix:
            index += 1
            continue
        block = [lines[index]]
        start = index + 1
        index += 1
        while index < len(lines) and lines[index].startswith("  "):
            block.append(lines[index])
            index += 1
        entries.append(
            StatusEntry(
                prefix=match.group(1),
                number=match.group(2),
                title=match.group(3),
                status=match.group(4).split("；", 1)[0].strip(),
                acceptance=_acceptance("\n".join(block)),
                line=start,
            )
        )
    return entries


def _acceptance(block: str) -> str:
    marker = block.find("验收：")
    if marker < 0:
        return ""
    rest = block[marker + len("验收：") :]
    for stop in ("；", "备注："):
        position = rest.find(stop)
        if position >= 0:
            rest = rest[:position]
    return rest.strip()


def id_refs(text: str) -> list[tuple[str, int]]:
    refs: list[tuple[str, int]] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        for match in _ID_REF.finditer(line):
            refs.append((match.group(1) + match.group(2), line_no))
    return refs


def backticked_tokens(text: str) -> list[tuple[str, int]]:
    tokens: list[tuple[str, int]] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        for match in _BACKTICK.finditer(line):
            tokens.append((match.group(1), line_no))
    return tokens


def is_path_token(token: str) -> bool:
    if token.endswith("/"):
        return True
    if any(token.endswith(suffix) for suffix in PATH_SUFFIXES):
        return True
    _, separator, tail = token.rpartition("/")
    return bool(separator) and "." in tail


def missing_required_docs(root: Path) -> list[Problem]:
    return [
        Problem(name, 0, "缺少必需文档")
        for name in REQUIRED_DOCS
        if not (root / name).is_file()
    ]


def _read(root: Path, name: str) -> str:
    return (root / name).read_text(encoding="utf-8")


def _check_toc(root: Path, docs: Sequence[str]) -> list[Problem]:
    problems: list[Problem] = []
    for name in docs:
        if name not in _TOC_DOCS:
            continue
        text = _read(root, name)
        toc = _toc_rows(text)
        titles = _h2_rows(text)
        if [item[0] for item in toc] == [item[0] for item in titles]:
            continue
        for index in range(max(len(toc), len(titles))):
            in_toc, toc_line = toc[index] if index < len(toc) else ("（缺失）", 0)
            in_body, body_line = titles[index] if index < len(titles) else ("（缺失）", 0)
            if in_toc == in_body:
                continue
            problems.append(
                Problem(
                    name,
                    body_line or toc_line,
                    f"目录与二级标题不一致：第 {index + 1} 项，目录为「{in_toc}」，标题为「{in_body}」",
                )
            )
            break
    return problems


def _check_duplicate_numbers(root: Path, docs: Sequence[str]) -> list[Problem]:
    problems: list[Problem] = []
    for name in docs:
        seen: set[str] = set()
        for heading in headings(_read(root, name)):
            if not heading.number:
                continue
            if heading.number in seen:
                problems.append(Problem(name, heading.line, f"节号重复：{heading.number}"))
            else:
                seen.add(heading.number)
    return problems


def _numbers_with_lines(items: Sequence[Heading]) -> dict[str, int]:
    result: dict[str, int] = {}
    for item in items:
        if item.number and item.number not in result:
            result[item.number] = item.line
    return result


def _check_id_refs(root: Path, docs: Sequence[str], visual: bool) -> list[Problem]:
    known: dict[str, dict[str, int]] = {}
    for prefix, name in (("R", _REQUIREMENTS), ("V", _VISUAL_DESIGN)):
        if name in docs:
            known[prefix] = _numbers_with_lines(headings(_read(root, name)))
    # 变更台账的条目 ID 归检查 8 管（「删除」类型允许 ID 已不存在），这里不扫
    targets = [name for name in docs if name != _REQUIREMENTS_MODIFIED]
    targets.extend(name for name in ROOT_DOCS if (root / name).is_file())
    problems: list[Problem] = []
    for name in targets:
        text = _read(root, name)
        exempt = exempt_lines(text)
        for ref, line in id_refs(text):
            prefix, number = ref[0], ref[1:]
            if line in exempt or (prefix == "V" and not visual):
                continue
            # 需求文档缺失时由 missing_required_docs 报错；视觉层缺失时 V 引用一律报错
            if prefix == "R" and "R" not in known:
                continue
            if number in known.get(prefix, {}):
                continue
            authority = _REQUIREMENTS if prefix == "R" else _VISUAL_DESIGN
            problems.append(Problem(name, line, f"引用不可解析：{ref}（{authority} 中没有对应节）"))
    return problems


def _ledger_pairs(docs: Sequence[str]) -> list[tuple[str, str, str]]:
    candidates = (
        (_REQUIREMENTS, _REQUIREMENTS_STATUS, "R"),
        (_VISUAL_DESIGN, _VISUAL_DESIGN_STATUS, "V"),
    )
    return [pair for pair in candidates if pair[0] in docs and pair[1] in docs]


def _check_leaf_status(root: Path, pairs: Sequence[tuple[str, str, str]]) -> list[Problem]:
    problems: list[Problem] = []
    for authority, ledger, prefix in pairs:
        items = headings(_read(root, authority))
        lines = _numbers_with_lines(items)
        covered = {entry.number for entry in status_entries(_read(root, ledger), prefix)}
        for number in sorted(leaf_numbers(items, ("0.",)) - covered):
            problems.append(
                Problem(authority, lines[number], f"叶子节缺少状态条目：{prefix}{number}（应记入 {ledger}）")
            )
    return problems


def _check_status_ids(root: Path, pairs: Sequence[tuple[str, str, str]]) -> list[Problem]:
    problems: list[Problem] = []
    for authority, ledger, prefix in pairs:
        numbers = _numbers_with_lines(headings(_read(root, authority)))
        for entry in status_entries(_read(root, ledger), prefix):
            if entry.number not in numbers:
                problems.append(
                    Problem(ledger, entry.line, f"台账 ID 在 {authority} 中不存在：{prefix}{entry.number}")
                )
    return problems


def _check_status_values(root: Path, pairs: Sequence[tuple[str, str, str]]) -> list[Problem]:
    problems: list[Problem] = []
    for _, ledger, prefix in pairs:
        for entry in status_entries(_read(root, ledger), prefix):
            if entry.status not in STATUS_VALUES:
                problems.append(
                    Problem(
                        ledger,
                        entry.line,
                        f"状态取值非法：{entry.status}（允许：{'、'.join(STATUS_VALUES)}）",
                    )
                )
    return problems


def _check_manual_acceptance(root: Path, pairs: Sequence[tuple[str, str, str]]) -> list[Problem]:
    problems: list[Problem] = []
    for _, ledger, prefix in pairs:
        for entry in status_entries(_read(root, ledger), prefix):
            if "手工" in entry.acceptance and "用户确认" not in entry.acceptance:
                problems.append(
                    Problem(ledger, entry.line, f"验收含「手工」但缺少「用户确认」：{prefix}{entry.number}")
                )
    return problems


def check(root: Path, sources: Sequence[str] = (), extra: Sequence[str] = (), visual: bool = True) -> list[Problem]:
    docs = [name for name in MANAGED_DOCS if (root / name).is_file()]
    if not visual:
        docs = [name for name in docs if not name.startswith("docs/visual-design")]
    problems = _check_toc(root, docs)
    problems.extend(_check_duplicate_numbers(root, docs))
    problems.extend(_check_id_refs(root, docs, visual))
    pairs = _ledger_pairs(docs)
    problems.extend(_check_leaf_status(root, pairs))
    problems.extend(_check_status_ids(root, pairs))
    problems.extend(_check_status_values(root, pairs))
    problems.extend(_check_manual_acceptance(root, pairs))
    return problems


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="检查需求文档体系（只读）")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="项目根目录；默认取脚本所在目录的上一级（脚本位于 <root>/tools/ 时即项目根）",
    )
    parser.add_argument("--sources", default="", help="逗号分隔的源码后缀；默认空 = 不扫源码")
    parser.add_argument("--extra", action="append", default=[], help="追加扫描的路径，可重复")
    parser.add_argument("--no-visual", dest="visual", action="store_false", help="项目没有 UI，跳过视觉设计层")
    args = parser.parse_args(argv)

    sources = tuple(suffix.strip() for suffix in args.sources.split(",") if suffix.strip())
    problems = missing_required_docs(args.root) + check(
        args.root, sources=sources, extra=tuple(args.extra), visual=args.visual
    )
    if not problems:
        print("OK: 文档检查通过")
        return 0
    for problem in problems:
        print(f"{problem.path}: {problem.line}: {problem.message}")
    return 1


if __name__ == "__main__":
    sys.exit(main())

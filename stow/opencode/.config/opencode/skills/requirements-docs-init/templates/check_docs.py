"""需求文档体系检查脚本：只读、只用标准库、不 import 项目代码。

用法：uv run tools/check_docs.py [--root PATH] [--sources SUFFIXES] [--extra PATH] [--no-visual]
"""

from __future__ import annotations

import argparse
import os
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
MODIFIED_TYPES: tuple[str, ...] = ("修改", "删除")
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
# README.md 不参与路径检查：它不是权威文件，措辞里的路径常指向项目外
_PATH_DOCS: tuple[str, ...] = ("AGENTS.md", "CLAUDE.md")
_PLACEHOLDER_CHARS = "<>{}$*?=~"
_REQUIREMENTS = "docs/requirements.md"
_REQUIREMENTS_STATUS = "docs/requirements-status.md"
_REQUIREMENTS_MODIFIED = "docs/requirements-modified.md"
_VISUAL_DESIGN = "docs/visual-design.md"
_VISUAL_DESIGN_STATUS = "docs/visual-design-status.md"

_HEADING = re.compile(r"^(#{2,4})\s+(.+)$")
_NUMBERED_TITLE = re.compile(r"^([0-9]+(?:\.[0-9]+)*)\.?\s+(.*)$")
_H2 = re.compile(r"^##\s+(.+)$")
_TOC_HEADING = re.compile(r"^##\s+目录$")
_TOC_ENTRY = re.compile(r"^([ \t]*)[-*+][ \t]+\[(.+?)\]\(#([^)]+)\)[ \t]*$")
# 目录区块里「像条目但没被识别」的行：带列表符号且紧跟方括号链接，或含 `](#`。
# 说明性列表（`- 说明：…`）与普通散文不参与，避免误报。
_TOC_ENTRY_LIKE = re.compile(r"^[ \t]*[-*+][ \t]+\[|\]\(#")
_ZERO_VOLUME = re.compile(r"^##\s+0\.")
_STATUS_ENTRY = re.compile(r"^- \*\*(R|V)([0-9]+(?:\.[0-9]+)*)\s+(.*?)\*\*\s*——\s*(.+)$")
_MODIFIED_ENTRY = re.compile(r"^###\s+R([0-9]+(?:\.[0-9]+)*)(?:\s|$)")
_ID_REF = re.compile(r"(?<![A-Za-z])(R|V)([0-9]+(?:\.[0-9]+)*)")
_BACKTICK = re.compile(r"`([^`]+)`")
_PATH_LINE_SUFFIX = re.compile(r"(?::[0-9]+(?:-[0-9]+)?|#L[0-9]+(?:-L?[0-9]+)?)$")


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


@dataclass(frozen=True)
class Ledger:
    authority: str  # 权威文档（节号即 ID）
    ledger: str  # 状态台账
    prefix: str  # "R" | "V"
    items: Sequence[Heading]
    entries: Sequence[StatusEntry]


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


def _toc_scan(text: str) -> tuple[list[tuple[str, int, int]], list[tuple[str, int]]]:
    """返回 (已识别的目录条目, 像条目但无法识别的行)。

    条目是 (文字, 行号, 缩进宽度)；无法识别的行是 (文字, 行号)。
    """
    lines = text.splitlines()
    rows: list[tuple[str, int, int]] = []
    unrecognized: list[tuple[str, int]] = []
    for index, line in enumerate(lines):
        if _TOC_HEADING.match(line) is None:
            continue
        for line_no, candidate in enumerate(lines[index + 1 :], start=index + 2):
            if _H2.match(candidate):
                break
            entry = _TOC_ENTRY.match(candidate)
            if entry is not None:
                rows.append((entry.group(2), line_no, len(entry.group(1).expandtabs(4))))
            elif candidate.strip() and _TOC_ENTRY_LIKE.search(candidate):
                unrecognized.append((candidate.strip(), line_no))
    return rows, unrecognized


def _toc_rows(text: str) -> list[tuple[str, int]]:
    return [(title, line_no) for title, line_no, _indent in _toc_scan(text)[0]]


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
    # `## 0.` 说明卷里的示例行不参与任何台账检查，与引用 / 路径检查的豁免口径一致
    exempt = exempt_lines(text)
    entries: list[StatusEntry] = []
    index = 0
    while index < len(lines):
        match = _STATUS_ENTRY.match(lines[index])
        if match is None or match.group(1) != prefix or index + 1 in exempt:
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
    # 全角优先；全角缺失时才退回半角，否则半角写法会解析成空验收、绕过「手工验收必须带用户确认」。
    # 不取「先出现者」：标题或实现字段里先出现的半角「验收:」会顶替真正的验收字段。
    marker = "验收：" if "验收：" in block else "验收:"
    start = block.find(marker)
    if start < 0:
        return ""
    rest = block[start + len(marker) :]
    for stop in ("；", "备注："):
        position = rest.find(stop)
        if position >= 0:
            rest = rest[:position]
    return rest.strip()


def id_refs(text: str) -> list[tuple[str, int]]:
    return [(ref, line) for ref, line, _ in _id_refs_with_columns(text)]


def _id_refs_with_columns(text: str) -> list[tuple[str, int, int]]:
    refs: list[tuple[str, int, int]] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        for match in _ID_REF.finditer(line):
            refs.append((match.group(1) + match.group(2), line_no, match.start()))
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


def _path_token_spans(text: str) -> dict[int, list[tuple[int, int]]]:
    spans: dict[int, list[tuple[int, int]]] = {}
    for line_no, line in enumerate(text.splitlines(), start=1):
        found = [(match.start(), match.end()) for match in _BACKTICK.finditer(line) if is_path_token(match.group(1))]
        if found:
            spans[line_no] = found
    return spans


def missing_required_docs(root: Path) -> list[Problem]:
    return [
        Problem(name, 0, "缺少必需文档")
        for name in REQUIRED_DOCS
        if not (root / name).is_file()
    ]


def _read(root: Path, name: str) -> str | None:
    # utf-8-sig：行首 BOM 不应让第一行的标题被漏读。
    # 读不了（权限 / 非 UTF-8）时返回 None：不可读文件由 _unreadable_problem 统一报一条，
    # 依赖它的检查把该文件当作不存在，绝不用 errors="replace" 制造假问题。
    return _read_optional(root / name)


def _read_optional(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None


def _unreadable_problem(root: Path, name: str) -> Problem | None:
    try:
        (root / name).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        return Problem(name, 0, f"文件无法读取：{type(error).__name__}（{error}）")
    return None


def _relative(root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _check_toc(root: Path, docs: Sequence[str]) -> list[Problem]:
    problems: list[Problem] = []
    for name in docs:
        if name not in _TOC_DOCS:
            continue
        text = _read(root, name)
        if text is None:
            continue
        toc, unrecognized = _toc_scan(text)
        titles = _h2_rows(text)
        for raw, line_no in unrecognized:
            problems.append(
                Problem(
                    name,
                    line_no,
                    f"目录条目无法识别：「{raw}」（应为 `- [<二级标题原文>](#<非空锚点>)`，其后不能再有文字）",
                )
            )
        if unrecognized:
            # 已经有无法识别的行，不再叠加派生的「不一致」噪声
            continue
        # 比目录第一项缩进更深的条目是子条目，只与 H2 比对顶级条目
        base_indent = min((indent for _title, _line, indent in toc), default=0)
        top_level = [(title, line_no) for title, line_no, indent in toc if indent <= base_indent]
        if [title for title, _line_no in top_level] == [item[0] for item in titles]:
            continue
        for index in range(max(len(top_level), len(titles))):
            in_toc, toc_line = top_level[index] if index < len(top_level) else ("（缺失）", 0)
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
        text = _read(root, name)
        if text is None:
            continue
        seen: set[str] = set()
        for heading in headings(text):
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


def _suffixes(sources: Sequence[str]) -> tuple[str, ...]:
    return tuple(suffix if suffix.startswith(".") else f".{suffix}" for suffix in sources if suffix)


def _walk_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(name for name in dirnames if name not in SKIP_DIRS and not name.startswith("."))
        files.extend(Path(dirpath) / name for name in sorted(filenames))
    return files


def _source_files(root: Path, suffixes: Sequence[str]) -> list[Path]:
    if not suffixes:
        return []
    return [path for path in _walk_files(root) if path.name.endswith(tuple(suffixes))]


def _extra_files(root: Path, extra: Sequence[str]) -> list[Path]:
    files: list[Path] = []
    for name in extra:
        path = root / name
        if path.is_dir():
            files.extend(sorted(_walk_files(path)))
        elif path.is_file():
            files.append(path)
    return files


def _reference_texts(
    root: Path, docs: Sequence[str], suffixes: Sequence[str], extra: Sequence[Path]
) -> list[tuple[str, str]]:
    texts: dict[str, str] = {}
    for name in docs:
        if name != _REQUIREMENTS_MODIFIED:
            text = _read(root, name)
            if text is not None:
                texts[name] = text
    for name in ROOT_DOCS:
        if (root / name).is_file():
            text = _read(root, name)
            if text is not None:
                texts[name] = text
    for path in (*_source_files(root, suffixes), *extra):
        name = _relative(root, path)
        # 变更台账的条目 ID 归检查 8 管（「删除」类型允许 ID 已不存在），这里不扫
        if name in texts or name == _REQUIREMENTS_MODIFIED:
            continue
        text = _read_optional(path)
        if text is not None:
            texts[name] = text
    return list(texts.items())


def _check_id_refs(
    root: Path, docs: Sequence[str], suffixes: Sequence[str], extra: Sequence[Path], visual: bool
) -> list[Problem]:
    known: dict[str, dict[str, int]] = {}
    for prefix, name in (("R", _REQUIREMENTS), ("V", _VISUAL_DESIGN)):
        text = _read(root, name) if name in docs else None
        if text is not None:
            known[prefix] = _numbers_with_lines(headings(text))
    problems: list[Problem] = []
    for name, text in _reference_texts(root, docs, suffixes, extra):
        exempt = exempt_lines(text)
        spans = _path_token_spans(text)
        for ref, line, column in _id_refs_with_columns(text):
            prefix, number = ref[0], ref[1:]
            if line in exempt or (prefix == "V" and not visual):
                continue
            if any(start <= column < end for start, end in spans.get(line, ())):
                continue
            # 需求文档缺失时由 missing_required_docs 报错；视觉层缺失时 V 引用一律报错
            if prefix == "R" and "R" not in known:
                continue
            if number in known.get(prefix, {}):
                continue
            authority = _REQUIREMENTS if prefix == "R" else _VISUAL_DESIGN
            problems.append(Problem(name, line, f"引用不可解析：{ref}（{authority} 中没有对应节）"))
    return problems


def _ledgers(root: Path, docs: Sequence[str]) -> list[Ledger]:
    ledgers: list[Ledger] = []
    for authority, ledger, prefix in (
        (_REQUIREMENTS, _REQUIREMENTS_STATUS, "R"),
        (_VISUAL_DESIGN, _VISUAL_DESIGN_STATUS, "V"),
    ):
        if authority not in docs or ledger not in docs:
            continue
        authority_text = _read(root, authority)
        ledger_text = _read(root, ledger)
        if authority_text is None or ledger_text is None:
            continue
        ledgers.append(
            Ledger(authority, ledger, prefix, headings(authority_text), status_entries(ledger_text, prefix))
        )
    return ledgers


def _check_leaf_status(ledgers: Sequence[Ledger]) -> list[Problem]:
    problems: list[Problem] = []
    for item in ledgers:
        lines = _numbers_with_lines(item.items)
        covered = {entry.number for entry in item.entries}
        for number in sorted(leaf_numbers(item.items, ("0.",)) - covered):
            problems.append(
                Problem(
                    item.authority,
                    lines[number],
                    f"叶子节缺少状态条目：{item.prefix}{number}（应记入 {item.ledger}）",
                )
            )
    return problems


def _check_status_ids(ledgers: Sequence[Ledger]) -> list[Problem]:
    problems: list[Problem] = []
    for item in ledgers:
        numbers = _numbers_with_lines(item.items)
        for entry in item.entries:
            if entry.number not in numbers:
                problems.append(
                    Problem(item.ledger, entry.line, f"台账 ID 在 {item.authority} 中不存在：{item.prefix}{entry.number}")
                )
    return problems


def _check_status_values(ledgers: Sequence[Ledger]) -> list[Problem]:
    problems: list[Problem] = []
    for item in ledgers:
        for entry in item.entries:
            if entry.status not in STATUS_VALUES:
                problems.append(
                    Problem(
                        item.ledger,
                        entry.line,
                        f"状态取值非法：{entry.status}（允许：{'、'.join(STATUS_VALUES)}）",
                    )
                )
    return problems


def _check_manual_acceptance(ledgers: Sequence[Ledger]) -> list[Problem]:
    problems: list[Problem] = []
    for item in ledgers:
        for entry in item.entries:
            if "手工" in entry.acceptance and "用户确认" not in entry.acceptance:
                problems.append(
                    Problem(item.ledger, entry.line, f"验收含「手工」但缺少「用户确认」：{item.prefix}{entry.number}")
                )
    return problems


def _modified_entries(text: str) -> list[tuple[str, int, str]]:
    """返回 (条目 ID, 条目标题行号, 条目块全文)。`## 0.` 说明卷里的示例条目不参与。"""
    lines = text.splitlines()
    exempt = exempt_lines(text)
    entries: list[tuple[str, int, str]] = []
    for index, line in enumerate(lines):
        match = _MODIFIED_ENTRY.match(line)
        if match is None or index + 1 in exempt:
            continue
        block = [line]
        for candidate in lines[index + 1 :]:
            if _HEADING.match(candidate) is not None:
                break
            block.append(candidate)
        entries.append((f"R{match.group(1)}", index + 1, "\n".join(block)))
    return entries


def _modified_field(block: str, field: str) -> str | None:
    match = re.search(rf"\*\*{re.escape(field)}[^*]*\*\*\s*：(.*)", block)
    return None if match is None else match.group(1).strip()


def _check_modified(root: Path, docs: Sequence[str]) -> list[Problem]:
    if _REQUIREMENTS_MODIFIED not in docs:
        return []
    modified_text = _read(root, _REQUIREMENTS_MODIFIED)
    if modified_text is None:
        return []
    # 权威文档缺失时由 missing_required_docs 报错；这里只跳过 ID 存在性，字段与类型照常校验
    authority_text = _read(root, _REQUIREMENTS) if _REQUIREMENTS in docs else None
    numbers = _numbers_with_lines(headings(authority_text)) if authority_text is not None else {}
    problems: list[Problem] = []
    for entry_id, line, block in _modified_entries(modified_text):
        for field in MODIFIED_FIELDS:
            if _modified_field(block, field) is None:
                problems.append(
                    Problem(_REQUIREMENTS_MODIFIED, line, f"变更台账条目缺少字段：{field}（{entry_id}）")
                )
        kind = _modified_field(block, "类型")
        if kind is None:
            continue
        if kind not in MODIFIED_TYPES:
            problems.append(
                Problem(
                    _REQUIREMENTS_MODIFIED,
                    line,
                    f"变更台账条目类型非法：{kind}（{entry_id}；允许：{'、'.join(MODIFIED_TYPES)}）",
                )
            )
        elif kind == "修改" and authority_text is not None and entry_id[1:] not in numbers:
            problems.append(
                Problem(
                    _REQUIREMENTS_MODIFIED,
                    line,
                    f"变更台账条目 ID 在 {_REQUIREMENTS} 中不存在：{entry_id}（类型为修改）",
                )
            )
    return problems


def _checked_path_token(token: str) -> str | None:
    """返回要校验存在性的路径（去掉行号 / GitHub 锚点后缀）；不该校验时返回 None。"""
    if "/" not in token or not is_path_token(token):
        return None
    if "://" in token:
        return None
    match = _PATH_LINE_SUFFIX.search(token)
    path = token[: match.start()] if match is not None else token
    if "/" not in path or not is_path_token(path):
        return None
    if any(char.isspace() or char in _PLACEHOLDER_CHARS for char in path):
        return None
    return path


def _check_paths(root: Path, docs: Sequence[str], extra: Sequence[Path]) -> list[Problem]:
    # 变更台账记录尚未落地的改动，「待处理实现位置」本来可能还不存在，故不参与本检查
    texts: dict[str, str] = {}
    for name in docs:
        if name == _REQUIREMENTS_MODIFIED:
            continue
        text = _read(root, name)
        if text is not None:
            texts[name] = text
    for name in _PATH_DOCS:
        if (root / name).is_file():
            text = _read(root, name)
            if text is not None:
                texts[name] = text
    for path in extra:
        name = _relative(root, path)
        if name not in texts and name != _REQUIREMENTS_MODIFIED:
            text = _read_optional(path)
            if text is not None:
                texts[name] = text
    problems: list[Problem] = []
    for name, text in texts.items():
        exempt = exempt_lines(text)
        for token, line in backticked_tokens(text):
            path = _checked_path_token(token)
            if line in exempt or path is None:
                continue
            if token in OPTIONAL_DOCS or token in ALLOWLIST or path in OPTIONAL_DOCS or path in ALLOWLIST:
                continue
            candidates = (root / path, *(root / extra_root / path for extra_root in EXTRA_ROOTS))
            if any(candidate.exists() for candidate in candidates):
                continue
            problems.append(Problem(name, line, f"反引号路径不存在：{path}"))
    return problems


def _check_visual_pair(root: Path, visual: bool) -> list[Problem]:
    if not visual:
        return []
    design = (root / _VISUAL_DESIGN).is_file()
    status = (root / _VISUAL_DESIGN_STATUS).is_file()
    if design == status:
        return []
    missing = _VISUAL_DESIGN_STATUS if design else _VISUAL_DESIGN
    return [Problem(missing, 0, f"视觉层文件必须成对出现：缺少 {missing}")]


def _check_requirements_not_empty(root: Path, docs: Sequence[str]) -> list[Problem]:
    text = _read(root, _REQUIREMENTS) if _REQUIREMENTS in docs else None
    if text is None:
        return []
    if leaf_numbers(headings(text), ("0.",)):
        return []
    return [Problem(_REQUIREMENTS, 0, "需求文档不得为空：至少要有一个非 0. 卷的叶子节")]


def check(root: Path, sources: Sequence[str] = (), extra: Sequence[str] = (), visual: bool = True) -> list[Problem]:
    present = [name for name in MANAGED_DOCS if (root / name).is_file()]
    if not visual:
        present = [name for name in present if not name.startswith("docs/visual-design")]
    # 扫描范围内读不了的文件各报一条，其余检查把它当作不存在
    problems: list[Problem] = []
    unreadable: set[str] = set()
    for name in (*present, *(name for name in ROOT_DOCS if (root / name).is_file())):
        problem = _unreadable_problem(root, name)
        if problem is not None:
            unreadable.add(name)
            problems.append(problem)
    docs = [name for name in present if name not in unreadable]
    suffixes = _suffixes(sources)
    extra_files = _extra_files(root, extra)
    problems.extend(_check_toc(root, docs))
    problems.extend(_check_duplicate_numbers(root, docs))
    problems.extend(_check_id_refs(root, docs, suffixes, extra_files, visual))
    ledgers = _ledgers(root, docs)
    problems.extend(_check_leaf_status(ledgers))
    problems.extend(_check_status_ids(ledgers))
    problems.extend(_check_status_values(ledgers))
    problems.extend(_check_manual_acceptance(ledgers))
    problems.extend(_check_modified(root, docs))
    problems.extend(_check_paths(root, docs, extra_files))
    problems.extend(_check_visual_pair(root, visual))
    problems.extend(_check_requirements_not_empty(root, docs))
    return problems


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="检查需求文档体系（只读）")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="项目根目录；默认取脚本所在目录的上一级（脚本位于 <root>/tools/ 时即项目根）",
    )
    parser.add_argument("--sources", default="", help="逗号分隔的源码后缀（可省略前导点）；默认空 = 不扫源码")
    parser.add_argument("--extra", action="append", default=[], help="追加扫描的路径（相对 --root），可重复")
    parser.add_argument("--no-visual", dest="visual", action="store_false", help="项目没有 UI，跳过视觉设计层")
    args = parser.parse_args(argv)

    if not args.root.is_dir():
        print(f"错误：--root 路径不存在或不是目录：{args.root}", file=sys.stderr)
        return 2
    for name in args.extra:
        if not (args.root / name).exists():
            print(f"错误：--extra 路径不存在：{name}", file=sys.stderr)
            return 2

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

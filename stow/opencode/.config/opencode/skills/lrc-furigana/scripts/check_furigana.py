#!/usr/bin/env python3
"""校验 .lrc 振假名格式，并可选地与原始目录对比，确认没有误改正文。

用法：
  uv run python scripts/check_furigana.py DIR
  uv run python scripts/check_furigana.py DIR --original /path/to/backup
  uv run python scripts/check_furigana.py DIR --original backup --recursive --header-lines 5
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

KANJI = r"\u3005\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
FURI_RE = re.compile(f"([{KANJI}]+)[（(]([\\u3041-\\u3096\\u309d-\\u309e\\u30fc]+)[)）]")
TS_RE = re.compile(r"^\[(\d+:\d+(?:[.:]\d+)?)\](.*)$")
DUP_RE = re.compile(r"([\u3041-\u3096]+)\)\1[)）]")


def detect_header_lines(lines: list[str]) -> int:
    """自动识别顶部信息区：找到最后一条作词/作曲/歌手行。"""
    last = -1
    for idx, line in enumerate(lines[:10]):
        m = TS_RE.match(line)
        text = m.group(2) if m else line
        if re.match(r"^(作词|作詞|作曲|歌手)[：:]", text.strip()):
            last = idx
    return last + 1 if last >= 0 else 0


def groups_of(lines: list[str]):
    groups = []
    current = []
    for idx, line in enumerate(lines):
        m = TS_RE.match(line)
        if not m:
            if current:
                groups.append(current)
                current = []
            continue
        ts, text = m.group(1), m.group(2)
        if current and current[0][1] != ts:
            groups.append(current)
            current = []
        current.append((idx, ts, text))
    if current:
        groups.append(current)
    return groups


def check_file(path: Path, original: Path | None, header_lines):
    problems = []
    lines = path.read_text(encoding="utf-8").splitlines()

    for lineno, line in enumerate(lines, 1):
        m = TS_RE.match(line)
        text = m.group(2) if m else line
        if text.count("(") != text.count(")") or text.count("（") != text.count("）"):
            problems.append((path, lineno, "括号不配对", text))
        if DUP_RE.search(text):
            problems.append((path, lineno, "疑似重复注音", text))

    if original is None:
        return problems

    if not original.exists():
        problems.append((original, 0, "原始文件不存在", str(original)))
        return problems

    old_lines = original.read_text(encoding="utf-8").splitlines()
    header_count = (
        detect_header_lines(old_lines) if str(header_lines).lower() == "auto" else int(header_lines)
    )
    if len(old_lines) != len(lines):
        problems.append((path, 0, "行数变化", f"{len(old_lines)} -> {len(lines)}"))
        return problems

    for lineno, (old, new) in enumerate(zip(old_lines, lines), 1):
        om = TS_RE.match(old)
        nm = TS_RE.match(new)
        if bool(om) != bool(nm):
            problems.append((path, lineno, "时间戳行结构变化", new))
            continue
        if not om:
            if old != new:
                problems.append((path, lineno, "非时间戳行被修改", new))
            continue
        if nm is None:
            problems.append((path, lineno, "时间戳行结构变化", new))
            continue
        if om.group(1) != nm.group(1):
            problems.append((path, lineno, "时间戳变化", f"{om.group(1)} -> {nm.group(1)}"))
        if FURI_RE.sub(r"\1", om.group(2)) != FURI_RE.sub(r"\1", nm.group(2)):
            problems.append((path, lineno, "去掉注音后的正文变化", nm.group(2)))

    # 同一时间戳的第二行起通常是翻译，不应被修改；顶部信息行同理。
    for group in groups_of(old_lines):
        for pos, (idx, _ts, _text) in enumerate(group):
            if pos >= 1 and lines[idx] != old_lines[idx]:
                problems.append((path, idx + 1, "翻译/附加行被修改", lines[idx]))
    for idx in range(1, min(header_count, len(old_lines))):
        if lines[idx] != old_lines[idx]:
            problems.append((path, idx + 1, "顶部信息行被修改", lines[idx]))

    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description="校验 .lrc 振假名格式")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--original", type=Path, help="原始/备份目录，用于对比正文是否被误改")
    parser.add_argument("--recursive", action="store_true")
    parser.add_argument(
        "--header-lines",
        default="auto",
        help="顶部信息行数；默认 auto（查找作词/作曲/歌手），也可指定整数",
    )
    args = parser.parse_args()

    pattern = "**/*.lrc" if args.recursive else "*.lrc"
    files = sorted(args.directory.glob(pattern))
    if not files:
        print("没有找到 .lrc 文件", file=sys.stderr)
        return 1

    all_problems = []
    for path in files:
        original = None
        if args.original:
            original = args.original / path.relative_to(args.directory)
        all_problems.extend(check_file(path, original, args.header_lines))

    if all_problems:
        for path, lineno, kind, detail in all_problems:
            location = f"{path}:{lineno}" if lineno else str(path)
            print(f"FAIL {location} [{kind}] {detail}")
        print(f"\n共 {len(all_problems)} 个问题")
        return 1

    print(f"OK: {len(files)} 个文件通过校验")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

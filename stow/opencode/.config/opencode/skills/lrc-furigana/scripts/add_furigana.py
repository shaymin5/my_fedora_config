#!/usr/bin/env python3
"""给 .lrc 日文歌词中的汉字串加括号振假名。

设计目标：
- 只处理日文歌词正文（可选标题），不碰中文翻译、时间戳和顶部信息行。
- 每段连续汉字串后插入半角括号读音，送假名留在外面：
    遠(とお)い国(くに)の客(きゃく)
- 保留已有振假名；同文件内相同词形沿用已有读音。
- 默认 dry-run；--write 时自动备份原文件。
- 幂等：重复运行不会叠加注音。

用法：
  uv run --with sudachipy --with sudachidict_core python scripts/add_furigana.py DIR
  uv run --with sudachipy --with sudachidict_core python scripts/add_furigana.py DIR --write

覆盖读音（用于歌词语境下 Sudachi 读错的词）：
  --overrides overrides.json

  {
    "readings": {"私": "わたし", "故郷": "ふるさと"},
    "replacements": [["人間(にんげん)好(す)き", "人間(にんげん)好(ず)き"]]
  }
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from sudachipy import dictionary, tokenizer  # pyright: ignore[reportMissingImports]

KANJI = r"\u3005\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
KANJI_RE = re.compile(f"[{KANJI}]+")
KANA_RE = re.compile(r"[\u3041-\u3096\u309d-\u309e\u30fc]")
FURI_RE = re.compile(f"([{KANJI}]+)[（(]([\u3041-\u3096\u309d-\u309e\u30fc]+)[)）]")
TS_RE = re.compile(r"^\[(\d+:\d+(?:[.:]\d+)?)\](.*)$")

TOKENIZER = dictionary.Dictionary(dict="core").tokenizer(tokenizer.Tokenizer.SplitMode.C)

# 歌词里常见、但 Sudachi 在孤立语境下容易选错的读音。
# 这些不是“绝对真理”，只是省去大量重复修改的起点；审读时仍应核对。
DEFAULT_READINGS = {
    "私": "わたし",
    "明日": "あした",
    "昨夜": "ゆうべ",
    "故郷": "ふるさと",
    "身体": "からだ",
    "文": "ふみ",
    "綾": "あや",
    "上手": "じょうず",
    "傍": "そば",
    "鏡": "かがみ",
    "街": "まち",
    "風": "かぜ",
    "肘": "ひじ",
    "愛": "あい",
    "南風": "みなみかぜ",
}

# 分词结果跨了多个 token、但实际是一个词的情况：在注音完成后统一改写。
DEFAULT_REPLACEMENTS = [
    ("奴(やつ)等(とう)", "奴等(やつら)"),
    ("一(いち)期(き)一会(いちえ)", "一期一会(いちごいちえ)"),
    ("十(じゅう)年(ねん)", "十年(じゅうねん)"),
    ("二(に)度(ど)と", "二度(にど)と"),
    ("行方知(ゆくえし)れず", "行方(ゆくえ)知(し)れず"),
    ("価値(かち)千(せん)両(りょう)", "価値千両(あたいせんりょう)"),
    ("人間(にんげん)好(す)き", "人間(にんげん)好(ず)き"),
    ("清(きよし)き", "清(きよ)き"),
    ("愛(まな)", "愛(あい)"),
    ("何(なん)か", "何(なに)か"),
    ("何(なん)も", "何(なに)も"),
    ("何(なん)に", "何(なに)に"),
    ("何(なん)を", "何(なに)を"),
    ("何(なん)が", "何(なに)が"),
    ("何(なん)は", "何(なに)は"),
    ("何(なん)ん", "何(な)ん"),
    ("何(なん)ン", "何(な)ン"),
]

# 这些词在歌词里读音容易因语境变化，报告里单独列出，方便人工核对。
REVIEW_WORDS = {
    "私",
    "明日",
    "昨夜",
    "故郷",
    "身体",
    "文",
    "綾",
    "上手",
    "傍",
    "鏡",
    "街",
    "風",
    "肘",
    "愛",
    "何",
    "南風",
    "生",
    "行",
    "来",
    "明",
    "年",
}


def katakana_to_hiragana(text: str) -> str:
    out = []
    for ch in text:
        code = ord(ch)
        if 0x30A1 <= code <= 0x30F6:
            out.append(chr(code - 0x60))
        elif code == 0x30FD:
            out.append("\u309D")
        elif code == 0x30FE:
            out.append("\u309E")
        else:
            out.append(ch)
    return "".join(out)


def valid_reading(reading: str) -> bool:
    return bool(reading) and all(KANA_RE.fullmatch(ch) for ch in reading)


def align_runs(surface: str, reading: str):
    """把 surface 的连续汉字串和 reading 对齐。

    返回 [(start, end, run_text, run_reading), ...]；无法对齐时返回 None。
    汉字的读音长度不固定，用回溯搜索；优先让靠前的汉字串吃掉更长的读音。
    """
    runs = list(KANJI_RE.finditer(surface))
    if not runs:
        return []
    run_starts = {m.start(): m for m in runs}

    memo: dict[tuple[int, int], tuple[tuple[int, int, str, str], ...] | None] = {}

    def rec(si: int, ri: int):
        if si == len(surface) and ri == len(reading):
            return ()
        if si >= len(surface) or ri >= len(reading):
            return None
        key = (si, ri)
        if key in memo:
            return memo[key]

        run = run_starts.get(si)
        if run is not None:
            max_take = len(reading) - ri
            for take in range(max_take, 0, -1):
                remainder = rec(run.end(), ri + take)
                if remainder is not None:
                    result = ((run.start(), run.end(), run.group(), reading[ri : ri + take]),) + remainder
                    memo[key] = result
                    return result
            memo[key] = None
            return None

        if surface[si] == reading[ri] or katakana_to_hiragana(surface[si]) == reading[ri]:
            result = rec(si + 1, ri + 1)
            memo[key] = result
            return result

        memo[key] = None
        return None

    return rec(0, 0)


@dataclass
class ExistingFurigana:
    stripped: str
    # absolute start (in stripped) -> (end, run_text, reading)
    protected: dict[int, tuple[int, str, str]] = field(default_factory=dict)
    entries: list[tuple[str, str]] = field(default_factory=list)


def strip_existing(text: str) -> ExistingFurigana:
    parts: list[str] = []
    protected: dict[int, tuple[int, str, str]] = {}
    entries: list[tuple[str, str]] = []
    pos = 0
    stripped_len = 0
    for m in FURI_RE.finditer(text):
        prefix = text[pos : m.start()]
        parts.append(prefix)
        stripped_len += len(prefix)
        run, reading = m.group(1), m.group(2)
        start = stripped_len
        parts.append(run)
        stripped_len += len(run)
        protected[start] = (start + len(run), run, reading)
        entries.append((run, reading))
        pos = m.end()
    parts.append(text[pos:])
    return ExistingFurigana("".join(parts), protected, entries)


def tokenize_with_offsets(stripped: str):
    """返回 [(surface, reading, abs_start), ...]；拼接结果必须与输入完全一致。"""
    result = []
    offset = 0
    for m in TOKENIZER.tokenize(stripped):
        surface = m.surface()
        if stripped[offset : offset + len(surface)] != surface:
            raise ValueError("分词结果与原文不一致")
        result.append((surface, m.reading_form() or "", offset))
        offset += len(surface)
    if offset != len(stripped):
        raise ValueError("分词结果长度与原文不一致")
    return result


def build_maps(japanese_lines: dict[str, list[str]]):
    """从已有注音收集 (词形, 汉字串) -> 读音，用于同文件内统一读音。"""
    per_file: dict[str, dict[tuple[str, str], Counter[str]]] = defaultdict(lambda: defaultdict(Counter))
    for file_name, lines in japanese_lines.items():
        for text in lines:
            stripped = strip_existing(text)
            if not stripped.protected:
                continue
            try:
                tokens = tokenize_with_offsets(stripped.stripped)
            except ValueError:
                continue
            for surface, _reading, abs_start in tokens:
                for start, (_end, run, reading) in stripped.protected.items():
                    if abs_start <= start < abs_start + len(surface):
                        per_file[file_name][(surface, run)][reading] += 1
    result = {}
    for file_name, mapping in per_file.items():
        chosen = {}
        for key, counter in mapping.items():
            reading, _count = counter.most_common(1)[0]
            chosen[key] = reading
        result[file_name] = chosen
    return result


PAREN_OPEN = "(（"
PAREN_CLOSE = ")）"


def parenthetical_mask(text: str) -> list[bool]:
    """标记括号区间（含括号本身），这些区间不参与注音。"""
    mask = [False] * len(text)
    i = 0
    while i < len(text):
        if text[i] in PAREN_OPEN:
            j = i + 1
            while j < len(text) and text[j] not in PAREN_CLOSE:
                j += 1
            if j < len(text):
                for k in range(i, j + 1):
                    mask[k] = True
                i = j + 1
                continue
        i += 1
    return mask


def text_regions(text: str, mask: list[bool]) -> list[tuple[int, int]]:
    regions: list[tuple[int, int]] = []
    start = None
    for i, masked in enumerate(mask):
        if not masked and start is None:
            start = i
        elif masked and start is not None:
            regions.append((start, i))
            start = None
    if start is not None:
        regions.append((start, len(text)))
    return regions


@dataclass
class Suspect:
    file: str
    line_no: int
    kind: str
    detail: str


@dataclass
class ReviewHit:
    file: str
    line_no: int
    word: str
    reading: str
    text: str


@dataclass
class Config:
    readings: dict[str, str]
    replacements: list[tuple[str, str]]
    per_file_maps: dict[str, dict[tuple[str, str], str]]
    suspects: list[Suspect]
    review_hits: list[ReviewHit]


def load_overrides(path: Path | None, use_defaults: bool):
    readings = dict(DEFAULT_READINGS) if use_defaults else {}
    replacements = list(DEFAULT_REPLACEMENTS) if use_defaults else []
    if path is None:
        return readings, replacements

    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("overrides 文件必须是 JSON 对象")

    for key, value in (data.get("readings") or {}).items():
        if not isinstance(key, str) or not isinstance(value, str):
            raise ValueError("readings 必须是字符串到字符串的映射")
        readings[key] = value
    for item in data.get("replacements") or []:
        if not (isinstance(item, list) and len(item) == 2 and all(isinstance(x, str) for x in item)):
            raise ValueError("replacements 必须是 [[旧文本, 新文本], ...]")
        replacements.append((item[0], item[1]))
    return readings, replacements


def annotate_line(
    text: str,
    file_name: str,
    line_no: int,
    cfg: Config,
):
    stripped_info = strip_existing(text)
    stripped = stripped_info.stripped
    if not KANJI_RE.search(stripped):
        return text

    mask = parenthetical_mask(stripped)
    regions = text_regions(stripped, mask)

    out_parts: list[str] = []
    pos = 0
    changed = False
    for region_start, region_end in regions:
        out_parts.append(stripped[pos:region_start])
        segment = stripped[region_start:region_end]
        try:
            tokens = tokenize_with_offsets(segment)
        except ValueError as exc:
            cfg.suspects.append(Suspect(file_name, line_no, "tokenize-failed", str(exc)))
            out_parts.append(segment)
            pos = region_end
            continue

        for surface, reading_kata, rel_start in tokens:
            abs_start = region_start + rel_start
            if not KANJI_RE.search(surface):
                out_parts.append(surface)
                continue

            runs = list(KANJI_RE.finditer(surface))
            override = cfg.readings.get(surface)
            if override is not None and len(runs) == 1:
                aligned = [(runs[0].start(), runs[0].end(), runs[0].group(), override)]
                reading = override
            else:
                reading = katakana_to_hiragana(reading_kata)
                if not valid_reading(reading) or KANJI_RE.search(reading):
                    cfg.suspects.append(
                        Suspect(file_name, line_no, "unknown-reading", f"{surface} [{reading_kata}]")
                    )
                    out_parts.append(surface)
                    continue
                aligned = align_runs(surface, reading)
                if not aligned:
                    cfg.suspects.append(
                        Suspect(file_name, line_no, "align-failed", f"{surface} [{reading}]")
                    )
                    out_parts.append(surface)
                    continue

            if not valid_reading(reading) or KANJI_RE.search(reading):
                cfg.suspects.append(
                    Suspect(file_name, line_no, "invalid-override", f"{surface} [{reading}]")
                )
                out_parts.append(surface)
                continue

            token_parts: list[str] = []
            token_pos = 0
            for run_start, run_end, run, run_reading in aligned:
                token_parts.append(surface[token_pos:run_start])

                protected = stripped_info.protected.get(abs_start + run_start)
                if protected is not None:
                    _p_end, p_run, p_reading = protected
                    if p_run == run:
                        run_reading = p_reading
                    else:
                        cfg.suspects.append(
                            Suspect(
                                file_name,
                                line_no,
                                "protected-mismatch",
                                f"{run} vs {p_run} @ {abs_start + run_start}",
                            )
                        )
                else:
                    mapped = cfg.per_file_maps.get(file_name, {}).get((surface, run))
                    if mapped is not None:
                        run_reading = mapped

                if valid_reading(run_reading) and run_reading != run:
                    token_parts.append(f"{run}({run_reading})")
                    changed = True
                    if run in REVIEW_WORDS:
                        cfg.review_hits.append(
                            ReviewHit(file_name, line_no, run, run_reading, text)
                        )
                else:
                    token_parts.append(run)
                    cfg.suspects.append(
                        Suspect(file_name, line_no, "skip-reading", f"{run} [{run_reading}]")
                    )
                token_pos = run_end
            token_parts.append(surface[token_pos:])
            out_parts.append("".join(token_parts))
        pos = region_end
    out_parts.append(stripped[pos:])
    result = "".join(out_parts)
    for old, new in cfg.replacements:
        result = result.replace(old, new)

    if not changed and result == text:
        return text
    return result


def detect_header_lines(lines: list[str]) -> int:
    """自动识别顶部信息区：找到最后一条作词/作曲/歌手行。"""
    last = -1
    for idx, line in enumerate(lines[:10]):
        m = TS_RE.match(line)
        text = m.group(2) if m else line
        if re.match(r"^(作词|作詞|作曲|歌手)[：:]", text.strip()):
            last = idx
    return last + 1 if last >= 0 else 0


def parse_file(lines: list[str], header_lines: int, title: bool, all_lines: bool):
    """返回要注音的行索引。

    - 前 header_lines 行视为顶部信息区；title=True 时只处理第 1 行标题。
    - 同一时间戳的连续行：第一行是日文原句，后续视为翻译。
    - 单行正文默认只处理含假名的日文行；--all-lines 时连纯汉字行也处理。
    """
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

    indices: list[int] = []
    if title and lines:
        indices.append(0)
    for group in groups:
        idx, _ts, text = group[0]
        if idx < header_lines:
            continue
        if not text.strip():
            continue
        if len(group) >= 2:
            indices.append(idx)
        elif all_lines or KANA_RE.search(text):
            indices.append(idx)
    return list(dict.fromkeys(indices))


def annotate_file(
    path: Path,
    lines: list[str],
    indices: list[int],
    cfg: Config,
):
    new_lines = list(lines)
    changed = 0
    for idx in indices:
        m = TS_RE.match(lines[idx])
        if not m:
            continue
        ts, text = m.group(1), m.group(2)
        new_text = annotate_line(text, str(path), idx + 1, cfg)
        if new_text != text:
            changed += 1
            new_lines[idx] = f"[{ts}]{new_text}"
    return new_lines, changed


def main() -> int:
    parser = argparse.ArgumentParser(description="给 .lrc 日文歌词加括号振假名")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--write", action="store_true", help="写入文件；默认只预览")
    parser.add_argument("--recursive", action="store_true", help="递归处理子目录")
    parser.add_argument("--title", dest="title", action="store_true", default=True, help="处理标题行（默认）")
    parser.add_argument("--no-title", dest="title", action="store_false", help="不处理标题行")
    parser.add_argument(
        "--header-lines",
        default="auto",
        help="顶部信息行数；默认 auto（查找作词/作曲/歌手），也可指定整数",
    )
    parser.add_argument("--all-lines", action="store_true", help="单行正文即使没有假名也处理")
    parser.add_argument("--overrides", type=Path, help="读音覆盖 JSON")
    parser.add_argument("--no-defaults", action="store_true", help="禁用内置的歌词读音修正")
    parser.add_argument("--preview", type=Path, help="把逐行改动预览写入文件")
    parser.add_argument("--report", type=Path, help="把统计和待核对项写入 JSON")
    parser.add_argument("--backup-dir", type=Path, help="备份目录；默认临时目录")
    args = parser.parse_args()

    if not args.directory.is_dir():
        print(f"目录不存在: {args.directory}", file=sys.stderr)
        return 1

    pattern = "**/*.lrc" if args.recursive else "*.lrc"
    files = sorted(args.directory.glob(pattern))
    if not files:
        print("没有找到 .lrc 文件", file=sys.stderr)
        return 1

    try:
        readings, replacements = load_overrides(args.overrides, not args.no_defaults)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"读取 overrides 失败: {exc}", file=sys.stderr)
        return 1

    originals: dict[Path, list[str]] = {}
    structures: dict[Path, list[int]] = {}
    japanese_texts: dict[str, list[str]] = defaultdict(list)
    for path in files:
        lines = path.read_text(encoding="utf-8").splitlines()
        originals[path] = lines
        header_lines = (
            detect_header_lines(lines)
            if str(args.header_lines).lower() == "auto"
            else int(args.header_lines)
        )
        indices = parse_file(lines, header_lines, args.title, args.all_lines)
        structures[path] = indices
        for idx in indices:
            m = TS_RE.match(lines[idx])
            if m:
                japanese_texts[str(path)].append(m.group(2))

    per_file_maps = build_maps(japanese_texts)
    cfg = Config(
        readings=readings,
        replacements=replacements,
        per_file_maps=per_file_maps,
        suspects=[],
        review_hits=[],
    )

    outputs: dict[Path, list[str]] = {}
    preview_chunks: list[str] = []
    changed_lines = 0
    for path in files:
        new_lines, changed = annotate_file(path, originals[path], structures[path], cfg)
        outputs[path] = new_lines
        changed_lines += changed
        if args.preview:
            for before, after in zip(originals[path], new_lines):
                if before != after:
                    preview_chunks.append(f"{path.name}\n  - {before}\n  + {after}")

    annotation_counts: Counter[tuple[str, str]] = Counter()
    for path in files:
        for before, after in zip(originals[path], outputs[path]):
            if before == after:
                continue
            for word, reading in FURI_RE.findall(after):
                annotation_counts[(word, reading)] += 1

    print(f"文件数: {len(files)}")
    print(f"将改动行数: {changed_lines}")
    print(f"注音词形种类: {len(annotation_counts)}")
    if cfg.suspects:
        print(f"需人工确认: {len(cfg.suspects)} 条")
        for s in cfg.suspects[:30]:
            print(f"  {s.file}:{s.line_no} [{s.kind}] {s.detail}")
        if len(cfg.suspects) > 30:
            print(f"  ... 其余 {len(cfg.suspects) - 30} 条见 report")
    if cfg.review_hits:
        print(f"易错读音待核对: {len(cfg.review_hits)} 条（见 report.review_hits）")

    if args.preview:
        args.preview.write_text("\n\n".join(preview_chunks) + "\n", encoding="utf-8")
        print(f"预览已写入 {args.preview}")

    if args.report:
        report = {
            "files": len(files),
            "changed_lines": changed_lines,
            "annotations": [
                {"word": word, "reading": reading, "count": count}
                for (word, reading), count in sorted(
                    annotation_counts.items(), key=lambda kv: (-kv[1], kv[0][0])
                )
            ],
            "suspects": [s.__dict__ for s in cfg.suspects],
            "review_hits": [h.__dict__ for h in cfg.review_hits],
        }
        args.report.write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"报告已写入 {args.report}")

    if not args.write:
        print("dry-run：未写入文件。确认无误后加 --write")
        return 0

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    if args.backup_dir:
        backup_dir = args.backup_dir
    else:
        backup_dir = Path(tempfile.gettempdir()) / "opencode" / "lrc-furigana" / f"backup-{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    for path in files:
        relative = path.relative_to(args.directory)
        target = backup_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        path.write_text("\n".join(outputs[path]) + "\n", encoding="utf-8")
    print(f"已写入 {len(files)} 个文件；原文件备份在 {backup_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

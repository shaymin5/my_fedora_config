---
name: lrc-furigana
description: >
  给 .lrc 歌词里的日文汉字批量加括号振假名（ルビ / ふりがな / 注音），格式为
  「漢字(かな)」，送假名留在括号外，例如 遠(とお)い国(くに)の客(きゃく)。
  当用户想给日语歌词加注音/振假名/平假名读音、说「歌词汉字加假名」「给 lrc 注音」
  「加ルビ」「振り仮名を振って」「karaoke lyrics にふりがな」「歌词里的汉字怎么读」
  时使用本 skill。支持保留已有手写注音、跳过中文翻译行和时间戳、标题可选、批量处理、
  幂等重跑。关键判断：目标是「给已有歌词文本加读音」；若是获取/生成歌词内容，用
  music-lyrics-matcher；若是改文件名/标签或清理错乱歌词，用 music-metadata-fixer。
  English: add furigana/ruby readings after Japanese kanji in .lrc lyrics, preserving
  existing annotations, timestamps and translated lines; handles Japanese song lyrics
  and karaoke-style files in bulk.
compatibility: 需要 uv；脚本依赖 sudachipy + sudachidict_core，通过 uv run --with 安装
---

# LRC Furigana

## 这个 skill 要什么结果

给已有 `.lrc` 里的日文歌词加振假名，让播放器显示成：

```lrc
[00:29.25]遠(とお)い国(くに)の客(きゃく)には笑(わら)われるけれど
[00:41.24]押(お)し合(あ)わなけりゃ街(まち)は 電車(でんしゃ)にも乗(の)れない
```

规则：

- **每个连续汉字串**后面加半角括号平假名：`遠(とお)い`、`国(くに)`、`客(きゃく)`。
- **送假名留在括号外**：`笑(わら)われる`，不要写成 `笑われる(わらわれる)`。
- 复合词按词典词整体注音：`教科書(きょうかしょ)`、`一人(ひとり)`、`今日(きょう)`。
- 只给日文原句加，**中文翻译行不动**；时间戳、顶部专辑/作词/作曲/歌手行不动。
- 标题行默认也加；用户只要正文时用 `--no-title`。
- 文件里已有的人工注音优先保留，并让同文件内相同词形沿用该读音。
- 括号、`(Remaster)`、`（スクランブル）` 等括号内容不注音。

## 什么时候用 / 不用

用：

- 「给这个目录的 lrc 歌词加振假名 / 注音 / 平假名」
- 「日语歌词汉字后面加括号读音」
- 「给歌词加ルビ」「ふりがなを振って」
- 想让卡拉 OK、播放器或阅读器显示日语读音

不用：

- **获取歌词、补歌词、下载 lrc** → `music-lyrics-matcher`
- **改文件名/标签、清理错乱歌词** → `music-metadata-fixer`
- 翻译歌词、生成 NFO、音频转码、播放器配置

## 一、先看文件结构

不要上来就批量写。先看两三个文件，确认：

```bash
ls
sed -n '1,14p' "某首歌.lrc"
```

重点确认：

1. **顶部几行是信息区？** 常见是 5 行：标题 / 专辑 / 作词 / 作曲 / 歌手。
   脚本默认 `--header-lines auto`，会查找最后一条「作词/作曲/歌手」行来确定头部；
   如果结构特殊（没有这些标签、或还有额外头部行），用 `--header-lines N` 明确指定。
2. **是不是双语对照？** 常见格式是同一时间戳两行：第一行日文、第二行中文翻译。
   脚本默认只处理每组第一行；后续行原样保留。
3. **有没有已有注音？** 例如 `故郷（ふるさと）`、`縁(えにし)`、`楽(らく)`。
   这些是实际唱法的线索，脚本会保留；不要用词典读音覆盖。
4. **标题里有没有中文翻译括号？** 例如 `空と君のあいだに (天空与你之间)`。
   括号内容会被跳过，只注音日文部分。

## 二、处理流程

> 下面的 `scripts/...` 都相对于本 skill 目录。执行时如果当前工作目录不是 skill 目录，
> 请换成脚本的绝对路径。

### 1. dry-run + 报告

```bash
uv run --with sudachipy --with sudachidict_core \
  python scripts/add_furigana.py "目标目录" \
  --preview /tmp/opencode/lrc-furigana/preview.txt \
  --report /tmp/opencode/lrc-furigana/report.json
```

默认不写文件。看三样东西：

- 终端摘要：文件数、将改动行数、注音词形种类、需人工确认项。
- `preview.txt`：逐行 before/after，重点看每行读起来是否自然。
- `report.json` 里的 `review_hits`：容易因语境读错的词（私、明日、故郷、身体、文、
  綾、上手、傍、鏡、街、風、肘、愛、何、南風、生、行、来、明、年）。

### 2. 审读读音

这是整个 skill 最关键的一步。SudachiPy 给的是词典读音，不是歌手实际唱法。
完整清单和核对方法见 `references/reading-pitfalls.md`，核心原则：

1. **文件里已有的人工注音优先。**
2. **官方/可信歌词站的振假名次之**（UtaTen 等）。
3. **Sudachi 默认读音最后。**

拿不准时宁可问用户，不要猜。歌词语境里最常见的误读包括：

| 词 | 自动结果可能错成 | 歌词里更常见 |
|---|---|---|
| 私 | わたくし | わたし |
| 明日 | あす | あした |
| 昨夜 | さくや | ゆうべ（需核对） |
| 故郷 | こきょう | ふるさと（需核对） |
| 身体 | しんたい | からだ |
| 文 | ぶん | ふみ |
| 綾 | りょう | あや |
| 上手 | かみて | じょうず |
| 傍 | かたわら | そば |
| 鏡 | きょう | かがみ |
| 街 | がい | まち |
| 風 | ふう | かぜ |
| 肘 | ちゅう | ひじ |
| 何 | なん | なに / なん（看后接词） |
| 南風 | はえ | みなみかぜ（需核对） |
| 価値千両 | かちせんりょう | あたいせんりょう |
| 人間好き | にんげんすき | にんげんずき |

### 3. 用 overrides 修正

把需要改的读音写进 JSON：

```json
{
  "readings": {
    "私": "わたし",
    "故郷": "ふるさと",
    "爱": "あい",
    "恶女": "あくじょ"
  },
  "replacements": [
    ["人間(にんげん)好(す)き", "人間(にんげん)好(ず)き"],
    ["価値(かち)千(せん)両(りょう)", "価値千両(あたいせんりょう)"]
  ]
}
```

- `readings`：按分词后的**词形**覆盖，只对整词一个连续汉字串生效（私、故郷、上手、爱、恶女）。
- `replacements`：整行注音完成后做字面替换，适合分词把词拆开、或要合并注音的情况。
  替换后必须仍是「汉字串 + (平假名)」，否则校验会报正文变化。
- 改完再跑一次 dry-run，直到预览满意。

处理中島みゆき的歌可以用现成预设作为起点：

```bash
uv run --with sudachipy --with sudachidict_core \
  python scripts/add_furigana.py DIR \
  --overrides references/preset-nakajima-miyuki.json
```

### 4. 写入

```bash
uv run --with sudachipy --with sudachidict_core \
  python scripts/add_furigana.py "目标目录" --write \
  --overrides /tmp/opencode/lrc-furigana/overrides.json
```

默认备份到 `/tmp/opencode/lrc-furigana/backup-<时间戳>/`；需要固定位置用 `--backup-dir`。
把备份路径告诉用户，并提醒 `/tmp` 可能被清理。

### 5. 校验

```bash
uv run python scripts/check_furigana.py "目标目录" \
  --original "/tmp/opencode/lrc-furigana/backup-<时间戳>"
```

检查：时间戳不变、去掉注音后的正文不变、中文翻译/顶部信息行不变、括号配对、无重复注音。

再跑一次 dry-run 验证幂等：

```bash
uv run --with sudachipy --with sudachidict_core \
  python scripts/add_furigana.py "目标目录" 2>/dev/null | grep 将改动行数
```

应该显示 `将改动行数: 0`。

## 三、脚本选项

`scripts/add_furigana.py`：

| 选项 | 作用 |
|---|---|
| `DIR` | 目标目录 |
| `--write` | 写入；默认 dry-run |
| `--recursive` | 递归子目录 |
| `--title` / `--no-title` | 是否处理标题行，默认处理 |
| `--header-lines N` | 顶部信息行数；默认 `auto`（查找作词/作曲/歌手），也可指定整数 |
| `--all-lines` | 单行正文即使没有假名也处理（纯汉字日文行） |
| `--overrides FILE` | 读音覆盖 JSON |
| `--no-defaults` | 关闭内置歌词读音修正，完全按 Sudachi |
| `--preview FILE` | 输出逐行改动预览 |
| `--report FILE` | 输出统计、suspects、review_hits |
| `--backup-dir DIR` | 指定备份目录 |

默认行为：

- 同一时间戳的连续行：只处理第一行，后续视为翻译。
- 单行正文：含假名才处理；`--all-lines` 可处理纯汉字行。
- 所有括号区间（中文翻译、`(Remaster)`、`（スクランブル）`）跳过。
- 已有注音会先剥离、保留读音、再重新放回，所以可反复运行。

## 四、输出格式细节

- 统一用**半角括号** `()`；原有的全角 `（）` 会规整为半角。
- 不在时间戳和歌词之间加空格：`[00:00.15]歌词`。
- 不删除、不改写原文汉字（包括标题里的简体 `爱`、`恶`）；只加读音。
- 同一文件里同一个词形出现多次时，尽量用同一个读音。
- 如果标题也被注音，`music-lyrics-matcher` 的 `check_lrc.py` 会报“标题行与音频标题不一致”，
  这是预期内的；除非用户只要正文，否则不用管。

## 五、边界

- 不做翻译；中文翻译行原样保留。
- 不抓取/生成歌词正文；那是 `music-lyrics-matcher`。
- 不改文件名、标签、NFO、播放器配置。
- 不把简体中文歌词当日语注音。标题里的简体字只在用户明确要求或 overrides 指定时注音。
- 读音没有把握时问用户，不要编造。

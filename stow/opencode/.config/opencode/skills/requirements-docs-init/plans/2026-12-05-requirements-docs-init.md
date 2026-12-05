# requirements-docs-init 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 做一个全局 skill，在任意空项目里一次性生成「需求权威文档 + 状态台账 + 未落地变更台账 +（可选）视觉设计层 + AI 行为规则 + 独立检查脚本」的文档骨架。

**Architecture:** skill 由 `SKILL.md`（驱动 AI 逐步问、裁剪、写文件的流程）、`templates/`（五份文档骨架、`AGENTS.md` 追加节、检查脚本母版）和 `fixtures/`（脚本自测样例）组成。机械保证的部分全部在 `templates/check_docs.py` 里：纯标准库、只读 Markdown/文本、不 import 项目代码，通过 `--root` 指向任意项目。

**Tech Stack:** Python 3（标准库，`from __future__ import annotations`）；skill 内部测试用 pytest，通过 `uv run --no-project --with pytest pytest` 运行；Markdown 文档。

**Spec:** `~/.config/opencode/skills/requirements-docs-init/design.md`

## Global Constraints

- 工作目录固定为 `~/.config/opencode/skills/requirements-docs-init/`（它是 `~/dotfiles` 仓库的一部分，经 stow 符号链接暴露）。**不建 git worktree**，以免破坏 stow 布局。
- 检查脚本**只用标准库**、不写第三方依赖、不 import 项目代码、**只读**（绝不改写任何文件）。
- **只做中文**：结构 token 固定中文，脚本只认中文，SKILL.md 明令禁止翻译。结构 token 清单：`## 目录`、五种状态取值、台账字段名 `实现` / `验收` / `备注`、变更台账字段名 `类型` / `变更内容` / `原行为` / `待处理实现位置` / `记录日期`、字样 `手工` 与 `用户确认`。
- 五种状态取值固定为：`✅ 已完成`、`🚧 部分完成`、`⬜ 未开始`、`❓ 需求未明确`、`⛔ 暂不做`。
- 不覆盖项目里已有文件；重跑时缺什么补什么。
- 不生成 `README.md`、`docs/smoke-checklist.md`、任何 `docs/superpowers/`；`requirements.md` 模板**不含任何附录**。
- 每个任务末尾的提交步骤：若用户未明确授权提交，改为「报告完成并等待验收」，不擅自 `git commit`。
- 不改动 pviewer 仓库的任何文件。

## Review Focus

以下五类输入 / 情况是设计隐含要求、但单个任务的测试容易漏掉的；每条已在对应任务里钉了测试或验证步骤。

1. **状态台账条目跨多行**（续行以两个空格开头，验收字段在第二行）—— 解析必须仍能取到状态与验收字段。钉在 Task 2。
2. **`docs/` 下有归档 / 非受管目录**（如 `docs/superpowers/`、`docs/archive/`）含悬空引用 —— 默认不扫，不能误报。钉在 Task 3。
3. **源码注释里引用 R-ID / V-ID** —— 默认不扫，`--sources` 开启才查。钉在 Task 3。
4. **结构 token 被翻译成英文**（用户用英文沟通时）—— SKILL.md 必须明令禁止并列出清单。钉在 Task 6。
5. **目标项目已部分初始化 / 二次运行** —— 已有文件不得被覆盖或改写。钉在 Task 7。

---

### Task 1: 脚本骨架、解析工具、TOC 与重复节号检查、CLI

**Files:**
- Create: `templates/check_docs.py`
- Create: `tests/test_check_docs.py`

**Interfaces:**
- Produces（后续任务依赖，签名必须一致）：

```python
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
PATH_SUFFIXES: frozenset[str]   # 见下
SKIP_DIRS: frozenset[str]       # 见下
EXTRA_ROOTS: tuple[str, ...] = ()
ALLOWLIST: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Problem:
    path: str      # 相对 root 的 POSIX 路径
    line: int      # 1-based；无法定位时为 0
    message: str


@dataclass(frozen=True)
class Heading:
    level: int     # 2~4
    number: str    # "2.3"；非数字标题为 ""
    title: str
    line: int


@dataclass(frozen=True)
class StatusEntry:
    prefix: str    # "R" | "V"
    number: str
    title: str
    status: str
    acceptance: str
    line: int


def headings(text: str) -> list[Heading]: ...
def toc_entries(text: str) -> list[str]: ...
def h2_titles(text: str) -> list[str]: ...
def leaf_numbers(items: Sequence[Heading], skip_prefixes: Sequence[str]) -> set[str]: ...
def exempt_lines(text: str) -> set[int]: ...
def status_entries(text: str, prefix: str) -> list[StatusEntry]: ...
def id_refs(text: str) -> list[tuple[str, int]]: ...
def backticked_tokens(text: str) -> list[tuple[str, int]]: ...
def is_path_token(token: str) -> bool: ...
def missing_required_docs(root: Path) -> list[Problem]: ...
def check(root: Path, sources: Sequence[str] = (), extra: Sequence[str] = (), visual: bool = True) -> list[Problem]: ...
def main(argv: Sequence[str] | None = None) -> int: ...
```

- `PATH_SUFFIXES` 至少包含：`.md .py .qml .js .ts .tsx .jsx .json .toml .yaml .yml .svg .sh .css .html .rs .go .java .c .h .cpp .txt .ini .conf .cfg .lock .sql`
- `SKIP_DIRS` 至少包含：`.git .hg .svn node_modules .venv venv __pycache__ .mypy_cache .pytest_cache .ruff_cache dist build target .tox .idea .vscode`
- 解析规则（实现者照此写正则，不自创约定）：
  - `headings`：匹配 `^(#{2,4})\s+([0-9]+(?:\.[0-9]+)*)\.?\s+(.*)$`（多行模式）；非数字标题也产出 `Heading`（`number == ""`），供 TOC 比对用。
  - `toc_entries`：从 `## 目录` 之后到下一个 `## ` 之前，取所有 `^- \[(.+?)\]\(#.+?\)$` 的第一组。
  - `h2_titles`：所有 `^##\s+(.+)$`，排除标题恰为 `目录` 的那个。
  - `leaf_numbers`：先排除 `number` 以任一 `skip_prefixes` 开头的项，再排除「存在另一个 number 以 `本项 + "."` 开头」的项。
  - `exempt_lines`：`## 0.` 开头的二级标题所在行起，到下一个 `## ` 标题之前的所有行号（1-based）。`0.` 说明卷的引用与路径检查靠它豁免。
  - `status_entries`：逐条匹配 `^- \*\*(R|V)([0-9]+(?:\.[0-9]+)*)\s+(.*?)\*\*\s*——\s*(.+)$`；条目可跨行，续行是以两个空格开头的行。`status` = `——` 之后到第一个 `；` 之前的文本（去掉首尾空白）；`acceptance` = 条目块内 `验收：` 之后、到 `；` 或 `备注：` 或块结束之前的文本。
  - `id_refs`：`(?<![A-Za-z])(R|V)([0-9]+(?:\.[0-9]+)*)`，返回 `(前缀+数字, 行号)`。
  - `backticked_tokens`：`` `([^`]+)` ``，返回 `(token, 行号)`。
  - `is_path_token`：token 含 `/` 且最后一段含 `.`（形如 `dir/name.ext`），或以 `PATH_SUFFIXES` 中任一后缀结尾，或以 `/` 结尾。
- CLI：`--root PATH`（默认 `Path(__file__).resolve().parents[1]`，即脚本位于 `<root>/tools/` 时自动取项目根）、`--sources SUFFIXES`（逗号分隔后缀，默认空 = 不扫源码）、`--extra PATH`（可重复）、`--no-visual`。全部通过时打印一行 `OK: 文档检查通过`、退出码 0；否则逐行打印 `相对路径: 行号: 说明`、退出码 1。
- 本任务实现三件事：`missing_required_docs()`（`REQUIRED_DOCS` 里任一文件缺失就各报一条，行号 0）、检查 1（TOC 与 H2 一致）与检查 2（同一文档内节号重复）。`check()` 只返回检查 1、2 的问题；`main()` 先调 `missing_required_docs()` 再调 `check()`，把两边的 `Problem` 合并输出。后续任务往 `check()` 里加。

**为什么加 `missing_required_docs`**：设计文档的检查清单是下限。空项目如果「零问题通过」，守卫等于没生效，所以三份核心文档必须存在。

- [ ] **Step 1: 写失败测试**

`tests/test_check_docs.py` 用 `importlib.util.spec_from_file_location` 从 `templates/check_docs.py` 加载模块（`SCRIPT = Path(__file__).resolve().parents[1] / "templates" / "check_docs.py"`）。至少包含：

```python
REQ = "## 目录\n\n- [0. 文档说明](#0-文档说明)\n- [1. 产品概述](#1-产品概述)\n\n## 0. 文档说明\n\n### 0.1 目的\n\n## 1. 产品概述\n\n### 1.1 目标\n\n### 1.2 范围\n"
OK_STATUS = "- **R1.1 目标** —— ⬜ 未开始；实现 —；验收 —。\n- **R1.2 范围** —— ⬜ 未开始；实现 —；验收 —。\n"
MODIFIED_EMPTY = "## 0. 书写规则\n\n## 未处理的变更 / 删除\n\n（无）\n"


def _minimal(tmp_path: Path) -> None:
    """写一份后续所有检查都能通过的三件套；Task 2/3 复用，不要重复定义。"""
    _write(tmp_path, "docs/requirements.md", REQ)
    _write(tmp_path, "docs/requirements-status.md", OK_STATUS)
    _write(tmp_path, "docs/requirements-modified.md", MODIFIED_EMPTY)


def test_toc_matches_h2(tmp_path: Path) -> None:
    _minimal(tmp_path)
    assert mod.check(tmp_path) == []


def test_toc_mismatch_reported(tmp_path: Path) -> None:
    _minimal(tmp_path)
    _write(tmp_path, "docs/requirements.md", REQ.replace("- [1. 产品概述](#1-产品概述)", "- [1. 旧标题](#1-旧标题)"))
    problems = mod.check(tmp_path)
    assert any(p.path == "docs/requirements.md" and "目录" in p.message for p in problems)


def test_duplicate_section_number_reported(tmp_path: Path) -> None:
    _minimal(tmp_path)
    _write(tmp_path, "docs/requirements.md", REQ + "\n### 1.1 重复的节\n")
    assert any("1.1" in p.message and p.line > 0 for p in mod.check(tmp_path))


def test_headings_and_leaves() -> None:
    text = "## 0. 文档说明\n\n### 0.1 目的\n\n## 1. 产品概述\n\n### 1.1 目标\n\n### 1.1.1 细则\n"
    assert [h.number for h in mod.headings(text)] == ["0", "0.1", "1", "1.1", "1.1.1"]
    assert mod.leaf_numbers(mod.headings(text), ("0.",)) == {"1.1.1"}


def test_exempt_lines_covers_zero_volume() -> None:
    text = "## 0. 文档说明\n\n示例 R2.3\n\n## 1. 产品概述\n\n见 R2.3\n"
    assert mod.exempt_lines(text) == {1, 2, 3, 4}


def test_main_defaults_root_to_script_parent(tmp_path: Path) -> None:
    # 脚本位于 <root>/tools/check_docs.py 时，不传 --root 也能找到项目根
    ...


def test_missing_required_docs(tmp_path: Path) -> None:
    assert [p.path for p in mod.missing_required_docs(tmp_path)] == list(mod.REQUIRED_DOCS)
    for name in mod.REQUIRED_DOCS:
        _write(tmp_path, name, "## 0. 书写规则\n")
    assert mod.missing_required_docs(tmp_path) == []
```

- [ ] **Step 2: 运行测试确认失败**

Run: `uv run --no-project --with pytest pytest -q tests/test_check_docs.py`（在 skill 目录内）
Expected: FAIL（`ModuleNotFoundError` / `FileNotFoundError`：脚本尚不存在）

- [ ] **Step 3: 实现 `templates/check_docs.py` 的常量、解析工具、检查 1 与 2、`check()`、`main()`**

按上面 Interfaces 的签名与解析规则实现。检查 1 的比较方式：`toc_entries(text) == h2_titles(text)`，不等时报告一条问题，指明第一个不一致的标题。检查 2 对每个受管文档统计 `number` 出现次数，`>1` 时在第二次及之后出现的行报告。视觉层与冒烟清单文件不存在时跳过对应检查。

- [ ] **Step 4: 运行测试确认通过**

Run: `uv run --no-project --with pytest pytest -q tests/test_check_docs.py`
Expected: PASS

- [ ] **Step 5: 手工确认 CLI 行为**

`uv run templates/check_docs.py --help` 可用；对空目录 `mkdir -p /tmp/opencode/empty-proj && uv run templates/check_docs.py --root /tmp/opencode/empty-proj` 输出三条「缺少必需文档」问题、退出码 1。

- [ ] **Step 6: 提交**（按 Global Constraints，未获授权则改为报告等待验收）

```bash
git add templates/check_docs.py tests/test_check_docs.py
git commit -m "feat(requirements-docs-init): 检查脚本骨架、解析工具与 TOC/重复节号检查"
```

---

### Task 2: 引用可解析与状态台账检查（检查 3–7）

**Files:**
- Modify: `templates/check_docs.py`
- Modify: `tests/test_check_docs.py`

**Interfaces:**
- Consumes: Task 1 的全部常量、解析函数、`Problem`、`check()`。
- Produces: `check()` 追加检查 3–7；不新增对外函数。

**检查规则**

通用前置：任一权威文档或它的台账缺失时，依赖它的检查整体跳过（由 `missing_required_docs` 或检查 10 负责报错），避免在空项目上刷屏。

3. R-ID / V-ID 引用可解析：范围 = 存在的受管文件 + 存在的 `ROOT_DOCS` + `extra` 指定的目标；`exempt_lines` 覆盖的行跳过。`R` 前缀的引用必须在 `docs/requirements.md` 的标题 number 集合里，`V` 前缀必须在 `docs/visual-design.md` 里（视觉层不存在时，`V` 引用一律报错）。**`docs/requirements-modified.md` 不参与本检查**——删除条目允许指向已不存在的 ID，其 ID 存在性由检查 8 负责。
4. 叶子节必有状态：`leaf_numbers(headings(requirements.md), ("0.",))` 减去 `status_entries(requirements-status.md, "R")` 的 number 集合必须为空；视觉层存在时对 `visual-design.md` / `visual-design-status.md` 同样处理（跳过前缀 `("0.",)`）。`docs/smoke-checklist.md` 不参与叶子判定。**视觉层不完整（缺 `visual-design-status.md`）时，检查 4–7 的视觉部分整体跳过**，只由检查 10 报成对问题。
5. 台账 ID 必须存在：`requirements-status.md` 的每个 R 条目 number 必须在 `requirements.md` 标题里；视觉同理。
6. 状态取值合法：每条 `StatusEntry.status` 必须等于 `STATUS_VALUES` 之一。
7. 手工验收必须带确认：`acceptance` 含 `手工` 时，必须同时含 `用户确认`。

- [ ] **Step 1: 写失败测试**

```python
# 复用 Task 1 的 REQ / OK_STATUS / _minimal()，不要重复定义


def test_dangling_r_id_reported(tmp_path: Path) -> None:
    _minimal(tmp_path)
    _write(tmp_path, "AGENTS.md", "见 R9.9。\n")
    assert any(p.path == "AGENTS.md" and "R9.9" in p.message for p in mod.check(tmp_path))


def test_zero_volume_examples_exempt(tmp_path: Path) -> None:
    _minimal(tmp_path)
    _write(tmp_path, "docs/requirements.md", REQ.replace("### 0.1 目的", "### 0.1 目的\n\n示例见 R2.3。"))
    assert mod.check(tmp_path) == []


def test_leaf_without_status_reported(tmp_path: Path) -> None:
    _minimal(tmp_path)
    _write(tmp_path, "docs/requirements-status.md", "- **R1.1 目标** —— ⬜ 未开始；实现 —；验收 —。\n")
    assert any("R1.2" in p.message for p in mod.check(tmp_path))


def test_status_id_not_in_requirements_reported(tmp_path: Path) -> None:
    _minimal(tmp_path)
    _write(tmp_path, "docs/requirements-status.md", OK_STATUS + "- **R7.7 旧需求** —— ⬜ 未开始；实现 —；验收 —。\n")
    assert any("R7.7" in p.message for p in mod.check(tmp_path))


def test_invalid_status_value_reported(tmp_path: Path) -> None:
    _minimal(tmp_path)
    _write(tmp_path, "docs/requirements-status.md", OK_STATUS.replace("R1.1 目标** —— ⬜ 未开始", "R1.1 目标** —— ✔ 完成"))
    assert any("✔ 完成" in p.message for p in mod.check(tmp_path))


def test_manual_acceptance_without_confirmation_reported(tmp_path: Path) -> None:
    _minimal(tmp_path)
    _write(tmp_path, "docs/requirements-status.md", OK_STATUS.replace("R1.1 目标** —— ⬜ 未开始；实现 —；验收 —。", "R1.1 目标** —— ✅ 已完成；实现 —；验收：手工验收"))
    assert any("用户确认" in p.message for p in mod.check(tmp_path))


def test_multiline_status_entry_is_parsed(tmp_path: Path) -> None:
    # 验收字段在续行（两个空格开头）里；含「手工」但无「用户确认」必须报错
    _minimal(tmp_path)
    _write(tmp_path, "docs/requirements-status.md",
           "- **R1.1 目标** —— ✅ 已完成；实现：`src/app.py`；\n  验收：手工验收；备注：x\n"
           "- **R1.2 范围** —— ⬜ 未开始；实现 —；验收 —。\n")
    _write(tmp_path, "src/app.py", "")
    assert any("用户确认" in p.message for p in mod.check(tmp_path))


def test_manual_acceptance_with_confirmation_ok(tmp_path: Path) -> None:
    _minimal(tmp_path)
    _write(tmp_path, "docs/requirements-status.md", OK_STATUS.replace("R1.1 目标** —— ⬜ 未开始；实现 —；验收 —。", "R1.1 目标** —— ✅ 已完成；实现 —；验收：手工验收（2026-12-05 用户确认）"))
    assert mod.check(tmp_path) == []
```

- [ ] **Step 2: 运行测试确认失败**

Run: `uv run --no-project --with pytest pytest -q tests/test_check_docs.py`
Expected: 新增测试 FAIL

- [ ] **Step 3: 实现检查 3–7**

在 `check()` 里按顺序调用；每类问题带上文件与行号（引用类用 `id_refs` 给的行号；台账类用 `StatusEntry.line`；叶子缺失用标题行号）。

- [ ] **Step 4: 运行测试确认通过**

Run: `uv run --no-project --with pytest pytest -q tests/test_check_docs.py`
Expected: PASS

- [ ] **Step 5: 提交**（同上约束）

```bash
git add templates/check_docs.py tests/test_check_docs.py
git commit -m "feat(requirements-docs-init): 引用可解析与状态台账检查"
```

---

### Task 3: 变更台账、路径、视觉成对检查与扫描范围开关（检查 8–10）

**Files:**
- Modify: `templates/check_docs.py`
- Modify: `tests/test_check_docs.py`

**Interfaces:**
- Consumes: Task 1/2 的全部接口。
- Produces: `check()` 追加检查 8–10，并支持 `sources` / `extra` / `visual` 三个参数；`main()` 暴露 `--sources` / `--extra` / `--no-visual`。

**检查规则**

8. 变更台账（`docs/requirements-modified.md`）：
   - 条目以 `### R<ID> — <简述>` 开头；`## 0.` 说明卷与 `## 未处理的变更 / 删除` 之间的内容不参与。
   - 每个条目块内必须出现全部 `MODIFIED_FIELDS` 字段，字段名以 `**字段**：` 或 `- **字段**：` 形式出现，按**前缀**匹配（`变更内容（新要求）` 与 `变更内容` 都算）。
   - `类型` 的值必须是 `修改` 或 `删除`。
   - ID 存在性：`类型` 为 `修改` 时 ID 必须在 `requirements.md` 里；为 `删除` 时豁免。
9. 反引号路径必须存在：
   - 范围 = 存在的受管文件 + 存在的根级 `AGENTS.md` / `CLAUDE.md`；`exempt_lines` 覆盖的行跳过。**`docs/requirements-modified.md` 不参与**（它记录尚未落地的改动，「待处理实现位置」可能还不存在）。
   - token 含换行、空格、`://`，或含 `<>{}$*?=~` 任一字符 → 跳过；`path:line` 形式（结尾 `:<数字>`，如 `src/app.py:42`）→ 跳过。
   - **不含 `/` 的 token 一律跳过**（避免 `bash`、`space.md` 这类误报）；此外还要求 token 形如路径（`is_path_token`），避免 `CI/CD`、`A/B` 被当成路径。
   - 候选位置 = `root / token` 与 `root / extra_root / token`（`extra_root` 来自 `EXTRA_ROOTS`）；任一存在即通过；token 在 `ALLOWLIST` 里也通过；token 属于 `OPTIONAL_DOCS`（可选文件，如 `docs/smoke-checklist.md`）时跳过；否则报错。
10. 视觉层成对：`docs/visual-design.md` 与 `docs/visual-design-status.md` 必须同时存在或同时不存在；`visual=False`（`--no-visual`）时跳过本项，以及**所有针对 `docs/visual-design*.md` 的检查**（TOC、重复节号、叶子、状态、引用、路径）。
11. 需求文档不得为空：`docs/requirements.md` 至少要有一个非 `0.` 卷的叶子节（`leaf_numbers(headings(...), ("0.",))` 非空）。`docs/requirements.md` 缺失时本项跳过（由 `missing_required_docs` 负责）。理由：清空需求与台账后检查 1–7 会全部通过，守卫形同虚设。

**扫描范围开关**

- `sources` 非空时：递归遍历 `root`，跳过 `SKIP_DIRS` 与隐藏目录，只读后缀在 `sources` 里的文件，对其做检查 3（引用可解析）。默认空 = 不扫源码。
- 引用扫描（检查 3）跳过反引号内且 `is_path_token` 判定为路径的 token（如 `src/R2/x.py`、`docs/V2.md`），避免把路径里的 `R2` / `V2` 当成悬空引用。
- `extra`：把指定路径（文件或目录）加入检查 3 与检查 9 的扫描范围。
- 路径不存在时 `main()` 打印错误并返回 2。

- [ ] **Step 1: 写失败测试**

```python
MODIFIED_OK = (
    "## 0. 书写规则\n\n## 未处理的变更 / 删除\n\n"
    "### R1.2 — 范围收窄\n\n"
    "- **类型**：修改\n"
    "- **变更内容（新要求）**：只支持 PNG。\n"
    "- **原行为**：支持全部图片。\n"
    "- **待处理实现位置**：`src/app.py`\n"
    "- **记录日期**：2026-12-05\n"
)
VISUAL_MIN = "## 目录\n\n- [0. 文档说明](#0-文档说明)\n- [1. 设计理念与风格](#1-设计理念与风格)\n\n## 0. 文档说明\n\n## 1. 设计理念与风格\n"


def _base(tmp_path: Path) -> None:
    _minimal(tmp_path)
    _write(tmp_path, "src/app.py", "# 见 R1.1\n")


def test_modified_entry_missing_field_reported(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "docs/requirements-modified.md", MODIFIED_OK.replace("- **待处理实现位置**：`src/app.py`\n", ""))
    assert any("待处理实现位置" in p.message for p in mod.check(tmp_path))


def test_modified_entry_type_must_be_modify_or_delete(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "docs/requirements-modified.md", MODIFIED_OK.replace("**类型**：修改", "**类型**：重写"))
    assert any("类型" in p.message for p in mod.check(tmp_path))


def test_modified_modify_requires_existing_id(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "docs/requirements-modified.md", MODIFIED_OK.replace("### R1.2 —", "### R6.6 —"))
    assert any("R6.6" in p.message for p in mod.check(tmp_path))


def test_modified_delete_exempts_id_existence(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "docs/requirements-modified.md", MODIFIED_OK.replace("### R1.2 —", "### R6.6 —").replace("**类型**：修改", "**类型**：删除"))
    assert mod.check(tmp_path) == []


def test_backticked_path_missing_reported(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "AGENTS.md", "见 `src/missing.py`。\n")
    assert any("src/missing.py" in p.message for p in mod.check(tmp_path))


def test_bare_token_without_slash_skipped(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "AGENTS.md", "运行 `bash`，说明见 `README.md`。\n")
    assert mod.check(tmp_path) == []


def test_optional_doc_token_skipped(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "AGENTS.md", "可选清单：`docs/smoke-checklist.md`。\n")
    assert mod.check(tmp_path) == []


def test_extra_roots_and_allowlist(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _base(tmp_path)
    _write(tmp_path, "src/pkg/core/scan.py", "")
    _write(tmp_path, "AGENTS.md", "见 `core/scan.py` 与 `docs/legacy/old.md`。\n")
    assert len(mod.check(tmp_path)) == 2
    monkeypatch.setattr(mod, "EXTRA_ROOTS", ("src/pkg",))
    monkeypatch.setattr(mod, "ALLOWLIST", frozenset({"docs/legacy/old.md"}))
    assert mod.check(tmp_path) == []


def test_visual_pair_missing_status_reported(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "docs/visual-design.md", VISUAL_MIN)
    assert any("visual-design-status.md" in p.message for p in mod.check(tmp_path))


def test_no_visual_flag_skips(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "docs/visual-design.md", VISUAL_MIN)
    assert mod.check(tmp_path, visual=False) == []


def test_archive_dir_not_scanned(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "docs/archive/old.md", "见 R9.9。\n")
    assert mod.check(tmp_path) == []


def test_sources_flag_scans_code(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "src/other.py", "# 见 R9.9\n")
    assert mod.check(tmp_path) == []
    assert any(p.path == "src/other.py" and "R9.9" in p.message for p in mod.check(tmp_path, sources=(".py",)))


def test_empty_requirements_reported(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "docs/requirements.md", "## 目录\n\n- [0. 文档说明](#0-文档说明)\n\n## 0. 文档说明\n\n### 0.1 目的\n")
    _write(tmp_path, "docs/requirements-status.md", "")
    assert any("叶子" in p.message or "空" in p.message for p in mod.check(tmp_path))


def test_extra_path_is_scanned(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "notes/todo.md", "见 R9.9。\n")
    assert mod.check(tmp_path) == []
    assert any(p.path.endswith("notes/todo.md") for p in mod.check(tmp_path, extra=("notes",)))
```

- [ ] **Step 2: 运行测试确认失败**

Run: `uv run --no-project --with pytest pytest -q tests/test_check_docs.py`
Expected: 新增测试 FAIL

- [ ] **Step 3: 实现检查 8–10 与三个扫描范围参数**

- [ ] **Step 4: 运行测试确认通过**

Run: `uv run --no-project --with pytest pytest -q tests/test_check_docs.py`
Expected: PASS

- [ ] **Step 5: 提交**（同上约束）

```bash
git add templates/check_docs.py tests/test_check_docs.py
git commit -m "feat(requirements-docs-init): 变更台账、路径、视觉成对检查与扫描开关"
```

---

### Task 4: fixtures 与端到端自测

**Files:**
- Create: `fixtures/good/`（最小合规项目）
- Create: `fixtures/bad/`（每条规则各违反一处）
- Modify: `tests/test_check_docs.py`

**Interfaces:**
- Consumes: Task 1–3 的 `templates/check_docs.py`。
- Produces: `fixtures/good/` 与 `fixtures/bad/` 两个静态目录树，测试用 `--root` 指向它们。

**fixtures/good/ 必须覆盖**

- `docs/requirements.md`：`## 目录` + `## 0. 文档说明`（含 `### 0.1`–`### 0.4`，0.2 里放示例 `R2.3` 验证豁免）+ `## 1. 产品概述`（`### 1.1`、`### 1.2`）。
- `docs/requirements-status.md`：`## 0. 书写规则` + R1.1 / R1.2 两条（一条 `⬜ 未开始`，一条 `✅ 已完成` 且验收为 `手工验收（2026-12-05 用户确认）`）。
- `docs/requirements-modified.md`：`## 0. 书写规则` + `## 未处理的变更 / 删除` + 一个 `类型：修改` 条目（ID 存在）+ 一个 `类型：删除` 条目（ID 不存在）。
- `docs/visual-design.md`（`## 目录` + `0.` + `1.`–`6.` 骨架，各卷标题下只有占位段落、无数字子节；V2 的 token 可执行实现写成含 `<>` 的占位，如 `` `<待填：token 实现路径>` ``）+ `docs/visual-design-status.md`（V1–V6 各一条状态）。
- `docs/smoke-checklist.md`：`## 目录` + `## 冒烟项`（条目引用 R1.1、R1.2）。
- `AGENTS.md`、`README.md`、一个源码文件 `src/app.py`（注释里引用 R1.1）。
- 至少一个带 `/` 的反引号路径指向真实存在的文件（如 `` `src/app.py` ``）。

**fixtures/bad/ 必须覆盖**（每条规则至少一处，每处违规用一个能唯一断言的标记）

| 规则 | 违规方式 | 断言标记 |
|---|---|---|
| 1 TOC | `docs/requirements.md` 的目录少列一个二级标题 | `目录` |
| 2 重复节号 | `docs/visual-design.md` 里 `### 1.1` 出现两次 | `重复` |
| 3 悬空引用 | `AGENTS.md` 写 `R9.9` | `R9.9` |
| 4 叶子缺状态 | `requirements.md` 有 `1.2`，台账里没有 | `R1.2` |
| 5 台账 ID 不存在 | 台账里有 `R7.7` | `R7.7` |
| 6 非法状态值 | 台账里写 `✔ 完成` | `✔ 完成` |
| 7 手工验收缺确认 | 台账某条 `验收：手工验收` 无「用户确认」 | `用户确认` |
| 8a 变更条目缺字段 | `### R1.1 — …` 条目缺 `待处理实现位置` | `待处理实现位置` |
| 8b 修改但 ID 不存在 | `### R6.6 — …` 且 `类型：修改` | `R6.6` |
| 9 路径不存在 | `AGENTS.md` 提到 `` `src/missing.py` ``（放在仍参与路径检查的文件里，不要放进 `docs/requirements-modified.md`） | `src/missing.py` |
| 10 视觉未成对 | 只有 `docs/visual-design.md`，没有 `docs/visual-design-status.md` | `visual-design-status.md` |

重复节号放在 `visual-design.md`（而非 `requirements.md`），避免干扰需求侧的叶子 / 台账断言。

- [ ] **Step 1: 写 fixtures/good/ 与 fixtures/bad/**

按上面清单创建静态文件树。`bad` 里每处违规单独成文件或单独成段，保证断言能定位。

- [ ] **Step 2: 写端到端测试**

```python
def test_good_fixture_passes() -> None:
    assert mod.check(SKILL_DIR / "fixtures" / "good") == []


def test_good_fixture_passes_with_sources() -> None:
    assert mod.check(SKILL_DIR / "fixtures" / "good", sources=(".py",)) == []


EXPECTED_BAD = (
    "目录", "重复", "R9.9", "R1.2", "R7.7", "✔ 完成",
    "用户确认", "待处理实现位置", "R6.6", "src/missing.py", "visual-design-status.md",
)


def test_bad_fixture_reports_every_rule() -> None:
    problems = mod.check(SKILL_DIR / "fixtures" / "bad")
    blob = "\n".join(f"{p.path}: {p.line}: {p.message}" for p in problems)
    for expected in EXPECTED_BAD:
        assert expected in blob, expected


def test_bad_fixture_cli_exit_code() -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(SKILL_DIR / "fixtures" / "bad")],
        capture_output=True, text=True,
    )
    assert result.returncode == 1
```

- [ ] **Step 3: 运行测试确认失败**

Run: `uv run --no-project --with pytest pytest -q tests/test_check_docs.py`
Expected: FAIL（good 报错或 bad 漏报）

- [ ] **Step 4: 修到通过**

只允许改脚本或 fixture，不得放宽断言。修完后 good 必须零问题、bad 必须逐条报出。

- [ ] **Step 5: 运行全部测试**

Run: `uv run --no-project --with pytest pytest -q tests/test_check_docs.py`
Expected: PASS

- [ ] **Step 6: 提交**（同上约束）

```bash
git add fixtures tests/test_check_docs.py templates/check_docs.py
git commit -m "test(requirements-docs-init): good/bad fixtures 与端到端自测"
```

---

### Task 5: 文档模板

**Files:**
- Create: `templates/requirements.md`
- Create: `templates/requirements-status.md`
- Create: `templates/requirements-modified.md`
- Create: `templates/visual-design.md`
- Create: `templates/visual-design-status.md`
- Create: `templates/agents-docs-section.md`

**Interfaces:**
- Consumes: 设计文档 5.2 / 5.3 的约定；Task 1–3 的脚本（模板必须能通过脚本检查）。
- Produces: 六份模板文件；`templates/agents-docs-section.md` 是一节（以 `## 需求与文档规则` 开头），追加到项目 `AGENTS.md` 时不含一级标题。

**内容要求**

- `requirements.md`：`## 目录` + `## 0. 文档说明`（`0.1 目的与权威性`、`0.2 编号约定（节号即 ID）`、`0.3 术语表`、`0.4 书写规则`）+ `## 1. 产品概述`（`1.1 项目目标`、`1.2 范围与非目标`，正文用 `<待填：...>` 占位）。**不含任何附录**；`0.4` 明确写「逐条验收标准即该条需求本身，不另列验收清单；验收方式 / 证据记录在 `docs/requirements-status.md`」「端到端冒烟清单若需要，单独放 `docs/smoke-checklist.md`」。
- `requirements-status.md`：`## 0. 书写规则`（含五种状态取值、台账行格式、手工验收规则、只写当前有效状态）+ `## 1. 产品概述` 下 R1.1 / R1.2 两条 `⬜ 未开始`。**书写规则里不得出现字面的 `- **R…**` / `- **V…**` 示例条目行**（检查 4–7 会把它当成真实条目）；要举例就写字段说明，不要写完整条目行。验收字段必须用全角冒号 `验收：`，且「用户确认」要写在第一个 `；` 之前。
- `requirements-modified.md`：`## 0. 书写规则`（条目格式、字段清单、删除豁免说明、只留未处理项）+ `## 未处理的变更 / 删除` + `（无）`。
- `visual-design.md`：`## 目录` + `## 0. 文档说明`（`0.1 定位与权威性`、`0.2 编号约定（V-ID）`、`0.3 与需求文档 / 代码的关系`、`0.4 术语表`、`0.5 书写规则`）+ `## 1. 设计理念与风格` + `## 2. Design Tokens`（空表，表头 `Token | 值 | 用途`；写明「若项目有 token 的可执行实现，在此登记路径与校验方式（`` `<待填：token 实现路径>` ``）；没有则本表即唯一来源」）+ `## 3. 组件规范` + `## 4. 界面规则` + `## 5. 实现约束` + `## 6. 新增 UI 检查清单`。1–6 每个卷标题下只放 `<待填>` 占位段落、**不建数字子节**——这样卷标题本身就是叶子。
- `visual-design-status.md`：`## 0. 书写规则` + `## 1.`–`## 6.` 各卷标题下一条 `- **V<卷号> <卷标题>** —— ⬜ 未开始；实现 —；验收 —。`（因为卷标题是叶子，检查 4 要求它们都有状态条目）。
- `agents-docs-section.md`：四组规则——文档修改原则、需求与文档规则（When→Then + 文档清单 + 书写规则入口 + 可选冒烟清单规则）、视觉设计规则（标注「仅当项目有 UI 时保留本组」）、代码注释规则（数量控制到最少；允许用 R-ID / V-ID 标注来源）。文档清单只列受管文件，不列 `README.md`（可用一句「`README.md` 不是权威文件」带过，且不写成反引号路径）。可选冒烟清单规则里可以直接用反引号写 `docs/smoke-checklist.md`——脚本对 `OPTIONAL_DOCS` 里的 token 跳过路径检查。

- [ ] **Step 1: 写六份模板**

- [ ] **Step 2: 用脚本验证模板本身合规**

把 `templates/` 下五份文档复制到临时目录 `docs/`（`requirements.md`、`requirements-status.md`、`requirements-modified.md`、`visual-design.md`、`visual-design-status.md`），`agents-docs-section.md` 复制为 `AGENTS.md`，另建 `src/app.py` 占位文件，然后运行：

Run: `uv run templates/check_docs.py --root <临时目录>`
Expected: `OK: 文档检查通过`，退出码 0

- [ ] **Step 3: 修到通过**

- [ ] **Step 4: 提交**（同上约束）

```bash
git add templates
git commit -m "feat(requirements-docs-init): 文档与 AGENTS 追加节模板"
```

---

### Task 6: SKILL.md

**Files:**
- Create: `SKILL.md`

**Interfaces:**
- Consumes: Task 5 的模板文件名与占位约定；Task 1–3 的脚本 CLI。
- Produces: `SKILL.md`，frontmatter 含 `name: requirements-docs-init` 与 `description`。

**内容要求**

- frontmatter `description`：说明「为项目初始化 / 搭建需求文档体系（需求权威文档 + 状态台账 + 未落地变更台账 + 可选视觉设计层 + AI 规则 + 检查脚本）」，触发条件写「用户显式要求初始化 / 搭建 / 套用这套文档结构时」，并明确「不在新项目里自动触发；不用于迁移已有散乱文档」。
- 初始化流程七步（与设计 5.5 一致）：确认目标目录与项目名 → 扫描已有 `AGENTS.md` / `CLAUDE.md` / `docs/` / `tools/` → 问有没有 UI → 问项目一句话目标并起草 `1. 产品概述` 交用户确认 → 复制裁剪模板并追加 `AGENTS.md` 一节 → 跑 `uv run tools/check_docs.py` 修到通过 → 报告生成清单与后续用法。
- **幂等与重入规则**：缺什么补什么；已存在文件绝不覆盖、只报告；`AGENTS.md` 已有「需求与文档规则」一节则跳过追加；模板升级后不自动刷新已生成文件，只提示差异。
- **禁止翻译结构 token**：逐项列出 Global Constraints 里的结构 token 清单，并写「即使用户用其他语言沟通，这些 token 保持中文原样，只改写其余措辞」。
- **视觉层裁剪规则**：无 UI 时不生成 `visual-design*.md`，并从追加节里删掉视觉设计规则整组。
- **冒烟清单**：不生成 `docs/smoke-checklist.md`；仅在用户明确要求时单独创建，条目引用 R-ID。
- 明确「不生成 `README.md`、不生成 `docs/superpowers/`」。

- [ ] **Step 1: 写 SKILL.md**

- [ ] **Step 2: 自检禁止翻译清单是否写全**

Run: `grep -c -e '## 目录' -e '✅ 已完成' -e '🚧 部分完成' -e '⬜ 未开始' -e '❓ 需求未明确' -e '⛔ 暂不做' -e '实现' -e '验收' -e '备注' -e '类型' -e '变更内容' -e '原行为' -e '待处理实现位置' -e '记录日期' -e '手工' -e '用户确认' SKILL.md`
Expected: 输出数字 ≥ 1（每项都出现；逐项核对不要漏）

- [ ] **Step 3: 提交**（同上约束）

```bash
git add SKILL.md
git commit -m "feat(requirements-docs-init): SKILL.md 初始化流程"
```

---

### Task 7: 真实空目录演练与验收

**Files:**
- Create: `/tmp/opencode/rd-init-drill/`（演练用，不进仓库）

**Interfaces:**
- Consumes: Task 1–6 的全部产物。
- Produces: 一份演练记录（生成文件清单、脚本输出、幂等验证结果），作为验收证据。

- [ ] **Step 1: 建两个演练目录**

`/tmp/opencode/rd-init-drill/with-ui/`（空目录）与 `/tmp/opencode/rd-init-drill/no-ui/`（预先放一个 `AGENTS.md`，内容为一行 `# 我的项目`）。

- [ ] **Step 2: 按 SKILL.md 手工走一遍两个目录**

对 `with-ui`：生成全部文件（含视觉层）。对 `no-ui`：不生成 `visual-design*.md`，`AGENTS.md` 追加一节且原有那一行保持不变（追加前记录 `sha256sum`，追加后确认原行仍在）。

- [ ] **Step 3: 跑脚本**

Run: `uv run tools/check_docs.py`（在各自演练目录内）
Expected: 两个目录都输出 `OK: 文档检查通过`，退出码 0

- [ ] **Step 4: 验证幂等**

记录 `find . -type f | sort | xargs sha256sum` 的输出，再按 SKILL.md 重跑一遍初始化（此时所有文件已存在），再记录一次。
Expected: 两次输出完全一致；流程报告「已存在，跳过」而不是改写。

- [ ] **Step 5: 验证部分初始化**

新建 `/tmp/opencode/rd-init-drill/partial/`，只放一个 `docs/requirements.md`（内容任意），重跑初始化。
Expected: 该文件 checksum 不变；缺失的文件被补齐；脚本最终通过。

- [ ] **Step 6: 汇总验收报告**

报告：两个演练目录的生成文件清单、脚本输出、幂等与部分初始化的 checksum 对比结果；并列出 skill 目录最终结构。

- [ ] **Step 7: 提交**（同上约束）

```bash
git add -A
git commit -m "chore(requirements-docs-init): 演练验收记录"
```

---

## 自检记录

- 规格覆盖：设计 5.1 目录结构（Task 1–6）、5.2 生成物清单（Task 5、6、7）、5.3 ID 与台账约定（Task 2、3、5）、5.4 十一项检查与扫描范围（Task 1–3）、5.5 流程与幂等（Task 6、7）、5.6 脚本自测（Task 4）、第 3 节约束（Global Constraints + Task 5/6）、第 7 节 pviewer 迁移（不在范围）。
- 超出设计清单的两处补充（设计已声明清单是下限）：检查 2「同一文档内节号不得重复」（设计已列）、检查 0「三份核心文档必须存在」（已同步回设计文档 5.4）。
- Review Focus 五条分别钉在 Task 2（跨行台账）、Task 3（归档目录不扫 / `--sources`）、Task 6（禁止翻译清单）、Task 7（幂等与部分初始化）。
- 签名一致性：`Problem` / `Heading` / `StatusEntry` / `missing_required_docs()` / `check()` / `main()` 在 Task 1 定义，Task 2–4 只消费不改名。
- 视觉模板的一个坑已修正：卷标题下没有数字子节时，卷标题本身就是叶子，必须在视觉台账里有对应条目（Task 5 与 `fixtures/good/` 都按此写）。

---
name: requirements-docs-init
description: >
  为项目初始化 / 搭建需求文档体系：需求权威文档（docs/requirements.md）+ 状态台账
  （docs/requirements-status.md）+ 未落地变更台账（docs/requirements-modified.md）
  + 可选视觉设计层（docs/visual-design.md / docs/visual-design-status.md）+ AI 规则
  （追加到 AGENTS.md / CLAUDE.md）+ 独立检查脚本（tools/check_docs.py）。与编程语言无关。
  只在用户显式要求「初始化 / 搭建 / 套用这套文档结构」时使用，例如「给这个项目搭一套需求文档体系」
  「初始化需求文档和状态台账」「按 pviewer 那套文档规则来」。
  不在新项目里自动触发；不用于迁移 / 整理项目里已有的散乱文档；不用于编写或修改需求内容本身。
---

# requirements-docs-init

把本 skill 的模板复制进目标项目，生成一套自洽的需求文档体系、AI 规则与检查脚本，并把检查脚本跑通。
只生成结构与规则，不替用户编写需求内容。

## 模板与目标路径

模板在 `~/.config/opencode/skills/requirements-docs-init/templates/`。Markdown 模板逐个读取、按下面规则裁剪后写入目标项目；`check_docs.py` 直接复制，不要读进上下文再重写。`docs/` 与 `tools/` 目录不存在就创建。

| 模板 | 目标路径 | 何时生成 |
|---|---|---|
| `requirements.md` | `docs/requirements.md` | 总是 |
| `requirements-status.md` | `docs/requirements-status.md` | 总是 |
| `requirements-modified.md` | `docs/requirements-modified.md` | 总是 |
| `visual-design.md` | `docs/visual-design.md` | 仅当项目有 UI |
| `visual-design-status.md` | `docs/visual-design-status.md` | 仅当项目有 UI |
| `check_docs.py` | `tools/check_docs.py` | 总是，**必须**，原样复制不改动 |
| `agents-docs-section.md` | 追加到项目的 `AGENTS.md`（或 `CLAUDE.md`） | 总是 |

`tools/check_docs.py` 不能省：追加节里的规则用反引号引用 `tools/check_docs.py`，而检查脚本会校验反引号路径必须真实存在。跳过这一步，新项目第一次自检就会失败。

## 初始化流程

1. **确认目标**：目标目录（默认当前工作目录）与项目名。模板里没有项目名占位，项目名只用于向用户报告。
2. **扫描现状**：`AGENTS.md` / `CLAUDE.md` / `docs/` / `tools/` 是否已存在，把现状告诉用户。
3. **问有没有 UI**：决定是否生成视觉设计层。
4. **问项目一句话目标**：据此起草 `1. 产品概述` 的 `1.1 项目目标` 与 `1.2 范围与非目标`，**交用户确认后**才写入。模板只带 `1. 产品概述` 这一卷，后续分卷由用户以后自己补；用户若在初始化时就要加初始分卷，按下面「加卷三处同步」执行。
   用户在同一轮里已经说明的事（有没有 UI、项目目标）不必再问一遍。
5. **复制并裁剪模板、追加 `AGENTS.md` 一节**：见下面两节。
6. **自检**：在项目根跑 `uv run tools/check_docs.py`，把问题修到退出码 0。详见「第 6 步」。
7. **报告**：生成了哪些文件、哪些已存在所以没覆盖、以及后续用法——
   - 新增需求 → 写 `docs/requirements.md`，并在 `docs/requirements-status.md` 记一行状态（通常 `⬜ 未开始`）。
   - 修改 / 删除需求 → 先改 `docs/requirements.md`，再在 `docs/requirements-modified.md` 登记条目。
   - 验收 → 只改 `docs/requirements-status.md` 对应行的「验收」字段。
   - 改过受管文档或 `AGENTS.md` 之后 → 再跑 `uv run tools/check_docs.py`。

### 第 5 步：复制与裁剪

对下面每个目标文件：**已存在就跳过——不裁剪、不写入**，只在报告里列出；只有不存在的才按下面的规则生成。

- `docs/requirements.md`：复制模板，把 `1.1` / `1.2` 的 `<待填：…>` 换成第 4 步确认过的内容。其余 `<待填：…>`（如 `0.3 术语表`）原样保留，或按模板自己的提示写「（暂无）」。
- `docs/requirements-status.md`：原样复制（已含 R1.1 / R1.2 两行 `⬜ 未开始`）。
- `docs/requirements-modified.md`：原样复制（「未处理的变更 / 删除」下面是「（无）」）。
- 有 UI：再复制两份视觉模板，各卷 `<待填：…>` 原样保留。无 UI：两份都不生成。
- `tools/check_docs.py`：用 `cp` 原样复制到 `tools/check_docs.py`，一个字节都不改。

**加卷三处同步**（以后往 `docs/requirements.md` 加分卷 / 分节时必须一起做）：

1. `docs/requirements.md` 加二级标题与正文；
2. 同一文件的 `## 目录` 加上对应条目，格式必须是 `- [<二级标题原文，含节号>](#<锚点>)`：方括号里的文字与二级标题逐字相同（含节号），顺序也与二级标题完全一致；锚点本身不校验；
3. `docs/requirements-status.md` 为每个新叶子节加一行 `- **R<节号> <标题>** —— ⬜ 未开始；实现 —；验收 —。`

漏任何一处，检查脚本会报「目录与二级标题不一致」或「叶子节缺少状态条目」；把非 `0.` 卷删光还会报「需求文档不得为空」。视觉层加卷同理：`docs/visual-design.md` 的 `## 目录` 加条目，`docs/visual-design-status.md` 加 `V<节号>` 行。

### 第 5 步：追加 `AGENTS.md` 一节

追加内容来自 `agents-docs-section.md`，先按有没有 UI 裁剪：

- **无 UI**：整组删除「### 视觉设计规则」（从该三级标题到下一个三级标题「### 代码注释规则」之前）；再删除每一行带「（仅当项目有 UI 时保留本行）」标记的行（触发规则里 UI / 视觉 / 交互那条、文档清单两条、书写规则入口两条）。
- **有 UI**：保留该组与这些行，但删掉行尾的「（仅当项目有 UI 时保留本行）」标记文字，句子本身与句号留着。
- 两种情况都要整行删掉「### 视觉设计规则」标题下那句括号说明。裁剪后追加节里不应再出现「仅当项目有 UI 时保留」，删行留下的连续空行压成一个空行。

写到哪里：

- 已有 `AGENTS.md` → 追加到它末尾（前面空一行）；`AGENTS.md` 与 `CLAUDE.md` 都有 → 也只追加到 `AGENTS.md`。
- 只有 `CLAUDE.md` → 追加到 `CLAUDE.md`，并把追加节里出现的 `AGENTS.md` 字样改成 `CLAUDE.md`，让规则指向真实存在的文件。
- 两者都没有 → 新建 `AGENTS.md`：先写 `# AGENTS.md`，再接追加节。
- 目标文件里已有「需求与文档规则」一节 → 跳过追加，只报告。
- 绝不重写或改动已有内容。

### 第 6 步：自检

在项目根跑 `uv run tools/check_docs.py`（脚本只读，不改任何文件；默认以自己所在目录的上一级为项目根，放在 `tools/` 下即项目根）。`uv run` 是文档写法；项目里没有 `uv` 时 `python3 tools/check_docs.py` 等价（脚本只用标准库，没有第三方依赖）。把报出的问题修到退出码 0；**但问题如果出在本次没有创建 / 追加的文件里，就停下来报告给用户，绝不为让检查变绿而改写已有内容**——这一条优先于「修到退出码 0」。

- 只修本次生成 / 追加的内容。报在项目已有文件里的问题告诉用户，不要擅自改写。
- 无 UI 项目不生成视觉文件时，视觉层的成对检查与台账检查自动跳过，照常跑不带参数的命令；但项目已有文件（`README.md` / `AGENTS.md` / `CLAUDE.md` 等）里的 `V<数字>` 引用仍会报「引用不可解析」，`--no-visual` 连这些也一并跳过。
- 其他参数按需用：`--root PATH` 显式指定项目根；`--sources py,ts` 额外扫描源码里的 R-ID / V-ID 引用（默认关闭）；`--extra PATH` 追加扫描目标；`--no-visual` 跳过视觉层。

## 幂等与重入

- 流程可重复执行：缺什么补什么。
- 已存在的文件（`docs/` 下三份核心文档、视觉两份、`tools/check_docs.py`、`AGENTS.md` / `CLAUDE.md` 的已有内容）**绝不覆盖**，只报告路径，由用户决定。
- 模板升级后**不自动刷新**已生成的文件（包括 `tools/check_docs.py`），只提示差异，由用户决定要不要更新。

## 禁止翻译的结构 token

检查脚本只认中文结构 token。即使用户用其他语言沟通，下列 token 保持中文原样，只改写模板里其余措辞：

- 目录标题：`## 目录`
- 状态取值（固定五种）：`✅ 已完成`、`🚧 部分完成`、`⬜ 未开始`、`❓ 需求未明确`、`⛔ 暂不做`
- 状态台账字段名：`实现`、`验收`、`备注`
- 变更台账字段名：`类型`、`变更内容`、`原行为`、`待处理实现位置`、`记录日期`
- 变更台账 `类型` 字段的取值（固定两种）：`修改`、`删除`
- 验收相关字样：`手工`、`用户确认`

台账保持模板的一行式列表格式，不要改成表格；`验收：` 用全角冒号。ID 写法（`R2.3` / `V3.6`）也保持原样。

## 不生成的东西

- `README.md`（不是权威文件，由项目自己写）。
- `docs/smoke-checklist.md`：只有用户明确要求时才单独创建，条目引用 R-ID、不复述需求细节。
- `docs/superpowers/` 或任何归档目录。
- CI 配置、测试、源码：只生成上表列出的文件。

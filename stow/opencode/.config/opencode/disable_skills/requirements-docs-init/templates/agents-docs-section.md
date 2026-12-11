## 需求与文档规则

本节规定文档体系的权威来源与改动纪律。

### 文档修改原则

- 当文档节号 / ID 发生修改、拆分、合并或删除时 → 先搜索全仓库引用，再同步更新所有引用处（需求文档、视觉文档、状态台账、变更台账、`AGENTS.md`、代码注释、测试注释），不得留下悬空引用。
- 优先保持 ID 稳定：新增内容追加到相关分卷末尾或新增节，避免大规模重排。
- 被删除 / 合并的 ID 不复用，避免旧引用指向新含义。
- 修改文档前先确认当前权威来源：不在多个文档里保留互相冲突的旧描述；冲突时按各自权威域处理。

### 需求与文档规则（When → Then）

**触发规则**

- 当新增 / 修改任何文档时 → 先读该文档的「书写规则」并按之执行。
- 当用户提出更改或新增需求时 → 先与用户确认，然后更新 `docs/requirements.md`，再做其他事。
- 当需求变更涉及 UI / 视觉 / 交互时 → 同步检查或更新 `docs/visual-design.md` 与 `docs/visual-design-status.md`（仅当项目有 UI 时保留本行）。
- 当设计文档 / 实施计划 / 代码注释等与 `docs/requirements.md` 冲突时 → 不擅自二选一；先识别冲突并判断更新哪一方；改 `docs/requirements.md` 需征得用户同意。
- 当需求被修改或删除时 → 先更新 `docs/requirements.md`（直接写修改后的最终描述，不保留旧描述、不写过程说明），再在 `docs/requirements-modified.md` 登记条目（未处理）。
- 当在 `docs/requirements.md` / `docs/requirements-status.md` 记录需求或状态时 → 只写当前有效的描述与状态；变更历程只写进 `docs/requirements-modified.md`（未处理时）或交由 git 历史。
- 当某需求的「验收」为手工验收、且代码已实现时 → 不得直接标 `✅ 已完成`，也不得从 `docs/requirements-modified.md` 移除该条目；先向用户请求手工验收，用户明确确认后才执行这两步。
- 当代码实现达到变更要求并验收后 → 从 `docs/requirements-modified.md` 移除该条目，并在 `docs/requirements-status.md` 把对应需求标为 `✅ 已完成`。
- 当新增需求（非变更 / 删除）时 → 直接记入 `docs/requirements-status.md`（通常为 `⬜ 未开始`）。
- 当需求已确认要保留、但细节 / 验收标准一时无法想清楚而决定搁置时 → 在 `docs/requirements-status.md` 记为 `❓ 需求未明确`；细节澄清后改为 `⬜ 未开始`。
- 当需要查需求实现状态时 → 只看 `docs/requirements-status.md`；当需要查尚未落地的改动时 → 只看 `docs/requirements-modified.md`。
- 当台账与代码 / 验收不一致时 → 以代码 / 验收为准，并修正台账。
- 当需要记录 / 更新某条需求的验收方式 / 证据时 → 写进 `docs/requirements-status.md` 对应条目的「验收」字段；验收标准以 `docs/requirements.md` 对应需求本身为准。
- 当修改 `docs/` 下的受管文档或 `AGENTS.md` 之后 → 运行检查脚本 `tools/check_docs.py`（`uv run tools/check_docs.py`），把报出的问题修到退出码 0。

**文档清单**

- `docs/requirements.md` —— 功能需求，权威来源，只写需求不写状态。
- `docs/requirements-status.md` —— 每条需求的实现状态（唯一来源）。
- `docs/requirements-modified.md` —— 已发生但尚未落到代码的需求变更 / 删除（只留未处理项）。
- `docs/visual-design.md` —— 视觉设计系统，V-ID 权威来源（仅当项目有 UI 时保留本行）。
- `docs/visual-design-status.md` —— 每条 V-ID 的实现状态（唯一来源）（仅当项目有 UI 时保留本行）。
- `docs/smoke-checklist.md` —— 可选的端到端冒烟清单（需要时创建）。
- README.md 不是权威文件，按当前项目情况说明项目概况与用法。

**书写规则入口**

- `docs/requirements.md` —— 0.4 书写规则
- `docs/requirements-status.md` —— 0. 书写规则
- `docs/requirements-modified.md` —— 0. 书写规则
- `docs/visual-design.md` —— 0.5 书写规则（仅当项目有 UI 时保留本行）
- `docs/visual-design-status.md` —— 0. 书写规则（仅当项目有 UI 时保留本行）

**可选的端到端冒烟清单**

- 当项目需要端到端冒烟清单时 → 单独建 `docs/smoke-checklist.md`，不放进 `docs/requirements.md`；条目引用 R-ID、不复述需求细节。
- 当端到端核心路径发生变化时 → 更新 `docs/smoke-checklist.md`。

### 视觉设计规则

（仅当项目有 UI 时保留本组；没有 UI 时整组删除，并删除其他各处标注「仅当项目有 UI 时保留」的行。）

- 定位与权威：用户能做什么、看到什么行为 / 结果以 `docs/requirements.md` 为准；UI 为什么长这样、统一理念与风格、精确值 / 组件 / 界面以 `docs/visual-design.md` 为准。
- 当用户提出更改或新增视觉设计规则时 → 先与用户确认，然后更新 `docs/visual-design.md`，再做其他事。
- 当新增 / 修改任何 UI（组件、token、图标、动效、布局）时 → 先读 `docs/visual-design.md`，按其「新增 UI 检查清单」执行；完成后更新 `docs/visual-design-status.md` 对应 V-ID。
- 当视觉设计规则与 `docs/requirements.md` 冲突时 → 不擅自二选一；先判断属于「产品 / 交互 / 用户可感知结果」还是「视觉设计系统 / 精确实现」；跨层冲突须向用户确认。
- 当需要修改视觉设计规则（理念、风格、token、组件、界面布局、动效）时 → 先与用户确认，再更新 `docs/visual-design.md`；代码、文档、测试必须同步，不得只改一边。
- 代码里不写裸的颜色 / 字号等精确值：统一引用 `docs/visual-design.md` 登记的 token。
- 当视觉条目的验收为手工验收、且代码已实现时 → 不得直接标 `✅ 已完成`；先向用户请求手工验收，用户明确确认后才能标 `✅ 已完成`。
- 当需要查视觉实现状态时 → 只看 `docs/visual-design-status.md`。
- 当视觉设计文档与代码不一致时 → 先确认是实现错误还是文档错误；实现符合已确认设计时修正文档，否则修代码，不得把代码 bug 固化成规范。

### 代码注释规则

- 数量严格控制到最少：默认不写注释，只在确有必要时才写。
- 只允许两类注释：**重要注释**（关键设计决策、非显而易见的约束 / 陷阱 / 副作用）与**难以通过局部代码上下文推断的注释**（如需求来源 R-ID、视觉规则来源 V-ID、外部协议或硬件怪癖等）。
- 不写复述代码本身、显而易见、或可由命名与上下文直接推断的注释。
- 代码变更时同步更新或删除受影响的注释，避免注释与代码脱节；能用代码表达清楚的，优先改代码而不是加注释。

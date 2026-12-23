# AGENTS.md

## Python

- 所有 Python 操作（包括临时脚本、一次性检查、图片处理）都通过 uv 完成：环境 `uv init` / `uv sync`，依赖 `uv add` / `uv remove`，运行 `uv run ...`，一次性工具 `uvx`。
- 用 `uv run basedpyright` 检查代码，用 `uv run pytest` 运行测试。
- 拿不准的用法查 `uv <子命令> --help`。

## 工具

- `webfetch` 返回 `unknown` / TLS 错误时：普通网页先用 `https://r.jina.ai/<url>` 重试；PDF 用 `curl -L` 下载后用 `pdftotext -layout` 提取；同一域名不要连续盲试超过两次。

## 交流

- 与用户交谈用中文。

## Git 与工作区

- 开工前先看 `git status`。工作区有无关的既有未提交改动时，先确认归属并隔离：提交只包含本次改动，不得把既有改动卷进本次功能 commit；需要基线时先把既有改动单独提交，并以该基线 commit 作为 review 的 fixed point。

## 流程边界

- 需求 / 方案 grill 或讨论到「达成共识 / 确认」为止。确认后**停在这里汇报共识**，不得自动开始代码实施：不要写实现代码、不要改测试、不要提交 commit、不要自动接 `tdd` / `implement` / `to-spec` / `to-tickets` 等后续流程。
- 必须等用户**明确发号施令**（如说「开始实现」「用 implement」「写 spec」）才进入实施阶段；「对 / 确认 / 就这样」只是对方案的确认，不是开始实施的指令。
- 例外：项目自身规则要求的确认后自动动作（如更新 `docs/requirements.md`、状态台账等文档）照常执行，不受本条限制；本条只拦代码实施。
- 除非用户明确指示修改skill，否则决不改动skill内容。如有需要可以修改项目内AGENTS.md作为项目内系统提示词。

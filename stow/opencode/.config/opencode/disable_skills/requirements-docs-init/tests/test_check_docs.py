from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "templates" / "check_docs.py"
SKILL_DIR = SCRIPT.parents[1]


def _load(path: Path, monkeypatch: pytest.MonkeyPatch | None = None) -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_docs", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # dataclass + from __future__ import annotations 需要模块已在 sys.modules 里；
    # 测试内加载的副本交给 monkeypatch 登记，测试结束即还原，不留给后续测试
    if monkeypatch is None:
        sys.modules[spec.name] = module
    else:
        monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


mod = _load(SCRIPT)

REQ = "## 目录\n\n- [0. 文档说明](#0-文档说明)\n- [1. 产品概述](#1-产品概述)\n\n## 0. 文档说明\n\n### 0.1 目的\n\n## 1. 产品概述\n\n### 1.1 目标\n\n### 1.2 范围\n"
TOC_ENTRIES = "- [0. 文档说明](#0-文档说明)\n- [1. 产品概述](#1-产品概述)"
OK_STATUS = "- **R1.1 目标** —— ⬜ 未开始；实现 —；验收 —。\n- **R1.2 范围** —— ⬜ 未开始；实现 —；验收 —。\n"
MODIFIED_EMPTY = "## 0. 书写规则\n\n## 未处理的变更 / 删除\n\n（无）\n"


def _write(root: Path, name: str, text: str) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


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


@pytest.mark.parametrize(
    "entries",
    [
        "- [0. 文档说明](#0-文档说明)   \n- [1. 产品概述](#1-产品概述)   ",
        "  - [0. 文档说明](#0-文档说明)\n  - [1. 产品概述](#1-产品概述)",
        "* [0. 文档说明](#0-文档说明)\n* [1. 产品概述](#1-产品概述)",
        "+ [0. 文档说明](#0-文档说明)\n+ [1. 产品概述](#1-产品概述)",
    ],
    ids=["trailing-space", "indent", "star", "plus"],
)
def test_toc_entry_variants_accepted(tmp_path: Path, entries: str) -> None:
    _minimal(tmp_path)
    _write(tmp_path, "docs/requirements.md", REQ.replace(TOC_ENTRIES, entries))
    assert mod.check(tmp_path) == []


def test_toc_entry_with_empty_anchor_reported_as_unrecognized(tmp_path: Path) -> None:
    # 条目在目录里但没被识别：必须说「无法识别」，不能只说目录项「（缺失）」
    _minimal(tmp_path)
    _write(tmp_path, "docs/requirements.md", REQ.replace("- [1. 产品概述](#1-产品概述)", "- [1. 产品概述](#)"))
    problems = mod.check(tmp_path)
    assert any(p.path == "docs/requirements.md" and "无法识别" in p.message and "(#)" in p.message for p in problems)
    assert not any("不一致" in p.message for p in problems)


def test_toc_prose_bullet_ignored(tmp_path: Path) -> None:
    # 目录区块里的说明性列表不是条目，不该报「无法识别」
    _minimal(tmp_path)
    _write(tmp_path, "docs/requirements.md", REQ.replace(TOC_ENTRIES, TOC_ENTRIES + "\n- 说明：本目录按主题分组"))
    assert mod.check(tmp_path) == []


def test_toc_indented_sub_entry_ignored_for_comparison(tmp_path: Path) -> None:
    # 与顶级条目相比缩进的条目是子条目，只与 H2 比对顶级条目
    _minimal(tmp_path)
    _write(tmp_path, "docs/requirements.md", REQ.replace(TOC_ENTRIES, TOC_ENTRIES + "\n  - [1.1 目标](#1-1-目标)"))
    assert mod.check(tmp_path) == []


def test_duplicate_section_number_reported(tmp_path: Path) -> None:
    _minimal(tmp_path)
    _write(tmp_path, "docs/requirements.md", REQ + "\n### 1.1 重复的节\n")
    assert any("1.1" in p.message and p.line > 0 for p in mod.check(tmp_path))


def test_no_visual_skips_visual_design_docs(tmp_path: Path) -> None:
    _minimal(tmp_path)
    _write(tmp_path, "docs/visual-design.md", "## 目录\n\n- [1. 旧标题](#1-旧标题)\n\n## 1. 设计理念与风格\n")
    assert any(p.path == "docs/visual-design.md" for p in mod.check(tmp_path))
    assert mod.check(tmp_path, visual=False) == []


def test_headings_and_leaves() -> None:
    text = "## 0. 文档说明\n\n### 0.1 目的\n\n## 1. 产品概述\n\n### 1.1 目标\n\n### 1.1.1 细则\n"
    assert [h.number for h in mod.headings(text)] == ["0", "0.1", "1", "1.1", "1.1.1"]
    assert mod.leaf_numbers(mod.headings(text), ("0.",)) == {"1.1.1"}


def test_exempt_lines_covers_zero_volume() -> None:
    text = "## 0. 文档说明\n\n示例 R2.3\n\n## 1. 产品概述\n\n见 R2.3\n"
    assert mod.exempt_lines(text) == {1, 2, 3, 4}


def test_main_defaults_root_to_script_parent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # 脚本位于 <root>/tools/check_docs.py 时，不传 --root 也能找到项目根
    _minimal(tmp_path)
    copied = tmp_path / "tools" / "check_docs.py"
    copied.parent.mkdir(parents=True, exist_ok=True)
    copied.write_text(SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    assert _load(copied, monkeypatch).main([]) == 0
    assert "OK" in capsys.readouterr().out


def test_main_reports_problems_and_exits_one(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    expected = mod.missing_required_docs(tmp_path)
    assert mod.main(["--root", str(tmp_path)]) == 1
    assert capsys.readouterr().out.splitlines() == [f"{p.path}: {p.line}: {p.message}" for p in expected]


def test_missing_required_docs(tmp_path: Path) -> None:
    assert [p.path for p in mod.missing_required_docs(tmp_path)] == list(mod.REQUIRED_DOCS)
    for name in mod.REQUIRED_DOCS:
        _write(tmp_path, name, "## 0. 书写规则\n")
    assert mod.missing_required_docs(tmp_path) == []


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
    # 「台账 ID 在」是检查 5 独有的措辞；只断言 R7.7 会被检查 3 的「引用不可解析：R7.7」满足
    assert any(p.path == "docs/requirements-status.md" and "台账 ID 在" in p.message and "R7.7" in p.message for p in mod.check(tmp_path))


STATUS_EXAMPLE_ROW = "- **R9.9 示例行** —— ✅ 已完成；实现 —；验收：手工验收。\n"


def test_status_example_row_in_zero_volume_exempt(tmp_path: Path) -> None:
    # 台账 0. 卷正是写「一行式格式」示例的地方，示例行不参与任何台账检查
    _minimal(tmp_path)
    _write(
        tmp_path,
        "docs/requirements-status.md",
        "# 需求状态台账\n\n## 0. 书写规则\n\n" + STATUS_EXAMPLE_ROW + "\n## 1. 产品概述\n\n" + OK_STATUS,
    )
    assert mod.check(tmp_path) == []


def test_status_example_row_outside_zero_volume_reported(tmp_path: Path) -> None:
    _minimal(tmp_path)
    _write(
        tmp_path,
        "docs/requirements-status.md",
        "# 需求状态台账\n\n## 1. 产品概述\n\n" + STATUS_EXAMPLE_ROW + OK_STATUS,
    )
    messages = [p.message for p in mod.check(tmp_path)]
    assert any("台账 ID 在" in message and "R9.9" in message for message in messages)
    assert any("用户确认" in message and "R9.9" in message for message in messages)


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


def test_half_width_acceptance_colon_still_reported(tmp_path: Path) -> None:
    # 半角冒号不能让「手工验收」逃过检查 7
    _minimal(tmp_path)
    _write(
        tmp_path,
        "docs/requirements-status.md",
        OK_STATUS.replace("R1.1 目标** —— ⬜ 未开始；实现 —；验收 —。", "R1.1 目标** —— ✅ 已完成；实现 —；验收:手工验收"),
    )
    assert any("用户确认" in p.message for p in mod.check(tmp_path))


def test_half_width_acceptance_colon_with_confirmation_ok(tmp_path: Path) -> None:
    _minimal(tmp_path)
    _write(
        tmp_path,
        "docs/requirements-status.md",
        OK_STATUS.replace(
            "R1.1 目标** —— ⬜ 未开始；实现 —；验收 —。",
            "R1.1 目标** —— ✅ 已完成；实现 —；验收:手工验收（2026-12-05 用户确认）",
        ),
    )
    assert mod.check(tmp_path) == []


def test_half_width_acceptance_colon_parsed() -> None:
    text = (
        "- **R1.1 目标** —— ⬜ 未开始；验收:手工验收 备注：补充\n"
        "- **R1.2 范围** —— ⬜ 未开始；验收：手工验收（用户确认）\n"
    )
    assert [e.acceptance for e in mod.status_entries(text, "R")] == ["手工验收", "手工验收（用户确认）"]


def test_full_width_acceptance_field_wins_over_half_width(tmp_path: Path) -> None:
    # 标题里先出现的半角「验收:」不得顶替真正的全角「验收：」字段；只有半角时同样要报
    _minimal(tmp_path)
    _write(
        tmp_path,
        "docs/requirements-status.md",
        "- **R1.1 目标（验收:旧写法）** —— ✅ 已完成；实现 —；验收：手工验收\n"
        "- **R1.2 范围** —— ✅ 已完成；实现 —；验收:手工验收\n",
    )
    reported = [p.message for p in mod.check(tmp_path) if "用户确认" in p.message]
    assert any("R1.1" in message for message in reported)
    assert any("R1.2" in message for message in reported)


def test_missing_requirements_skips_dependent_checks(tmp_path: Path) -> None:
    # 权威文档缺失时由 missing_required_docs 报错，引用检查不刷屏
    _write(tmp_path, "AGENTS.md", "见 R1.1。\n")
    assert mod.check(tmp_path) == []


def test_incomplete_visual_layer_skips_status_checks(tmp_path: Path) -> None:
    _minimal(tmp_path)
    _write(tmp_path, "docs/visual-design.md", "## 目录\n\n- [1. 设计理念与风格](#1-设计理念与风格)\n\n## 1. 设计理念与风格\n")
    assert not any("V1" in p.message for p in mod.check(tmp_path))


def test_status_entries_parses_single_line_entries() -> None:
    text = (
        "- **R1.1 目标** —— ⬜ 未开始；实现 —；验收：单元测试。\n"
        "- **V1.1 风格** —— 🚧 部分完成；实现 —；验收：人工走查。\n"
    )
    assert [(e.prefix, e.number, e.title, e.status, e.acceptance, e.line) for e in mod.status_entries(text, "R")] == [
        ("R", "1.1", "目标", "⬜ 未开始", "单元测试。", 1),
    ]


def test_status_entries_parses_multiline_entry() -> None:
    text = (
        "- **R1.1 目标** —— ✅ 已完成；实现：`src/app.py`；\n"
        "  验收：手工验收（2026-12-05 用户确认）；备注：x\n"
        "- **R1.2 范围** —— ⬜ 未开始；实现 —；验收：单元测试。\n"
    )
    assert [(e.number, e.title, e.status, e.acceptance, e.line) for e in mod.status_entries(text, "R")] == [
        ("1.1", "目标", "✅ 已完成", "手工验收（2026-12-05 用户确认）", 1),
        ("1.2", "范围", "⬜ 未开始", "单元测试。", 3),
    ]


def test_status_entries_acceptance_boundaries() -> None:
    text = (
        "- **R1.1 目标** —— ⬜ 未开始；验收：手工验收 备注：补充\n"
        "- **R1.2 范围** —— ⛔ 暂不做；实现 —。\n"
    )
    assert [e.acceptance for e in mod.status_entries(text, "R")] == ["手工验收", ""]


def test_id_refs_requires_non_letter_prefix() -> None:
    assert mod.id_refs("见 R2.3 与 V1.1。") == [("R2.3", 1), ("V1.1", 1)]
    assert mod.id_refs("见 XR2.3 与 VR2.3。") == []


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


def test_visual_pair_missing_design_reported(tmp_path: Path) -> None:
    # 反向分支：台账在、权威文档缺
    _base(tmp_path)
    _write(tmp_path, "docs/visual-design-status.md", "## 0. 书写规则\n\n（无）\n")
    problems = mod.check(tmp_path)
    assert [(p.path, p.message) for p in problems] == [
        ("docs/visual-design.md", "视觉层文件必须成对出现：缺少 docs/visual-design.md")
    ]
    assert mod.check(tmp_path, visual=False) == []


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


def test_main_sources_flag_wiring(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # argparse 接线：逗号拆分 + 前导点归一化都要生效
    _base(tmp_path)
    _write(tmp_path, "src/other.py", "# 见 R9.9\n")
    _write(tmp_path, "src/other.ts", "// 见 R8.8\n")
    assert mod.main(["--root", str(tmp_path)]) == 0
    assert "OK" in capsys.readouterr().out
    assert mod.main(["--root", str(tmp_path), "--sources", "py, .ts"]) == 1
    out = capsys.readouterr().out
    assert "src/other.py: 1: 引用不可解析：R9.9" in out
    assert "src/other.ts: 1: 引用不可解析：R8.8" in out


def test_main_no_visual_flag_wiring(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _base(tmp_path)
    _write(tmp_path, "docs/visual-design.md", VISUAL_MIN)
    assert mod.main(["--root", str(tmp_path)]) == 1
    assert "docs/visual-design-status.md: 0: 视觉层文件必须成对出现" in capsys.readouterr().out
    assert mod.main(["--root", str(tmp_path), "--no-visual"]) == 0
    assert "OK" in capsys.readouterr().out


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


def test_v_ref_without_visual_layer_reported(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "AGENTS.md", "见 V1.1。\n")
    assert any("V1.1" in p.message for p in mod.check(tmp_path))
    assert mod.check(tmp_path, visual=False) == []


def test_path_token_ids_are_not_references(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "src/R2/x.py", "")
    _write(tmp_path, "docs/V2.md", "")
    _write(tmp_path, "AGENTS.md", "实现见 `src/R2/x.py`，规范见 `docs/V2.md`。\n")
    assert mod.check(tmp_path) == []


def test_sources_skips_hidden_and_ignored_dirs(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, ".hidden/x.py", "# 见 R9.9\n")
    _write(tmp_path, "node_modules/y.py", "# 见 R9.9\n")
    assert mod.check(tmp_path, sources=(".py",)) == []


def test_sources_never_scans_modified_ledger(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(
        tmp_path,
        "docs/requirements-modified.md",
        MODIFIED_OK.replace("### R1.2 —", "### R6.6 —").replace("**类型**：修改", "**类型**：删除"),
    )
    assert mod.check(tmp_path, sources=(".md",)) == []


def test_sources_suffix_without_leading_dot(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "src/other.py", "# 见 R9.9\n")
    assert any(p.path == "src/other.py" for p in mod.check(tmp_path, sources=("py",)))


def test_bom_does_not_hide_first_heading(tmp_path: Path) -> None:
    _minimal(tmp_path)
    (tmp_path / "docs/requirements.md").write_text("\ufeff" + REQ, encoding="utf-8")
    assert mod.check(tmp_path) == []


def test_non_utf8_root_doc_reported_once(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # GBK 编码的 AGENTS.md 在中文项目里很常见：必须报一条可读的问题，不能抛 UnicodeDecodeError
    _minimal(tmp_path)
    (tmp_path / "AGENTS.md").write_bytes("见 R1.1 与 `src/app.py`。\n".encode("gbk"))
    problems = mod.check(tmp_path)
    assert [(p.path, p.line) for p in problems] == [("AGENTS.md", 0)]
    assert "无法读取" in problems[0].message
    assert mod.main(["--root", str(tmp_path)]) == 1
    assert capsys.readouterr().out.splitlines() == [f"AGENTS.md: 0: {problems[0].message}"]


def test_non_utf8_managed_doc_reported_and_dependents_skipped(tmp_path: Path) -> None:
    _minimal(tmp_path)
    (tmp_path / "docs/requirements.md").write_bytes(REQ.encode("gbk"))
    problems = mod.check(tmp_path)
    assert [(p.path, p.line) for p in problems] == [("docs/requirements.md", 0)]
    assert "无法读取" in problems[0].message


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="需要 POSIX 且非 root：root 仍可读 chmod 0 的文件")
def test_unreadable_managed_doc_reported_once(tmp_path: Path) -> None:
    _minimal(tmp_path)
    target = tmp_path / "docs/requirements.md"
    target.chmod(0)
    try:
        problems = mod.check(tmp_path)
        assert [(p.path, p.line) for p in problems] == [("docs/requirements.md", 0)]
        assert "无法读取" in problems[0].message
        assert mod.main(["--root", str(tmp_path)]) == 1
    finally:
        target.chmod(0o644)


def test_main_rejects_missing_root(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert mod.main(["--root", str(tmp_path / "nope")]) == 2
    assert "不存在" in capsys.readouterr().err


def test_main_rejects_missing_extra(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _minimal(tmp_path)
    assert mod.main(["--root", str(tmp_path), "--extra", "nope"]) == 2
    assert "不存在" in capsys.readouterr().err


def test_path_token_with_whitespace_skipped(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "AGENTS.md", "见 `src/my file.py`。\n")
    assert mod.check(tmp_path) == []


def test_url_token_skipped(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "AGENTS.md", "见 `https://example.com/a.py`。\n")
    assert mod.check(tmp_path) == []


@pytest.mark.parametrize("char", "<>{}$*?=~")
def test_placeholder_token_skipped(tmp_path: Path, char: str) -> None:
    _base(tmp_path)
    _write(tmp_path, "AGENTS.md", f"见 `src/{char}name.py`。\n")
    assert mod.check(tmp_path) == []


def test_path_line_token_skipped(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "AGENTS.md", "见 `src/app.py:12`。\n")
    assert mod.check(tmp_path) == []


@pytest.mark.parametrize("token", ["src/app.py:12-20", "src/app.py#L12", "src/app.py#L12-L20", "src/app.py#L12-20"])
def test_path_line_range_and_anchor_tokens_check_base_path(tmp_path: Path, token: str) -> None:
    # 行号区间与 GitHub 锚点是 AGENTS.md 引用代码位置的常见写法；剥掉后缀后校验基路径
    _base(tmp_path)
    _write(tmp_path, "AGENTS.md", f"见 `{token}`。\n")
    assert mod.check(tmp_path) == []


def test_missing_path_with_line_range_reported(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "AGENTS.md", "见 `src/missing.py:1-2`。\n")
    problems = mod.check(tmp_path)
    assert any(p.path == "AGENTS.md" and "反引号路径不存在：src/missing.py" in p.message for p in problems)


def test_modified_ledger_not_path_checked(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "docs/requirements-modified.md", MODIFIED_OK.replace("`src/app.py`", "`src/not_yet.py`"))
    assert mod.check(tmp_path) == []


def test_modified_example_in_zero_volume_exempt(tmp_path: Path) -> None:
    _base(tmp_path)
    example = "### R9.9 — 示例条目\n\n- **类型**：重写\n\n"
    _write(
        tmp_path,
        "docs/requirements-modified.md",
        "## 0. 书写规则\n\n" + example + "## 未处理的变更 / 删除\n\n（无）\n",
    )
    assert mod.check(tmp_path) == []


def test_modified_fields_checked_without_requirements(tmp_path: Path) -> None:
    # 权威文档缺失时只跳过 ID 存在性；字段与类型仍要校验
    _write(
        tmp_path,
        "docs/requirements-modified.md",
        MODIFIED_OK.replace("### R1.2 —", "### R6.6 —")
        .replace("**类型**：修改", "**类型**：重写")
        .replace("- **待处理实现位置**：`src/app.py`\n", ""),
    )
    problems = mod.check(tmp_path)
    assert any("待处理实现位置" in p.message for p in problems)
    assert any("类型" in p.message for p in problems)
    assert not any("ID 在" in p.message for p in problems)


def test_extra_skips_hidden_and_ignored_dirs(tmp_path: Path) -> None:
    _base(tmp_path)
    _write(tmp_path, "node_modules/y.py", "# 见 R9.9\n")
    _write(tmp_path, ".hidden/x.py", "# 见 R9.9\n")
    assert mod.check(tmp_path, extra=(".",)) == []


def test_good_fixture_passes() -> None:
    assert mod.check(SKILL_DIR / "fixtures" / "good") == []


def test_good_fixture_passes_with_sources() -> None:
    assert mod.check(SKILL_DIR / "fixtures" / "good", sources=(".py",)) == []


EXPECTED_BAD: tuple[tuple[str, str], ...] = (
    ("docs/requirements.md", "目录与二级标题不一致"),
    ("docs/visual-design.md", "节号重复：1.1"),
    ("AGENTS.md", "引用不可解析：R9.9"),
    ("docs/requirements.md", "叶子节缺少状态条目：R1.2"),
    ("docs/requirements-status.md", "台账 ID 在 docs/requirements.md 中不存在：R7.7"),
    ("docs/requirements-status.md", "状态取值非法：✔ 完成"),
    ("docs/requirements-status.md", "验收含「手工」但缺少「用户确认」：R1.3"),
    ("docs/requirements-modified.md", "变更台账条目缺少字段：待处理实现位置"),
    ("docs/requirements-modified.md", "变更台账条目 ID 在 docs/requirements.md 中不存在：R6.6"),
    ("AGENTS.md", "反引号路径不存在：src/missing.py"),
    ("docs/visual-design-status.md", "视觉层文件必须成对出现"),
)


def test_bad_fixture_reports_every_rule() -> None:
    # 每条断言绑定 (文件, 该规则独有的措辞)，别的检查报出同样 ID 也满足不了
    problems = mod.check(SKILL_DIR / "fixtures" / "bad")
    for path, marker in EXPECTED_BAD:
        assert any(p.path == path and marker in p.message for p in problems), (path, marker)


def test_bad_fixture_cli_exit_code() -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(SKILL_DIR / "fixtures" / "bad")],
        capture_output=True, text=True,
    )
    assert result.returncode == 1

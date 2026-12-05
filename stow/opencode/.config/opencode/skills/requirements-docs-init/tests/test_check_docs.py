from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "templates" / "check_docs.py"
SKILL_DIR = SCRIPT.parents[1]


def _load(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_docs", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # dataclass + from __future__ import annotations 需要模块已在 sys.modules 里
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


mod = _load(SCRIPT)

REQ = "## 目录\n\n- [0. 文档说明](#0-文档说明)\n- [1. 产品概述](#1-产品概述)\n\n## 0. 文档说明\n\n### 0.1 目的\n\n## 1. 产品概述\n\n### 1.1 目标\n\n### 1.2 范围\n"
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
    assert _load(copied).main([]) == 0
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

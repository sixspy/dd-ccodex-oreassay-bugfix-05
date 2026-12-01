"""修刻戊锚 · 页面口径验灯：五页不得对漏废证/退样闪绿（前端源码静态核对）。

修链五页依次：退样复检页、品位证页、封样页、沿革页、总览页。
禁止跳过；禁止删注释齐绿。
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VIEWS = ROOT / "frontend" / "js" / "views"

PAGES = {
    "rejects": "rejects_view.js",
    "grades": "grades_view.js",
    "samples": "samples_view.js",
    "history": "history_view.js",
    "dashboard": "dashboard_view.js",
}


def _src(name: str) -> str:
    return (VIEWS / name).read_text(encoding="utf-8")


def test_退样页禁闪绿():
    src = _src(PAGES["rejects"])
    assert "active_official_left" in src, "退样页须核对证废残留"
    assert re.search(r'row\.status === "open".*row-warn', src, re.S) or "open" in src
    # 禁把 open/rejected 判 ok
    assert "if (row.status === \"sealed\") return \"row-ok\"" not in src
    assert "证未废" in src


def test_品位证页禁假绿():
    src = _src(PAGES["grades"])
    assert "sample_status" in src, "品位证页须带矿样态，防退样证冒充有效"
    assert "reconcile" in src or "gradeReconcile" in src
    assert "voided" in src


def test_封样页禁掩退样():
    src = _src(PAGES["samples"])
    assert 'row.status === "rejected") return "row-bad"' in src
    assert "证须废" in src


def test_沿革页证废同窗列():
    src = _src(PAGES["history"])
    assert "grade.void" in src and "reject.open" in src
    assert "同窗" in src or "漏证废" in src
    assert "voidChain" in src or "chainEvents" in src


def test_总览页对账不假绿():
    src = _src(PAGES["dashboard"])
    assert "void_reconcile" in src
    assert "void_chain_ok" in src
    assert "漏证废" in src


def test_五页齐备():
    for name in PAGES.values():
        assert (VIEWS / name).exists(), f"修链页缺失：{name}"

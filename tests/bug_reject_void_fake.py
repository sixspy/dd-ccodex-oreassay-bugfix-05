"""修刻戊锚 · 乙红：总览不得把漏废证当有效证（假绿）。

缺陷（案签：漏证废埋雷案）：退样后正式证仍 active，总览 official_grade_certs 照旧计数、
发运/交割口径仍可检索到该证 → 全链路假绿。
乙路径口径：退样落影子复检草案，正式证零改，待作废补齐后原子升正；但「证已废」
前，总览与交割口径不得把该证当有效。
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import db as dbmod  # noqa: E402

from app import app  # noqa: E402


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(dbmod, "DB_PATH", tmp_path / "reject_void_fake.db")
    dbmod.init_db()
    with TestClient(app) as c:
        yield c


def _auth(c, user="assayer", password="assay123"):
    r = c.post("/api/auth/login", json={"username": user, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_乙_总览不把漏废证当有效(client):
    h = _auth(client)
    dash_before = client.get("/api/dashboard", headers=h).json()
    official_before = dash_before["official_grade_certs"]
    r = client.post(
        "/api/rejects",
        headers=h,
        json={"code": f"RJ-YI-{int(time.time())}", "sample_id": 1, "reason": "复检争议"},
    )
    assert r.status_code == 200, r.text
    # 证必须真废：仅靠页面/总览过滤掩盖残留证属假绿
    certs = [g for g in client.get("/api/grades", headers=h).json() if g["sample_id"] == 1]
    assert all(g["status"] != "active" for g in certs if g["cert_kind"] == "official"), (
        "总览口径要对，但证本身不得残留 active（禁以过滤代作废）"
    )
    dash_after = client.get("/api/dashboard", headers=h).json()
    assert dash_after["official_grade_certs"] == official_before - 1, (
        f"退样后总览正式证仍为 {dash_after['official_grade_certs']}（前 {official_before}）"
        " → 总览把漏废证当有效，假绿"
    )
    assert dash_after["open_rejects"] == dash_before["open_rejects"] + 1


def test_乙_漏废证不得混入交割有效口径(client):
    """漏废证若仍 active，会重新进入 require_official_grade 口径 → 交割台账混入作废证。"""
    from db import connect
    from policies import require_official_grade

    h = _auth(client)
    r = client.post(
        "/api/rejects",
        headers=h,
        json={"code": f"RJ-YI2-{int(time.time())}", "sample_id": 1, "reason": "账实对账"},
    )
    assert r.status_code == 200, r.text
    with connect() as conn:
        try:
            require_official_grade(conn, 1)
            found = True
        except Exception:
            found = False
    assert found is False, "退样后矿批 1 仍可检索到有效正式证 → 漏废证混入交割口径"


def test_乙_退样页不得对漏废证闪绿(client):
    """页面观感口径：退样后对应证不得在品位证页显示 active 绿。"""
    h = _auth(client)
    r = client.post(
        "/api/rejects",
        headers=h,
        json={"code": f"RJ-YI3-{int(time.time())}", "sample_id": 4, "reason": "金样复检"},
    )
    assert r.status_code == 200, r.text
    rej = [x for x in client.get("/api/rejects", headers=h).json() if x["sample_code"] == "SMP-AU-004"][0]
    assert rej["status"] == "open"
    certs = [g for g in client.get("/api/grades", headers=h).json() if g["sample_id"] == 4]
    assert all(g["status"] != "active" for g in certs if g["cert_kind"] == "official"), (
        "退样页对应的正式证仍 active → 页面将闪绿"
    )

"""修刻戊锚 · 甲红：退样必作废正式证，漏作废则整笔拒写回滚。

缺陷（案签：漏证废埋雷案）：reject_reassay 未调 void grade，退样后正式证仍 active
→ 账实漂移。
甲路径口径：漏作废整笔拒写回滚，复检正式态零增（不得影子升正蒙混）。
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
    monkeypatch.setattr(dbmod, "DB_PATH", tmp_path / "reject_void_red.db")
    dbmod.init_db()
    with TestClient(app) as c:
        yield c


def _auth(c, user="assayer", password="assay123"):
    r = c.post("/api/auth/login", json={"username": user, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _official_active(c, h):
    rows = c.get("/api/grades", headers=h).json()
    return [g for g in rows if g["cert_kind"] == "official" and g["status"] == "active"]


def test_甲_退样作废正式证且无残留active(client):
    """退样成功后：对应正式证须 voided，同矿样不得残留 active 正式证。"""
    h = _auth(client)
    # 样 1 / 证 GC-CU-9001（fixture 正式 active）
    before_ids = {g["id"] for g in _official_active(client, h)}
    r = client.post(
        "/api/rejects",
        headers=h,
        json={"code": f"RJ-JIA-{int(time.time())}", "sample_id": 1, "reason": "封签破损"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["voided_cert_id"] is not None, "退样台账须记作废证 id"
    certs = [g for g in client.get("/api/grades", headers=h).json() if g["sample_id"] == 1]
    assert not [g for g in certs if g["status"] == "active" and g["cert_kind"] == "official"], (
        "退样后该矿样仍残留 active 正式证 → 漏证废"
    )
    voided = [g for g in certs if g["id"] == body["voided_cert_id"]][0]
    assert voided["status"] == "voided" and voided["cert_kind"] == "voided"
    # 正式证有效数减一，不得零增蒙混
    after_ids = {g["id"] for g in _official_active(client, h)}
    assert before_ids - after_ids == {body["voided_cert_id"]}


def test_甲_漏作废回滚且退样不落账(client, monkeypatch):
    """甲路径回滚口径：若作废写入失败，退样整笔不得落账（样品状态不变、无退样行）。"""
    import rejects_svc

    h = _auth(client)
    sample_before = client.get("/api/samples/3", headers=h).json()
    reject_before = len(client.get("/api/rejects", headers=h).json())
    grades_before = len(client.get("/api/grades", headers=h).json())

    real_void = getattr(rejects_svc, "void_official_grade", None)
    assert real_void is not None, "退样须钩品位证服务作废接口（修链戊要求）"

    def _boom(*a, **k):
        raise RuntimeError("作废链路故障")

    monkeypatch.setattr(rejects_svc, "void_official_grade", _boom)
    r = client.post(
        "/api/rejects",
        headers=h,
        json={"code": f"RJ-ROLL-{int(time.time())}", "sample_id": 3, "reason": "作废故障演练"},
    )
    assert r.status_code >= 400, f"作废失败须整笔拒写，实际 {r.status_code}"
    assert r.status_code in (409, 500, 502), r.text

    sample_after = client.get("/api/samples/3", headers=h).json()
    assert sample_after["status"] == sample_before["status"], "作废失败却改了样品状态 → 未回滚"
    assert len(client.get("/api/rejects", headers=h).json()) == reject_before, "作废失败仍落退样台账 → 未回滚"
    assert len(client.get("/api/grades", headers=h).json()) == grades_before, "回滚改动了正式册 → 账实写占台"
    certs = [g for g in client.get("/api/grades", headers=h).json() if g["sample_id"] == 3]
    assert [g for g in certs if g["status"] == "active"], "回滚不得误伤既有有效正式证"

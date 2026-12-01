"""修刻戊锚 · 争用红：「证废修链锁」互斥，败方只记痕、正式册不写占台。

案签：漏证废埋雷案。并发位 = 证废修链锁（按矿样维度）。
争用测试与择一路径测试分篇分测，禁止混句：本文件只钉互斥与败方零写。
并发双请求测试挂点名 duel_bug_reject_void。
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import pytest
from fastapi.testclient import TestClient

import db as dbmod

from app import app

CHAIN_KEY = "证废修链锁:sample:1"
DUEL_KEY = "证废修链锁:sample:6"


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(dbmod, "DB_PATH", tmp_path / "reject_void_race.db")
    dbmod.init_db()
    with TestClient(app) as c:
        yield c


def _auth(c, user="assayer", password="assay123"):
    r = c.post("/api/auth/login", json={"username": user, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _active_official_for(c, h, sample_id):
    return [
        g
        for g in c.get("/api/grades", headers=h).json()
        if g["sample_id"] == sample_id and g["cert_kind"] == "official" and g["status"] == "active"
    ]


def _traces(c, h, key=CHAIN_KEY):
    return [
        e
        for e in c.get("/api/locks", headers=h).json()
        if e["resource_key"] == key and e["action"] in ("defeat", "contend")
    ]


def _occupy(c, h, key=CHAIN_KEY):
    return c.post("/api/locks/acquire", headers=h, json={"resource_key": key, "reason": "夜巡占台"})


def _unoccupy(c, h, key=CHAIN_KEY):
    return c.post("/api/locks/release", headers=h, json={"resource_key": key})


def test_争用败阵只记痕不写正式册(client):
    """锁被他方占用：退样 409、只记痕，正式证与退样台账均零写。"""
    h_occ = _auth(client, "admin", "admin123")
    h = _auth(client)
    assert _occupy(client, h_occ).status_code == 200
    before_certs = _active_official_for(client, h, 1)
    before_rejects = len(client.get("/api/rejects", headers=h).json())
    r = client.post(
        "/api/rejects",
        headers=h,
        json={"code": f"RJ-RACE-{int(time.time())}", "sample_id": 1, "reason": "争用演练"},
    )
    assert r.status_code == 409, r.text
    assert _traces(client, h_occ), "败方须在 lock_events 记争用痕（defeat）"
    assert _active_official_for(client, h, 1) == before_certs, "争用败方写动了正式册"
    assert len(client.get("/api/rejects", headers=h).json()) == before_rejects, "争用败方落了退样台账"
    assert client.get("/api/samples/1", headers=h).json()["status"] == "sealed", "败方改动了样品状态"
    _unoccupy(client, h_occ)


def test_争用败方不得另出正式证(client):
    """锁占用期间另出正式证：409 且不写第二张正式证（禁双证并存 + 败方零写）。"""
    h_occ = _auth(client, "admin", "admin123")
    h = _auth(client)
    assert _occupy(client, h_occ).status_code == 200
    before = client.get("/api/grades", headers=h).json()
    # 样3 已有正式证；即便锁键不同，出证须受本矿样链锁约束。此处用样1（键即 CHAIN_KEY）
    r = client.post(
        "/api/grades/official",
        headers=h,
        json={"code": f"GC-RACE-{int(time.time())}", "sample_id": 1, "assay_run_id": 1},
    )
    assert r.status_code == 409, r.text
    after = client.get("/api/grades", headers=h).json()
    assert len(after) == len(before), "争用败方写动正式册"
    assert not [g for g in after if g["code"].startswith("GC-RACE-")]
    _unoccupy(client, h_occ)


def test_duel_bug_reject_void(client, tmp_path):
    """并发双请求：退样 vs 正式证出证，对打抢「证废修链锁:sample:6」。

    样 6 初始无正式证（assay 4 在检）。终态不变量：样 6 不得同时「已退样」又留
    active 正式证；退样落账至多一条；败方不得写正式册。
    """
    h1 = _auth(client)
    h2 = _auth(client, "admin", "admin123")
    # 先把样 6 的在检化验完成，令出证侧具备条件
    client.post("/api/assays/4/complete", headers=h1, json={"cu_pct": 21.0, "fe_pct": 17.0})

    import threading

    barrier = threading.Barrier(2)
    out: dict[str, object] = {}

    def _reject():
        c = TestClient(app)
        barrier.wait()
        try:
            r = c.post(
                "/api/rejects",
                headers=h1,
                json={"code": f"RJ-DUEL-{int(time.time()*1000)}", "sample_id": 6, "reason": "并发退样"},
            )
            out["reject"] = r.status_code
            out["reject_text"] = r.text
        finally:
            c.close()

    def _issue():
        c = TestClient(app)
        barrier.wait()
        try:
            r = c.post(
                "/api/grades/official",
                headers=h2,
                json={"code": f"GC-DUEL-{int(time.time()*1000)}", "sample_id": 6, "assay_run_id": 4},
            )
            out["issue"] = r.status_code
            out["issue_text"] = r.text
        finally:
            c.close()

    t1 = threading.Thread(target=_reject)
    t2 = threading.Thread(target=_issue)
    t1.start(); t2.start(); t1.join(); t2.join()

    assert out.get("reject") in (200, 409), out
    assert out.get("issue") in (200, 409), out
    # 终态不变量（禁双态并存）：样 6 不得同时「已退样」又「留有 active 正式证」。
    # 胜出方路径各自自洽：退样胜 → 证必废；出证胜 → 退样须败阵零写（样品仍 sealed）。
    sample = client.get("/api/samples/6", headers=h1).json()
    active6 = _active_official_for(client, h1, 6)
    if sample["status"] == "rejected":
        assert active6 == [], f"退样胜出却残留 active 正式证：{active6}"
    else:
        assert sample["status"] == "sealed", f"败阵后样品状态异常：{sample['status']}"
        assert len(active6) <= 1, "出证胜出却出现双证并存"
    rej = [x for x in client.get("/api/rejects", headers=h1).json() if x["sample_id"] == 6]
    assert len(rej) <= 1, "退样重放多条（败方不得写账）"
    # 若退样成功而证已出，退样须记作废证 id（乙口径不得留漏废证）
    if rej and out.get("reject") == 200 and out.get("issue") == 200:
        assert rej[0]["voided_cert_id"] is not None, "退样成功却未记作废证 id"
    # 争用发生须留 defeat 痕。注意：409 也可能出自业务态（退样败给已出证→409；
    # 出证败给退样→样已 rejected，409 属业务态非锁争用），故仅在败方文案为锁占用时才强制留痕。
    for side, text in (("issue", out.get("issue_text")), ("reject", out.get("reject_text"))):
        if "证废修链锁" in str(text):
            assert _traces(client, h1, DUEL_KEY) or _traces(client, h2, DUEL_KEY), (
                f"{side} 锁占用败阵却无 defeat 痕"
            )

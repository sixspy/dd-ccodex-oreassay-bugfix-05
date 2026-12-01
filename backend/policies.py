"""业务写路径策略 — 封样、品位证、扣湿、交割、发运。"""
from __future__ import annotations

import sqlite3

from fastapi import HTTPException

from locks import try_acquire


def require_lot_open(conn: sqlite3.Connection, lot_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM ore_lots WHERE id=?", (lot_id,)).fetchone()
    if not row:
        raise HTTPException(404, "矿批不存在")
    if row["status"] not in ("open", "assaying", "settling"):
        raise HTTPException(409, f"矿批状态为 {row['status']}，不可继续取样封样")
    return row


def require_sample_sealed(conn: sqlite3.Connection, sample_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM sample_seals WHERE id=?", (sample_id,)).fetchone()
    if not row:
        raise HTTPException(404, "矿样不存在")
    if row["status"] != "sealed":
        raise HTTPException(409, "须先封样冻结方可出具正式品位证")
    return row


def cert_usable_for_settle(
    conn: sqlite3.Connection, cert_id: int, lot_id: int
) -> sqlite3.Row:
    """交割可用证：须 official+active，且其矿样属本矿批、处于封样冻结态。

    退样矿样（rejected）名下证一律不可用 — 漏证废埋雷案核心口径。
    """
    row = conn.execute(
        """
        SELECT gc.* FROM grade_certs gc
        JOIN sample_seals ss ON ss.id = gc.sample_id
        WHERE gc.id=? AND ss.lot_id=? AND ss.status='sealed'
          AND gc.cert_kind='official' AND gc.status='active'
        """,
        (cert_id, lot_id),
    ).fetchone()
    if not row:
        raise HTTPException(409, "交割所引品位证非有效正式证（漏废/退样/跨批）")
    return row


def count_official_certs(conn: sqlite3.Connection) -> int:
    return conn.execute(
        "SELECT COUNT(*) c FROM grade_certs WHERE cert_kind='official' AND status='active'"
    ).fetchone()["c"]


def require_moisture_locked(conn: sqlite3.Connection, lot_id: int) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM moisture_cuts WHERE lot_id=? AND status='locked' ORDER BY id DESC LIMIT 1",
        (lot_id,),
    ).fetchone()
    if not row:
        raise HTTPException(409, "须先锁定扣湿系数方可回写交割吨位")
    return row


def require_official_grade(conn: sqlite3.Connection, lot_id: int) -> sqlite3.Row:
    # 修刻戊锚：退样矿样（rejected）名下的证一律不计入交割有效口径，
    # 防止「证未及时作废」被交割悄然当有效（漏证废埋雷案）。
    row = conn.execute(
        """
        SELECT gc.* FROM grade_certs gc
        JOIN sample_seals ss ON ss.id = gc.sample_id
        WHERE ss.lot_id=? AND ss.status='sealed'
          AND gc.cert_kind='official' AND gc.status='active'
        ORDER BY gc.id DESC LIMIT 1
        """,
        (lot_id,),
    ).fetchone()
    if not row:
        raise HTTPException(409, "须有有效正式品位证方可交割")
    return row


def require_settle_posted(conn: sqlite3.Connection, lot_id: int) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM settle_tonnes WHERE lot_id=? AND status='posted' ORDER BY id DESC LIMIT 1",
        (lot_id,),
    ).fetchone()
    if not row:
        raise HTTPException(409, "须先回写交割吨位方可发运放行")
    return row


def guard_write_path(
    conn: sqlite3.Connection,
    resource_key: str,
    holder: str,
    *,
    mandatory: bool = True,
) -> None:
    """争用关键写路径时尝试持有化验台锁。"""
    if not try_acquire(conn, resource_key, holder, "写路径守卫"):
        if mandatory:
            raise HTTPException(409, f"写路径资源被占用：{resource_key}")
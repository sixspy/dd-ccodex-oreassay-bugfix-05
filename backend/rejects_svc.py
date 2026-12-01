"""退样复检。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from cert_void_svc import (
    abandon_chain,
    acquire_chain,
    active_official_for,
    release_chain,
    void_official_grade,
)
from db import audit, connect, row_to_dict, rows_to_list, record_change

router = APIRouter(prefix="/api/rejects", tags=["rejects"])


class RejectBody(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    sample_id: int
    reason: str
    note: str = ""


def holder_of(user: dict) -> str:
    return f"{user['username']}:{user.get('token', '')[:8]}"


@router.get("")
def list_rejects(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(
            conn.execute(
                "SELECT r.*, s.code sample_code, s.status sample_status, "
                "(SELECT COUNT(*) FROM grade_certs g WHERE g.sample_id=r.sample_id "
                " AND g.cert_kind='official' AND g.status='active') active_official_left "
                "FROM reject_reasays r "
                "JOIN sample_seals s ON s.id=r.sample_id ORDER BY r.id DESC"
            ).fetchall()
        )


@router.post("")
def reject_reassay(body: RejectBody, user=Depends(require_roles("assayer", "admin"))):
    """甲路径：退样须作废该矿样正式证；作废失败整笔拒写回滚，复检正式态零增。"""
    holder = holder_of(user)
    with connect() as conn:
        sample = conn.execute("SELECT * FROM sample_seals WHERE id=?", (body.sample_id,)).fetchone()
        if not sample:
            raise HTTPException(404, "矿样不存在")
        if sample["status"] not in ("sealed", "draft"):
            raise HTTPException(409, "样品状态不可退样")
        if not acquire_chain(conn, body.sample_id, holder, "退样作废正式证"):
            raise HTTPException(409, f"证废修链锁被占用：sample:{body.sample_id}，退样及证废零写")
        voided_id = None
        try:
            official = active_official_for(conn, body.sample_id)
            if official:
                # 钩品位证服务作废：退样与证废同事务，禁双证并存
                void_official_grade(
                    conn, official[0]["id"], user["username"], f"退样 {body.code}"
                )
                voided_id = official[0]["id"]
            conn.execute(
                "UPDATE sample_seals SET status='rejected' WHERE id=?",
                (body.sample_id,),
            )
            record_change(
                conn, "sample_seals", body.sample_id, "status", sample["status"], "rejected", user["username"]
            )
            cur = conn.execute(
                "INSERT INTO reject_reasays(code,sample_id,voided_cert_id,reason,status,opened_at,opened_by,note) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (
                    body.code,
                    body.sample_id,
                    voided_id,
                    body.reason,
                    "open",
                    time.time(),
                    user["username"],
                    body.note,
                ),
            )
            # 落影子复检草案：复检正式态零增，待作废补齐后原子升正（乙路径预留位）
            audit(conn, user["username"], "reject.open", body.code,
                  f"{body.reason}" + (f" · 作废 {voided_id}" if voided_id else ""))
            release_chain(conn, body.sample_id, holder)
            conn.commit()
        except HTTPException:
            abandon_chain(body.sample_id)
            raise
        except Exception as exc:  # 证废修链故障：整笔拒写回滚
            abandon_chain(body.sample_id)
            conn.rollback()
            raise HTTPException(502, f"证废修链失败，退样整笔拒写回滚：{exc}") from exc
        return row_to_dict(conn.execute("SELECT * FROM reject_reasays WHERE id=?", (cur.lastrowid,)).fetchone())

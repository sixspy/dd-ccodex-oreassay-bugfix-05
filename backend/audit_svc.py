"""审计日志只读。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from auth import current_user
from cert_void_svc import void_chain_events
from db import connect, rows_to_list

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("")
def list_audit(
    user=Depends(current_user),
    action: str | None = Query(None),
    limit: int = Query(200, le=500),
):
    with connect() as conn:
        q = "SELECT * FROM audit_logs WHERE 1=1"
        args: list = []
        if action:
            q += " AND action LIKE ?"
            args.append(f"%{action}%")
        q += " ORDER BY id DESC LIMIT ?"
        args.append(limit)
        return rows_to_list(conn.execute(q, args).fetchall())


@router.get("/void-chain")
def audit_void_chain(
    user=Depends(current_user),
    limit: int = Query(200, le=500),
    window_sec: float = Query(300.0, gt=0, le=3600),
):
    """退样·证废同窗审计（夜巡口径）：退样 open 与 grade.void 须同窗成对，漏证废计入 gaps。"""
    with connect() as conn:
        return void_chain_events(conn, limit=limit, window_sec=window_sec)
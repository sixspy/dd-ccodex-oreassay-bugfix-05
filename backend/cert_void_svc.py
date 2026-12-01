"""证废修链服务 — 退样作废正式证的服务层（oreassay-bugfix-05）。

案签：漏证废埋雷案。业主要求「缺陷旁路须另挂服务，禁止单点补丁救齐三红」，
故把作废、争用锁、账实对账集中到本服务，由品位证服务与退样服务共同钩用。

口径（甲路径，见 docs/bugfix-05-reject-void.md）：
- 退样必作废该矿样全部 active 正式证；作废写失败则整笔拒写回滚。
- 并发位「证废修链锁」：进程内互斥 + lock_events 台账互斥；败阵只记痕、
  正式册零写、不占台。
- 禁止单笔删行；作废只能经由本服务改状态，禁双证并存。
"""
from __future__ import annotations

import os
import sqlite3
import threading
import time

from fastapi import HTTPException

from db import audit, record_change, row_to_dict
from locks import release as release_ledger_lock
from locks import try_acquire

CHAIN_PREFIX = "证废修链锁"

# 进程内互斥：单服务单进程部署下保证对打双请求真正互斥；
# lock_events 台账负责留痕与跨请求可见。
_REGISTRY: dict[str, threading.Lock] = {}
_REGISTRY_GUARD = threading.Lock()


def chain_key(sample_id: int) -> str:
    """证废修链锁键，按矿样维度。"""
    return f"{CHAIN_PREFIX}:sample:{sample_id}"


def _mutex(key: str) -> threading.Lock:
    with _REGISTRY_GUARD:
        return _REGISTRY.setdefault(key, threading.Lock())


def _trace_code(prefix: str = "LKD") -> str:
    return f"{prefix}-{int(time.time() * 1000) % 10_000_000:07d}-{os.urandom(2).hex()}"


def record_defeat(
    conn: sqlite3.Connection, sample_id: int, holder: str, reason: str = ""
) -> None:
    """互斥败阵只记痕：lock_events 写 defeat，不写正式册、不占台。"""
    conn.execute(
        "INSERT INTO lock_events(code,resource_key,holder,action,reason,created_at) "
        "VALUES(?,?,?,?,?,?)",
        (
            _trace_code(),
            chain_key(sample_id),
            holder,
            "defeat",
            reason or "证废修链锁争用败阵",
            time.time(),
        ),
    )
    conn.commit()


def acquire_chain(
    conn: sqlite3.Connection, sample_id: int, holder: str, reason: str = ""
) -> bool:
    """尝试持有证废修链锁；败阵记痕并返回 False。"""
    key = chain_key(sample_id)
    mx = _mutex(key)
    if not mx.acquire(blocking=False):
        record_defeat(conn, sample_id, holder, reason or "并发对打败阵")
        return False
    try:
        if not try_acquire(conn, key, holder, reason or "证废修链"):
            record_defeat(conn, sample_id, holder, reason or "台账占用败阵")
            mx.release()
            return False
    except BaseException:
        # 台账异常：释放进程内互斥，避免漏锁
        if mx.locked():
            mx.release()
        raise
    return True


def release_chain(conn: sqlite3.Connection, sample_id: int, holder: str) -> None:
    """持有者释放：台账 release + 进程内互斥。"""
    key = chain_key(sample_id)
    try:
        release_ledger_lock(conn, key, holder)
    finally:
        mx = _mutex(key)
        if mx.locked():
            mx.release()


def abandon_chain(sample_id: int) -> None:
    """异常回滚后放弃进程内互斥（台账行随事务回滚）。"""
    mx = _mutex(chain_key(sample_id))
    if mx.locked():
        mx.release()


def active_official_for(conn: sqlite3.Connection, sample_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM grade_certs WHERE sample_id=? AND cert_kind='official' "
        "AND status='active' ORDER BY id DESC",
        (sample_id,),
    ).fetchall()


def void_official_grade(
    conn: sqlite3.Connection, cert_id: int, actor: str, reason: str = ""
) -> dict:
    """钩品位证服务作废正式证（同事务，不提交；禁单笔删行）。"""
    row = conn.execute("SELECT * FROM grade_certs WHERE id=?", (cert_id,)).fetchone()
    if not row:
        raise HTTPException(404, "品位证不存在")
    if row["status"] != "voided":
        conn.execute(
            "UPDATE grade_certs SET status='voided', cert_kind='voided' WHERE id=?",
            (cert_id,),
        )
        record_change(
            conn, "grade_certs", cert_id, "status", row["status"], "voided", actor
        )
        audit(conn, actor, "grade.void", row["code"], reason or "退样作废正式证")
    return row_to_dict(
        conn.execute("SELECT * FROM grade_certs WHERE id=?", (cert_id,)).fetchone()
    )


def reconcile(conn: sqlite3.Connection) -> dict:
    """账实对账联查：漏废证、退样缺证废、双证并存、交割挂作废证。"""
    stale = conn.execute(
        "SELECT COUNT(*) c FROM grade_certs g JOIN sample_seals s ON s.id=g.sample_id "
        "WHERE g.cert_kind='official' AND g.status='active' AND s.status='rejected'"
    ).fetchone()["c"]
    gaps = conn.execute(
        "SELECT COUNT(*) c FROM reject_reasays r JOIN sample_seals s ON s.id=r.sample_id "
        "WHERE EXISTS (SELECT 1 FROM grade_certs g WHERE g.sample_id=r.sample_id "
        "AND g.cert_kind='official' AND g.status='active')"
    ).fetchone()["c"]
    doubles = conn.execute(
        "SELECT COUNT(*) c FROM (SELECT sample_id, COUNT(*) n FROM grade_certs "
        "WHERE cert_kind='official' AND status='active' GROUP BY sample_id HAVING n > 1)"
    ).fetchone()["c"]
    settle_bad = conn.execute(
        "SELECT COUNT(*) c FROM settle_tonnes st JOIN grade_certs g ON g.id=st.grade_cert_id "
        "WHERE st.status='posted' AND NOT (g.cert_kind='official' AND g.status='active')"
    ).fetchone()["c"]
    stats = {
        "stale_official_certs": stale,
        "reject_void_gaps": gaps,
        "double_official_certs": doubles,
        "settle_on_voided": settle_bad,
    }
    stats["void_chain_ok"] = all(v == 0 for v in stats.values())
    return stats


def void_chain_events(
    conn: sqlite3.Connection, limit: int = 200, window_sec: float = 300.0
) -> dict:
    """退样·证废同窗对账（修链夜巡口径）。

    每笔退样须与对应 grade.void 变更同窗成对：退样 open 时刻与证状态转 voided 时刻
    相差 ≤ window_sec；无作废记录或证仍 active 即「漏证废」。
    返回 {events:[{..., paired, leaked, lag_sec}], gaps:int}。
    """
    rej = conn.execute(
        "SELECT r.*, s.code sample_code, s.status sample_status FROM reject_reasays r "
        "JOIN sample_seals s ON s.id=r.sample_id ORDER BY r.id DESC LIMIT ?", (limit,)
    ).fetchall()
    events = []
    gaps = 0
    for r in rej:
        void_row = None
        if r["voided_cert_id"] is not None:
            void_row = conn.execute(
                "SELECT * FROM change_history WHERE entity_type='grade_certs' AND entity_id=? "
                "AND field_name='status' AND new_value='voided' ORDER BY id DESC LIMIT 1",
                (r["voided_cert_id"],),
            ).fetchone()
        left = conn.execute(
            "SELECT COUNT(*) c FROM grade_certs WHERE sample_id=? AND cert_kind='official' "
            "AND status='active'", (r["sample_id"],)
        ).fetchone()["c"]
        cert_settle = 0
        if r["voided_cert_id"] is not None:
            cert_settle = conn.execute(
                "SELECT COUNT(*) c FROM settle_tonnes WHERE grade_cert_id=? AND status='posted'",
                (r["voided_cert_id"],),
            ).fetchone()["c"]
        lag = None
        paired = True  # 无正式证的退样本就不需作废，视为同窗合规
        needs_void = r["voided_cert_id"] is not None
        if needs_void:
            if void_row is not None:
                lag = float(void_row["created_at"]) - float(r["opened_at"])
                paired = abs(lag) <= window_sec
            else:
                paired = False
        leaked = left > 0 or (needs_void and void_row is None)
        if leaked or not paired:
            gaps += 1
        events.append(
            {
                "reject_code": r["code"],
                "sample_id": r["sample_id"],
                "sample_code": r["sample_code"],
                "sample_status": r["sample_status"],
                "voided_cert_id": r["voided_cert_id"],
                "active_official_left": left,
                "settle_on_voided": cert_settle,
                "paired": paired,
                "leaked": leaked,
                "lag_sec": lag,
            }
        )
    return {"events": events, "gaps": gaps, "window_sec": window_sec}

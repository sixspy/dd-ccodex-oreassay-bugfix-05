# oreassay-bugfix-05 · 退样漏证废埋雷（案签：漏证废埋雷案）

- 缺陷标题：**退样漏证废埋雷**
- 类目：其它垂类行业 · 矿业资源化验交割（扣湿吨账交割）
- 登录鉴权：冻结（本次不触碰 auth 语义）
- 修复枪：`oreassay-bugfix-05`
- 修刻戊锚：修锚戊跨文件对账独篇，**勿复用功能枪**（本文件只做跨文件对账联查口径，不复用功能实现）

## 缺陷复现（修前）

`backend/rejects_svc.py::reject_reassay` 退样时**未调品位证作废**，仅登记退样台账：

- 退样后 `grade_certs` 里该矿样正式证仍 `cert_kind=official, status=active`；
- 总览 `official_grade_certs` 照旧计数；
- 交割 `require_official_grade` 仍能检索到该证 → **账实漂移、假绿**。

修前三红（`tests/bug_reject_void_red.py` / `_fake.py` / `_race.py`）8 条全红；
既有 `tests/test_paths.py::test_reject_voids_official` 亦红。

## 退样证废修复口径（两路径分篇，**两边不得混用**）

### 甲路径（本修复落地）

漏作废 → **整笔拒写回滚**，复检正式态 **零增**：

1. 退样执行前先持「证废修链锁」；
2. 同事务内调 `cert_void_svc.void_official_grade` 作废该矿样全部 active 正式证；
3. 作废失败 / 任何异常 → `conn.rollback()`，样品状态、退样台账、证册全部零写，
   返回 502「证废修链失败，退样整笔拒写回滚」；
4. 复检**不新出正式证**（正式证有效数净减一，不搞影子升正蒙混）。

### 乙路径（影子草案，预留位）

退样落**影子复检草案**，正式证 **零改**；待作废补齐后**原子升正**。
本仓当前不落乙路径实现，但总览/品位证页的「漏废证不得当有效」口径对两路径共用，
故乙路径实现时无需改页面判绿口径。

两条路径的**判定与测试各自独立**：甲只钉「回滚零写」，乙只钉「不得假绿」。
禁止在同一测里混用两路径断言（见 `tests/bug_reject_void_red.py` vs `_fake.py`）。

## 并发位：证废修链锁

- 键：`证废修链锁:sample:{sample_id}`（按矿样维度，非全局）；
- 互斥：进程内 `threading.Lock` + `lock_events` 台账 `try_acquire` 双保险；
- **败阵只记痕**：`lock_events` 写 `action='defeat'`，**正式册零写、不占台**；
- 争用测试与择一路径测试**分写、禁混句**：`_race.py` 只钉互斥与败方零写，
  `_red.py` / `_fake.py` 只钉各自路径口径。
- 并发双请求测试点名：`test_duel_bug_reject_void`（退样 vs 出证对打同一键）。

## 修改清单

| 层 | 文件 | 口径 |
|---|---|---|
| 新服务 | `backend/cert_void_svc.py` | 证废修链：锁、作废、账实对账、退样·证废同窗（缺陷旁路另挂服务，禁单点补丁救齐三红） |
| 品位证服务 | `backend/grades_svc.py` | 出证/作废须持链锁；出证禁双证并存、退样样禁再出证；`GET /api/grades/reconcile` |
| 退样服务 | `backend/rejects_svc.py` | 甲路径：同事务作废 + 失败整笔回滚 |
| 封样服务 | `backend/samples_svc.py` | 已退样样禁再封样；仍有 active 正式证的样禁封样（证废链未闭合即拒写） |
| 审计服务 | `backend/audit_svc.py` | `GET /api/audit/void-chain` 退样·证废同窗审计（漏证废计入 gaps） |
| 沿革服务 | `backend/history_svc.py` | `GET /api/history/void-chain` 同窗对账；沿革页专列证废链 |
| 交割策略 | `backend/policies.py` + `settle_svc.py` | 交割须引「封样矿样名下有效正式证」；退样/漏废证拒写 |
| 总览 | `backend/dashboard_svc.py` | 有效证口径排除退样样；附 `void_reconcile` 对账（修链戊同窗回滚对账联查账实） |

## 修链五页（依次）

1. **退样复检页** `frontend/js/views/rejects_view.js`：`active_official_left` 漏废即 bad；
   `open` 判 warn（禁闪绿），删掉原「sealed→row-ok」误判。
2. **品位证页** `frontend/js/views/grades_view.js`：带 `sample_status`，退样样 active 正式证判 bad；
   顶部 `gradeReconcile` 对账卡。
3. **封样页** `frontend/js/views/samples_view.js`：退样样判 bad + 「证须废」标签。
4. **沿革页** `frontend/js/views/history_view.js`：新增「证废修链」页签，列 `grade.void` / `reject.open` 同窗事件。
5. **总览页** `frontend/js/views/dashboard_view.js`：`void_reconcile` 对账卡 + 未闭合红字横幅。

**禁删注释齐绿**：以上页面判定均带业务注释与红字提示，未以「静默」方式掩盖。

## 验证（修后）

```
PYTHONPATH=backend python -m pytest
# 24 passed（含三红转绿 + 五页验灯 + 既有 smoke/paths）
```

- `tests/bug_reject_void_red.py`：甲路径 2 条（作废+回滚）
- `tests/bug_reject_void_fake.py`：乙路径 3 条（总览/交割口径/退样页假绿）
- `tests/bug_reject_void_race.py`：争用 3 条（败阵零写 / 禁另出证 / `duel_bug_reject_void`）
- `tests/bug_reject_void_pages.py`：五页验灯 5 条 + 齐备 1 条

`pytest.ini` 加 `python_files = test_*.py bug_*.py` 以确保三红被收集。

## 交班札单列争用键

- 争用键：`证废修链锁:sample:{id}`（逐矿样独立；`lot:` / `bench:` 系他项锁，与本链无关）。
- 交班注意：进程内互斥只在单进程 (uvicorn 单 worker) 下强保证；多 worker 部署时
  须由 `lock_events` 台账互斥兜住，`defeat` 痕仍可审计。
- `duel_bug_reject_void` 为并发双请求对打，CI 中可能因调度出现「一方 200 一方 409」或
  「两方串行 200/200」两态，断言按**终态不变量**（禁双态并存）而非固定码，避免 flaky。

## 埋雷三红 / 修链跳过

- 三红齐备后**才**动缺陷侧实现（本次顺序即：先见红 8 条 → 再改服务 → 再改页）。
- **禁止跳过红测**：`pytest.ini` 已把 `bug_*.py` 纳入收集，跳过即视为修复作废。
- 消缺尾戊：对账 `void_chain_ok` 全零为收尾判据（漏废证 / 退样缺证废 / 双证并存 / 交割挂作废证）。

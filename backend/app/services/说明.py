from __future__ import annotations

import json

from app.db import 连接
from app.services import 校验

续约窗键 = 校验.续约窗键
默认续约窗秒数 = 校验.默认续约窗秒数


def _装规版本(规: dict, 版本行) -> dict:
    算指纹 = 校验.规指纹(规)
    if 版本行:
        版本号 = int(版本行["版本号"])
        指纹 = str(版本行["指纹"])
    else:
        版本号 = 0
        指纹 = 算指纹
    try:
        秒数 = int(规.get(续约窗键, 默认续约窗秒数))
    except (TypeError, ValueError):
        秒数 = 默认续约窗秒数
    return {
        "版本号": 版本号,
        "指纹": 指纹,
        "算指纹": 算指纹,
        "规一致": 指纹 == 算指纹,
        "续约窗秒数": 秒数,
        "全部规": dict(规),
    }


def 规版本内(conn) -> dict:
    """在调用方事务内读取现行规与认规版本，供续约 / 互证只认现行规。"""
    规 = {r["键"]: r["值"] for r in conn.execute("SELECT 键,值 FROM 租账规")}
    row = conn.execute(
        "SELECT 版本号,指纹 FROM 租账规版本 ORDER BY 版本号 DESC LIMIT 1"
    ).fetchone()
    return _装规版本(规, row)


def 租账规() -> dict:
    conn = 连接()
    try:
        rows = conn.execute("SELECT 键,值 FROM 租账规").fetchall()
        return {r["键"]: r["值"] for r in rows}
    finally:
        conn.close()


def 当前规版本() -> dict:
    conn = 连接()
    try:
        return 规版本内(conn)
    finally:
        conn.close()


def 现行续约窗秒数() -> int:
    return 当前规版本()["续约窗秒数"]


def 改租账规(body: dict) -> dict:
    """换版闸口：独占写锁下改规，旧规指纹写入旁路切流册并归档。"""
    conn = 连接()
    try:
        conn.execute("BEGIN IMMEDIATE")
        旧版 = 规版本内(conn)
        规 = dict(旧版["全部规"])
        for k, v in body.items():
            键 = 校验.非空("键", k)
            if 键 == 续约窗键:
                值 = str(校验.正整数(续约窗键, 校验.非空("值", v), 下限=1, 上限=86400))
            else:
                值 = 校验.非空("值", v)
            规[键] = 值
            conn.execute(
                "INSERT INTO 租账规(键,值) VALUES (?,?) ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
                (键, 值),
            )
        新指纹 = 校验.规指纹(规)
        if 新指纹 != 旧版["算指纹"]:
            新版本号 = 旧版["版本号"] + 1
            时刻 = 校验.此刻()
            conn.execute(
                "INSERT INTO 租账规版本(版本号,指纹,时刻) VALUES (?,?,?)",
                (新版本号, 新指纹, 时刻),
            )
            # 旧规裁决进只读归档
            conn.execute(
                """INSERT INTO 租账规归档(版本号,指纹,规内容,归档时) VALUES (?,?,?,?)""",
                (
                    旧版["版本号"],
                    旧版["指纹"],
                    json.dumps(旧版["全部规"], ensure_ascii=False, sort_keys=True),
                    时刻,
                ),
            )
            # 换版瞬间的规认规指纹写入旁路切流册
            conn.execute(
                """INSERT INTO 旁路切流册(时刻,旧版本,新版本,旧指纹,新指纹,变更键)
                   VALUES (?,?,?,?,?,?)""",
                (
                    时刻,
                    旧版["版本号"],
                    新版本号,
                    旧版["指纹"],
                    新指纹,
                    ",".join(sorted(body)),
                ),
            )
            _留痕(conn, "租账规换版", 详情=f"{旧版['指纹']}→{新指纹}")
        conn.commit()
        return 租账规()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def 切流册() -> list:
    conn = 连接()
    try:
        return [
            dict(r)
            for r in conn.execute("SELECT * FROM 旁路切流册 ORDER BY 编号 DESC").fetchall()
        ]
    finally:
        conn.close()


def 规归档() -> list:
    conn = 连接()
    try:
        return [
            dict(r)
            for r in conn.execute("SELECT * FROM 租账规归档 ORDER BY 编号 DESC").fetchall()
        ]
    finally:
        conn.close()


def _留痕(conn, 操作: str, 详情: str = "") -> None:
    conn.execute(
        "INSERT INTO 操作留痕(时刻,操作,详情) VALUES (?,?,?)",
        (校验.此刻(), 操作, 详情),
    )


def 概览() -> dict:
    conn = 连接()
    try:
        def c(sql, *a):
            return conn.execute(sql, a).fetchone()[0]

        return {
            "资源池数": c("SELECT COUNT(*) FROM 资源池"),
            "启用池": c("SELECT COUNT(*) FROM 资源池 WHERE 启用=1"),
            "租约总数": c("SELECT COUNT(*) FROM 租约"),
            "待生效": c("SELECT COUNT(*) FROM 租约 WHERE 状态='待生效'"),
            "生效中": c("SELECT COUNT(*) FROM 租约 WHERE 状态 IN ('生效中','已续约')"),
            "已回收": c("SELECT COUNT(*) FROM 租约 WHERE 状态='已回收'"),
            "心跳条数": c("SELECT COUNT(*) FROM 心跳"),
            "回收匣待处置": c("SELECT COUNT(*) FROM 回收匣 WHERE 状态='待回收'"),
            "互证报告数": c("SELECT COUNT(*) FROM 互证报告"),
            "租账规": 租账规(),
            "规版本": 当前规版本(),
        }
    finally:
        conn.close()


def 仓情() -> dict:
    return {
        "主链": "资源池 → 申领租约 → 心跳续约 → 到期回收匣 → 租账互证对齐池占用",
        "领域": "应用开发全栈 · 资源租约台",
        "技术": "FastAPI + 多页原生 JS · 左侧栏冷灰琥珀",
    }


def 资源池列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 资源池 ORDER BY 池键").fetchall()]
    finally:
        conn.close()


def 租约列表(状态: str | None = None) -> list:
    conn = 连接()
    try:
        if 状态:
            rows = conn.execute(
                "SELECT * FROM 租约 WHERE 状态=? ORDER BY 更新时 DESC", (状态,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM 租约 ORDER BY 更新时 DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def 租约一条(租约号: str) -> dict | None:
    conn = 连接()
    try:
        row = conn.execute("SELECT * FROM 租约 WHERE 租约号=?", (租约号,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def 心跳列表(租约号: str | None = None) -> list:
    conn = 连接()
    try:
        if 租约号:
            rows = conn.execute(
                "SELECT * FROM 心跳 WHERE 租约号=? ORDER BY 时刻 DESC", (租约号,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM 心跳 ORDER BY 时刻 DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def 回收列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 回收匣 ORDER BY 入匣时 DESC").fetchall()]
    finally:
        conn.close()


def 互证列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 互证报告 ORDER BY 报告号 DESC").fetchall()]
    finally:
        conn.close()


def 留痕列表() -> list:
    conn = 连接()
    try:
        return [
            dict(r)
            for r in conn.execute("SELECT * FROM 操作留痕 ORDER BY 编号 DESC LIMIT 80").fetchall()
        ]
    finally:
        conn.close()

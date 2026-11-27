from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from app.db import 连接
from app.services import 校验, 说明


def _留痕(conn, 操作, 租约号, 详情=""):
    conn.execute(
        "INSERT INTO 操作留痕(时刻,操作,租约号,详情) VALUES (?,?,?,?)",
        (校验.此刻(), 操作, 租约号, 详情),
    )


def _认现行规(conn) -> dict:
    现行 = 说明.规版本内(conn)
    if not 现行["规一致"]:
        raise ValueError("租账规版本与规约不一致，须先在租账规页重存")
    return 现行


def 发心跳(body: dict) -> dict:
    租约号 = 校验.租约号(body.get("租约号"))
    模拟失败 = bool(body.get("模拟失败"))
    # 换版后的续约口径：成功延时只认现行租账规，拒绝旧版「延长分钟」入参。
    if "延长分钟" in body:
        raise ValueError("续约只认现行租账规的续约窗秒数，不接受延长分钟")
    conn = 连接()
    try:
        row = conn.execute("SELECT * FROM 租约 WHERE 租约号=?", (租约号,)).fetchone()
        if not row:
            raise ValueError("无此租约")
        if row["状态"] not in ("生效中", "已续约", "待生效"):
            raise ValueError("当前状态不可心跳")
        if row["状态"] == "待生效":
            raise ValueError("请先激活租约再发心跳")

        心跳号 = f"hb-{uuid.uuid4().hex[:8]}"
        时刻 = 校验.此刻()
        结果 = "失败" if 模拟失败 else "成功"
        说明文 = str(body.get("说明") or "页面手动心跳")
        延迟 = int(body.get("延迟毫秒") or 35)

        if 结果 == "失败":
            conn.execute(
                """INSERT INTO 心跳(心跳号,租约号,时刻,结果,延迟毫秒,延时秒数,规秒数,规版本,规指纹,说明)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (心跳号, 租约号, 时刻, 结果, 延迟, 0, 0, 0, "", 说明文),
            )
            _留痕(conn, "心跳续约", 租约号, 结果)
            conn.commit()
            return {"心跳号": 心跳号, "租约号": 租约号, "结果": 结果, "状态": row["状态"]}

        # 读规在锁外，写回前在写锁内复核认规指纹：规已换版则旧规续约拒回刷。
        读规 = _认现行规(conn)
        秒数 = int(读规["续约窗秒数"])
        if 秒数 < 1 or 秒数 > 86400:
            raise ValueError("现行续约窗秒数不合法")
        新到期 = datetime.now(timezone.utc) + timedelta(seconds=秒数)
        iso = 新到期.strftime("%Y-%m-%dT%H:%M:%SZ")

        conn.isolation_level = None
        conn.execute("BEGIN IMMEDIATE")
        try:
            现行 = _认现行规(conn)
            if 现行["指纹"] != 读规["指纹"]:
                conn.execute("ROLLBACK")
                raise ValueError("租账规已换版，旧规续约拒回刷")
            conn.execute(
                """INSERT INTO 心跳(心跳号,租约号,时刻,结果,延迟毫秒,延时秒数,规秒数,规版本,规指纹,说明)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (
                    心跳号,
                    租约号,
                    时刻,
                    结果,
                    延迟,
                    秒数,
                    秒数,
                    现行["版本号"],
                    现行["指纹"],
                    说明文,
                ),
            )
            conn.execute(
                """UPDATE 租约 SET 状态='已续约', 到期时刻=?, 续约次数=续约次数+1, 更新时=?
                   WHERE 租约号=?""",
                (iso, 校验.此刻(), 租约号),
            )
            _留痕(conn, "心跳续约", 租约号, f"成功 {秒数}s 规{现行['版本号']}")
            conn.execute("COMMIT")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise

        return {
            "心跳号": 心跳号,
            "租约号": 租约号,
            "结果": 结果,
            "新到期时刻": iso,
            "状态": "已续约",
            "延迟毫秒": 延迟,
            "延时秒数": 秒数,
            "规秒数": 秒数,
            "规版本": 现行["版本号"],
            "规指纹": 现行["指纹"],
        }
    finally:
        conn.close()


def 批量心跳(租约号列表: list[str]) -> list:
    out = []
    for lid in 租约号列表:
        try:
            out.append(发心跳({"租约号": lid}))
        except ValueError as e:
            out.append({"租约号": lid, "错误": str(e)})
    return out


def 最近失败次数(租约号: str, 窗口: int = 5) -> int:
    conn = 连接()
    try:
        rows = conn.execute(
            "SELECT 结果 FROM 心跳 WHERE 租约号=? ORDER BY 时刻 DESC LIMIT ?",
            (租约号, 窗口),
        ).fetchall()
        return sum(1 for r in rows if r["结果"] != "成功")
    finally:
        conn.close()

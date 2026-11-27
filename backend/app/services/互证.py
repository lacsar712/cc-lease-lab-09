from __future__ import annotations

from app.db import 连接
from app.services import 校验, 说明


def _规认明细(conn) -> dict:
    现行 = 说明.规版本内(conn)
    归档 = {
        r["指纹"]
        for r in conn.execute("SELECT 指纹 FROM 租账规归档").fetchall()
    }
    合法, 影子, 未知 = [], [], []
    rows = conn.execute(
        """SELECT 心跳号,延时秒数,规秒数,规版本,规指纹 FROM 心跳
           WHERE 结果='成功'"""
    ).fetchall()
    for r in rows:
        if int(r["延时秒数"]) <= 0:
            # 换版前的历史心跳无规口径，不计合法也不计影子
            continue
        指纹 = str(r["规指纹"])
        if 指纹 == 现行["指纹"]:
            if int(r["延时秒数"]) == int(现行["续约窗秒数"]):
                合法.append(r["心跳号"])
            else:
                # 挂现行指纹却写错秒数：口径自相矛盾，按影子处理
                影子.append(r["心跳号"])
        elif 指纹 in 归档:
            # 认规路径分两轨：热路径看现行指纹，冷路径看只读归档
            影子.append(r["心跳号"])
        else:
            未知.append(r["心跳号"])
    return {
        "合法续约": 合法,
        "旧规影子": 影子,
        "未知规口径": 未知,
        "旧规影子数": len(影子),
        "未知规数": len(未知),
        "现行指纹": 现行["指纹"],
        "现行版本": 现行["版本号"],
        "现行秒数": int(现行["续约窗秒数"]),
        "归档指纹": sorted(归档),
    }


def 跑一次() -> dict:
    conn = 连接()
    try:
        租约总数 = conn.execute("SELECT COUNT(*) FROM 租约").fetchone()[0]
        生效 = conn.execute(
            "SELECT COUNT(*) FROM 租约 WHERE 状态 IN ('生效中','已续约')"
        ).fetchone()[0]
        待回收 = conn.execute("SELECT COUNT(*) FROM 回收匣 WHERE 状态='待回收'").fetchone()[0]
        池已占合计 = conn.execute("SELECT COALESCE(SUM(已占),0) FROM 资源池").fetchone()[0]
        占用按租约 = conn.execute(
            "SELECT COUNT(*) FROM 租约 WHERE 状态 IN ('生效中','已续约','待生效')"
        ).fetchone()[0]
        规认 = _规认明细(conn)
        差异 = []
        if int(池已占合计) != int(占用按租约):
            差异.append(f"池已占合计 {池已占合计} 与未回收租约数 {占用按租约} 不一致")
        禁用池租约 = conn.execute(
            """SELECT l.租约号 FROM 租约 l JOIN 资源池 p ON l.池键=p.池键
               WHERE p.启用=0 AND l.状态 IN ('生效中','已续约')"""
        ).fetchall()
        if 禁用池租约:
            差异.append(
                "禁用池仍有生效租约: " + ",".join(r["租约号"] for r in 禁用池租约)
            )
        待生效过期 = conn.execute(
            """SELECT 租约号 FROM 租约 WHERE 状态='待生效'
               AND 到期时刻 < datetime('now')"""
        ).fetchall()
        if 待生效过期:
            差异.append("待生效但已过期: " + ",".join(r["租约号"] for r in 待生效过期))
        if 规认["旧规影子"]:
            差异.append(
                "旧规影子未按现行规: " + ",".join(规认["旧规影子"])
            )
        if 规认["未知规口径"]:
            差异.append(
                "心跳认规指纹不在现行或归档: " + ",".join(规认["未知规口径"])
            )
        对齐 = len(差异) == 0
        结论 = "租账互证通过" if 对齐 else "租账互证发现差异"
        摘要 = "；".join(差异) if 差异 else "资源池占用与租约台账一致"
        时刻 = 校验.此刻()
        conn.execute(
            """INSERT INTO 互证报告(时刻,结论,差异摘要,租约总数,生效中数,待回收数,池已占合计,是否对齐)
               VALUES (?,?,?,?,?,?,?,?)""",
            (时刻, 结论, 摘要, 租约总数, 生效, 待回收, 池已占合计, 1 if 对齐 else 0),
        )
        报告号 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO 操作留痕(时刻,操作,详情) VALUES (?,?,?)",
            (时刻, "跑租账互证", 摘要),
        )
        conn.commit()
        return {
            "报告号": 报告号,
            "时刻": 时刻,
            "结论": 结论,
            "差异摘要": 摘要,
            "是否全部对齐": 对齐,
            "租约总数": 租约总数,
            "生效中数": 生效,
            "待回收数": 待回收,
            "池已占合计": 池已占合计,
            "按租约计占用": 占用按租约,
            "现行规指纹": 规认["现行指纹"],
            "现行规版本": 规认["现行版本"],
            "现行续约窗秒数": 规认["现行秒数"],
            "合法续约": 规认["合法续约"],
            "旧规影子": 规认["旧规影子"],
            "旧规影子数": 规认["旧规影子数"],
            "未知规口径": 规认["未知规口径"],
            "未知规数": 规认["未知规数"],
        }
    finally:
        conn.close()

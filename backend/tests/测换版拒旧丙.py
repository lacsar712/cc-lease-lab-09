"""争用失败测：两路同时改规与续约并打各留一行旧口径，这支也红。

换版闸口必须让续约只认现行规：续约读规之后若发现规已被换版，旧规续约
拒回刷（不得静默按旧秒数延时）；换版记录进旁路切流册。
"""
from __future__ import annotations

import os
import tempfile
import threading
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ["数据目录"] = _tmp
os.environ["夹具目录"] = str(Path(__file__).resolve().parents[2] / "fixtures")

from app import seed  # noqa: E402
from app.services import 夹具, 说明, 续约  # noqa: E402


def _重置():
    from app import db

    p = db.库路径
    if p.exists():
        p.unlink()
    seed.初始化库()


def setup_module():
    _重置()


def test_续约读规后被换版须拒回刷():
    _重置()
    体 = 夹具.读取("旧规续约")
    项 = 体["租约"][0]
    夹具.批量申领("旧规续约")
    旧秒 = int(体["旧规心跳"][0]["秒数"])
    新秒 = 旧秒 + 90

    说明.改租账规({"续约窗秒数": str(旧秒)})
    旧版 = 说明.当前规版本()
    assert 旧版["续约窗秒数"] == 旧秒

    # 确定性交错：续约先读规，读规返回前另一路完成换版。
    原读 = 说明.规版本内
    调用 = {"次数": 0}

    def 探针(conn):
        out = 原读(conn)
        调用["次数"] += 1
        if 调用["次数"] == 1:
            t = threading.Thread(target=说明.改租账规, args=({"续约窗秒数": str(新秒)},))
            t.start()
            t.join()
        return out

    说明.规版本内 = 探针
    try:
        try:
            回 = 续约.发心跳({"租约号": 项["租约号"]})
        except ValueError as e:
            assert "旧规" in str(e) or "换版" in str(e), f"拒回刷原因不明: {e}"
            回 = None
    finally:
        说明.规版本内 = 原读

    assert 回 is None, "续约在换版后仍静默成功按旧规延时"
    assert 说明.心跳列表(项["租约号"]) == [], "旧规续约仍落库"
    租约行 = 说明.租约一条(项["租约号"])
    assert 租约行["续约次数"] == 0, "旧规续约仍回刷了租约"

    新版 = 说明.当前规版本()
    assert 新版["续约窗秒数"] == 新秒
    assert 新版["指纹"] != 旧版["指纹"]

    # 换版记录写入旁路切流册
    册 = 说明.切流册()
    assert 册, "换版未写入旁路切流册"
    assert 册[0]["新指纹"] == 新版["指纹"]
    assert 册[0]["旧指纹"] == 旧版["指纹"]
    assert 册[0]["新版本"] == 新版["版本号"]
    assert 册[0]["旧版本"] == 旧版["版本号"]

    # 旧规裁决进只读归档
    归档 = 说明.规归档()
    assert 归档 and 归档[0]["指纹"] == 旧版["指纹"]

    # 重发一次：必须按新规落延时
    回2 = 续约.发心跳({"租约号": 项["租约号"]})
    assert 回2["结果"] == "成功"
    assert 回2["延时秒数"] == 新秒
    assert 回2["规指纹"] == 新版["指纹"]


def test_两路并打只留现行规口径():
    _重置()
    体 = 夹具.读取("旧规续约")
    项 = 体["租约"][0]
    夹具.批量申领("旧规续约")
    旧秒 = int(体["旧规心跳"][0]["秒数"])
    新秒 = 旧秒 + 45
    说明.改租账规({"续约窗秒数": str(旧秒)})

    起跑 = threading.Barrier(2)
    错 = []

    def 换版():
        起跑.wait()
        try:
            说明.改租账规({"续约窗秒数": str(新秒)})
        except Exception as e:  # pragma: no cover
            错.append(e)

    def 续约路():
        起跑.wait()
        try:
            续约.发心跳({"租约号": 项["租约号"]})
        except ValueError:
            pass

    t1 = threading.Thread(target=换版)
    t2 = threading.Thread(target=续约路)
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert not 错

    现行 = 说明.当前规版本()
    for 行 in 说明.心跳列表(项["租约号"]):
        assert 行["延时秒数"] == 行["规秒数"], "同一行内延时与规秒数不一"
        if 行["规指纹"] == 现行["指纹"]:
            assert 行["延时秒数"] == 新秒, "挂现行指纹却写旧秒数"
    # 若旧规行先落，它必须被互证标成影子，不得混作现行
    旧规行 = [r for r in 说明.心跳列表(项["租约号"]) if r["规指纹"] != 现行["指纹"]]
    if 旧规行:
        from app.services import 互证

        报 = 互证.跑一次()
        assert set(报["旧规影子"]) >= {r["心跳号"] for r in 旧规行}
        assert 报["是否全部对齐"] is False

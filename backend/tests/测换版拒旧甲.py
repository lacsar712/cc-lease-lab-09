"""失败测甲：规已换新仍按旧秒数延时，首红落下。

复现键：夹具「旧规续约」。换版后发心跳，成功延时必须等于现行租账规的
续约窗秒数；旧秒数不得再写成延时。
"""
from __future__ import annotations

import os
import tempfile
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


def test_换版后心跳只认现行续约窗秒数():
    体 = 夹具.读取("旧规续约")
    项 = 体["租约"][0]
    夹具.批量申领("旧规续约")
    旧秒 = int(体["旧规心跳"][0]["秒数"])
    新秒 = 旧秒 + 60

    # 人先在租账规页把旧秒数换成新秒数
    说明.改租账规({"续约窗秒数": str(新秒)})
    现行 = 说明.当前规版本()
    assert 现行["续约窗秒数"] == 新秒

    # 续约心跳页随后发心跳：成功延时必须按现行规写成新秒数
    回 = 续约.发心跳({"租约号": 项["租约号"]})
    assert 回["结果"] == "成功"
    assert 回["规秒数"] == 新秒, "续约回报仍按旧规口径"
    assert 回["延时秒数"] == 新秒, "续约仍用旧秒数写成成功延时"
    assert 回["规指纹"] == 现行["指纹"]

    # 详情与列表同认
    行 = 说明.心跳列表(项["租约号"])[0]
    assert 行["延时秒数"] == 新秒
    assert 行["规秒数"] == 新秒
    assert 行["规版本"] == 现行["版本号"]
    assert 行["规指纹"] == 现行["指纹"]
    assert 行["延时秒数"] != 旧秒, "换版后旧秒数不得再写成延时"

    # 租约台所见同认：到期时刻 = 心跳时刻 + 新秒，续约次数 +1
    from app.services import 校验

    到期 = 校验.解析时刻(说明.租约一条(项["租约号"])["到期时刻"])
    心跳时 = 校验.解析时刻(行["时刻"])
    assert (到期 - 心跳时).total_seconds() == 新秒, "租约台到期未按新规秒数落"
    assert 说明.租约一条(项["租约号"])["续约次数"] == 1

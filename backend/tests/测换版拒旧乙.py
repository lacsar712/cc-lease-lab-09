"""失败测乙：互证把旧规影子误标成新规合法延时，次红落下。

换版前按旧规落下一条心跳，换版后互证必须把它识别为「旧规影子」并计入
差异，不得当作新规合法延时放过。
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ["数据目录"] = _tmp
os.environ["夹具目录"] = str(Path(__file__).resolve().parents[2] / "fixtures")

from app import seed  # noqa: E402
from app.services import 夹具, 互证, 说明, 续约  # noqa: E402


def _重置():
    from app import db

    p = db.库路径
    if p.exists():
        p.unlink()
    seed.初始化库()


def setup_module():
    _重置()


def test_互证不得把旧规影子标成新规合法延时():
    _重置()
    体 = 夹具.读取("旧规续约")
    项 = 体["租约"][0]
    夹具.批量申领("旧规续约")
    旧秒 = int(体["旧规心跳"][0]["秒数"])
    新秒 = 旧秒 + 60

    # 换版前：旧规下落一条心跳
    说明.改租账规({"续约窗秒数": str(旧秒)})
    旧版 = 说明.当前规版本()
    旧回 = 续约.发心跳({"租约号": 项["租约号"]})
    assert 旧回["结果"] == "成功"

    # 换版：人改规
    说明.改租账规({"续约窗秒数": str(新秒)})
    新版 = 说明.当前规版本()
    assert 新版["指纹"] != 旧版["指纹"]

    # 换版后：再落一条新规心跳
    新回 = 续约.发心跳({"租约号": 项["租约号"]})
    assert 新回["规秒数"] == 新秒

    报 = 互证.跑一次()
    assert 报["旧规影子"] == [旧回["心跳号"]], "互证未识别旧规影子"
    assert 报["旧规影子数"] == 1
    assert 旧回["心跳号"] not in 报["合法续约"], "旧规影子被误标成新规合法延时"
    assert 新回["心跳号"] in 报["合法续约"]
    assert 报["是否全部对齐"] is False, "旧规影子未计入差异"
    assert "旧规影子" in 报["差异摘要"]

    # 热路径写库的互证报告同样不得放过影子
    最新 = 说明.互证列表()[0]
    assert "旧规影子" in 最新["差异摘要"]
    assert 最新["是否对齐"] == 0

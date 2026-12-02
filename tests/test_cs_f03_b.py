# -*- coding: utf-8 -*-
"""失败测乙（cs_f03_b）：把未关超温影标成齐套的对账灯。

落点：excursion_svc 开关。齐套对账灯必须读 excursion 真实开关，
未关事件存在时，任何把该箱读成“齐套”的对账结论都必须打红。
红因：当前 excursion_svc 只做本表 CRUD，未向贯验齐套对账暴露
      带拒因的灯态，页面/册子可凭一次写入把未关箱影标齐套。
"""
from __future__ import annotations

import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

from seed import seed_data  # noqa: E402
from db import connect, now_iso  # noqa: E402
from services import excursion_svc, logger_svc, intake_svc  # noqa: E402
from services import linkage  # noqa: E402

BOX = "穗冷托21"


def _seed_open_excursion_box() -> None:
    seed_data()
    intake_svc.create_item(
        {
            "lot_no": "LOT-SL21",
            "box_code": BOX,
            "lane_code": "L-A2",
            "product_sku": "SKU-VAX-9",
            "qty": 10,
            "status": "正式收货",
        },
        "fixture",
    )
    logger_svc.create_item(
        {"box_code": BOX, "logger_no": "LOG-SL21", "status": "有效"},
        "fixture",
    )
    excursion_svc.create_item(
        {"box_code": BOX, "peak_c": 11.8, "threshold_c": 8.0, "status": "未关"},
        "fixture",
    )


def test_kit_light_red_while_excursion_open():
    _seed_open_excursion_box()

    # 模拟“偷过的贯验影灌”：绕过受闸写口，直插册子造一条齐套影行。
    # 齐套对账灯必须以 excursion 真实开关为准，不认这条影子齐套。
    ts = now_iso()
    with connect() as conn:
        conn.execute(
            "INSERT INTO handoff_survey(survey_no, box_code, kit_light, status, "
            "concluded_at, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            ("SV-SL21-SHADOW", BOX, "齐套", "待贯验", None, "影灌", ts, ts),
        )
        conn.commit()

    lamp = excursion_svc.kit_reconciliation_lamp(BOX)
    assert lamp["box_code"] == BOX
    assert lamp["green"] is False
    assert any("超温" in r for r in lamp["reasons"])
    assert lamp["open_excursion"] is True
    # 灯不得只信 handoff_survey 的影子齐套：册里写着齐套，灯仍须红
    shadow = linkage.survey_status(BOX)
    assert shadow is not None and shadow["kit_light"] == "齐套"
    assert lamp["green"] is False


def test_kit_light_green_after_excursion_closed():
    _seed_open_excursion_box()
    exc_id = linkage.open_excursions(BOX)[0]["id"]
    excursion_svc.update_status(exc_id, "已关", "值班长")

    lamp = excursion_svc.kit_reconciliation_lamp(BOX)
    assert lamp["open_excursion"] is False
    assert all("超温" not in r for r in lamp["reasons"])

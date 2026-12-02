# -*- coding: utf-8 -*-
"""失败测甲（cs_f03_a）：超温未关仍写入正式贯验且行数上涨。

落点：survey_svc 贯验写口。
红因：当前 create_item 不联检 excursion，未关超温下
      “齐套/已贯验”照样进 handoff_survey 正式集合，行数上涨。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

from db import connect  # noqa: E402
from seed import seed_data  # noqa: E402
from services import excursion_svc, logger_svc, intake_svc, survey_svc  # noqa: E402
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


def _formal_rows() -> int:
    with connect() as conn:
        return int(
            conn.execute(
                "SELECT COUNT(*) AS c FROM handoff_survey "
                "WHERE box_code=? AND kit_light=? AND status=?",
                (BOX, "齐套", "已贯验"),
            ).fetchone()["c"]
        )


def test_open_excursion_blocks_formal_survey():
    _seed_open_excursion_box()
    assert linkage.has_open_excursion(BOX) is True
    before = _formal_rows()

    with pytest.raises(ValueError) as exc:
        survey_svc.create_item(
            {
                "survey_no": "SV-SL21-A",
                "box_code": BOX,
                "kit_light": "齐套",
                "status": "已贯验",
            },
            "交班甲",
        )
    assert "超温" in str(exc.value)

    # 正式贯验不得增加
    assert _formal_rows() == before
    # 未关事件仍开着，不许为放行而偷偷关事件
    assert linkage.has_open_excursion(BOX) is True


def test_formal_survey_allowed_after_excursion_closed():
    _seed_open_excursion_box()
    exc_id = linkage.open_excursions(BOX)[0]["id"]
    excursion_svc.update_status(exc_id, "已关", "值班长")
    assert linkage.has_open_excursion(BOX) is False

    item = survey_svc.create_item(
        {
            "survey_no": "SV-SL21-OK",
            "box_code": BOX,
            "kit_light": "齐套",
            "status": "已贯验",
        },
        "交班甲",
    )
    assert item["status"] == "已贯验"
    assert _formal_rows() == 1
    # 对已贯验行重复置同状态是幂等改写，不该被同箱唯一闸误拒
    again = survey_svc.update_status(item["id"], "已贯验", "交班甲")
    assert again["status"] == "已贯验"
    assert _formal_rows() == 1


def test_status_flip_to_formal_blocked_while_excursion_open():
    # 事件打开前先留一条 齐套/待贯验 行，事件打开后不得靠改状态翻成正式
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
    pending = survey_svc.create_item(
        {
            "survey_no": "SV-SL21-PRE",
            "box_code": BOX,
            "kit_light": "齐套",
            "status": "待贯验",
        },
        "交班甲",
    )
    excursion_svc.create_item(
        {"box_code": BOX, "peak_c": 11.8, "threshold_c": 8.0, "status": "未关"},
        "fixture",
    )
    before = _formal_rows()
    with pytest.raises(ValueError) as exc:
        survey_svc.update_status(pending["id"], "已贯验", "交班甲")
    assert "超温" in str(exc.value)
    assert _formal_rows() == before
    assert linkage.has_open_excursion(BOX) is True

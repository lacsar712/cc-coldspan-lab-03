# -*- coding: utf-8 -*-
"""争用失败测（cs_f03_c）：同一箱号连续两次贯验都写成正式。

落点：intake_svc 箱号争用。交班两人前后脚对同一箱点贯验，
箱锁空着时正式贯验行会叠成两笔；必须由箱号争用闸保证
“同一箱不出现第二行正式贯验”，且未关超温先拦。
红因：当前无任何同箱串行/唯一性闸，两个并发写都成功。
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

from db import connect  # noqa: E402
from seed import seed_data  # noqa: E402
from services import excursion_svc, intake_svc, logger_svc, survey_svc  # noqa: E402
from services import linkage  # noqa: E402

BOX = "穗冷托21"


def _seed_ready_box(*, open_excursion: bool) -> None:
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
    if open_excursion:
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


def test_concurrent_surveys_open_excursion_both_rejected():
    _seed_ready_box(open_excursion=True)
    assert linkage.has_open_excursion(BOX) is True

    barrier = threading.Barrier(2)
    errors: list[Exception] = []

    def submit(survey_no: str) -> None:
        barrier.wait()
        try:
            survey_svc.create_item(
                {
                    "survey_no": survey_no,
                    "box_code": BOX,
                    "kit_light": "齐套",
                    "status": "已贯验",
                },
                "交班人",
            )
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    t1 = threading.Thread(target=submit, args=("SV-SL21-R1",))
    t2 = threading.Thread(target=submit, args=("SV-SL21-R2",))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert len(errors) == 2
    assert all("超温" in str(e) for e in errors)
    assert _formal_rows() == 0
    assert linkage.has_open_excursion(BOX) is True


def test_concurrent_surveys_only_one_formal_row():
    _seed_ready_box(open_excursion=False)

    barrier = threading.Barrier(2)
    errors: list[Exception] = []

    def submit(survey_no: str) -> None:
        barrier.wait()
        try:
            survey_svc.create_item(
                {
                    "survey_no": survey_no,
                    "box_code": BOX,
                    "kit_light": "齐套",
                    "status": "已贯验",
                },
                "交班人",
            )
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    t1 = threading.Thread(target=submit, args=("SV-SL21-D1",))
    t2 = threading.Thread(target=submit, args=("SV-SL21-D2",))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    # 同一箱不出现第二行正式贯验：恰好一笔成功，另一笔被争用闸拒绝
    assert _formal_rows() == 1
    assert len(errors) == 1
    assert isinstance(errors[0], ValueError)
    assert BOX in str(errors[0])

# -*- coding: utf-8 -*-
"""冷链台测试夹具。

db.py 在导入期即固化 DB_PATH，且本环境 /data 不可写，
因此在任何 backend 模块导入前把 COLDSPAN_DATA 指到会话级临时目录；
每条用例前删库重建，保证测试间互不串数据。
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

_SESSION_DATA = Path(tempfile.mkdtemp(prefix="coldspan-test-"))
os.environ.setdefault("COLDSPAN_DATA", str(_SESSION_DATA))

import sys  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

import pytest  # noqa: E402

from db import BUSINESS_TABLES, DB_PATH  # noqa: E402


@pytest.fixture(autouse=True)
def _fresh_db():
    if DB_PATH.exists():
        DB_PATH.unlink()
    for suffix in ("-wal", "-shm"):
        side = Path(str(DB_PATH) + suffix)
        if side.exists():
            side.unlink()
    from db import ensure_db

    ensure_db()
    yield
    if DB_PATH.exists():
        DB_PATH.unlink()
    for suffix in ("-wal", "-shm"):
        side = Path(str(DB_PATH) + suffix)
        if side.exists():
            side.unlink()

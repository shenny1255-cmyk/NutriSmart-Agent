"""Seed idempotent 3 tài khoản test lộ trình & check-in đến hạn hôm nay (mật khẩu chung `demo1234`).

Chạy từ thư mục `backend/`:
    python scripts/seed_test_plans.py

Tạo: lotrinh7@ (check-in kỳ 1 đợt 7 ngày), lotrinhdau@ (check-in kỳ 1 đợt 15 ngày của
LT 30 ngày), lotrinh30@ (đã qua kỳ 1, đang check-in kỳ 2; ngày mai là ngày thứ 30).
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.database import SessionLocal
from app.services.test_plan_scenarios import seed_test_plan_scenarios


if __name__ == "__main__":
    t0 = time.perf_counter()
    with SessionLocal() as db:
        result = seed_test_plan_scenarios(db)
    elapsed = time.perf_counter() - t0
    print(f"{result['message']} ({elapsed:.2f}s)")
    print(f"today={result['today']}  counts={result['counts']}")
    for acc in result["accounts"]:
        print(f"- {acc['email']} ({acc['password']}): {acc['scenario']}")

"""Seed idempotent bộ 6 tài khoản demo đa tình huống (mật khẩu chung `demo1234`).

Chạy từ thư mục `backend/`:
    python scripts/seed_demo_scenarios.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.database import SessionLocal
from app.services.demo_scenarios import seed_all_demo_scenarios


if __name__ == "__main__":
    t0 = time.perf_counter()
    with SessionLocal() as db:
        result = seed_all_demo_scenarios(db)
    elapsed = time.perf_counter() - t0
    print(f"{result['message']} ({elapsed:.2f}s)")
    for acc in result["accounts"]:
        print(f"- {acc['email']} ({acc['role']} / {acc['password']}): {acc['scenario']}")

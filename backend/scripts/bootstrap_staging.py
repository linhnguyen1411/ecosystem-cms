"""Tạo tài khoản quản trị và registry dịch vụ tối thiểu cho staging (không seed dữ liệu mẫu).

Dùng:
    ADMIN_EMAIL=... ADMIN_PASSWORD='...' python -m scripts.bootstrap_staging
Không tạo affiliate demo, không tạo sự kiện mẫu. Mật khẩu chỉ đọc từ env và không in ra.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.database import build_engine  # noqa: E402
from app.models import SiteProduct, User, utcnow  # noqa: E402
from app.security import hash_password, validate_password_policy  # noqa: E402
from app.services.common import new_id  # noqa: E402
from app.services.services_registry import DEFAULT_SERVICES  # noqa: E402
from app.services.site_config import get_site_url  # noqa: E402


def main() -> int:
    email = (os.environ.get("ADMIN_EMAIL") or "").strip().lower()
    password = os.environ.get("ADMIN_PASSWORD") or ""
    name = (os.environ.get("ADMIN_NAME") or "Staging Admin").strip()
    if not email or not password:
        print("Thiếu ADMIN_EMAIL hoặc ADMIN_PASSWORD.")
        return 1
    ok, message = validate_password_policy(password, email)
    if not ok:
        print(f"Mật khẩu không đạt chính sách: {message}")
        return 1

    engine = build_engine()
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        now = utcnow()
        admin = db.query(User).filter(User.email == email).first()
        created_admin = False
        if not admin:
            admin = User(
                id=new_id("usr"),
                email=email,
                role="super_admin",
                company_id=None,
                version=0,
                data={},
                password_hash=hash_password(password),
                token_version=1,
                status="active",
                name=name,
                must_change_password=False,
                created_at=now,
                updated_at=now,
            )
            db.add(admin)
            db.flush()
            created_admin = True

        site_url = get_site_url()
        created_products = 0
        for item in DEFAULT_SERVICES:
            existing = db.query(SiteProduct).filter(SiteProduct.key == item["key"]).first()
            if existing:
                continue
            db.add(
                SiteProduct(
                    id=new_id("sp"),
                    key=item["key"],
                    name=item["name"],
                    domain=item.get("domain") or (site_url if item["key"] == "bds" else ""),
                    kind=item["kind"],
                    status=item["status"],
                    config=dict(item["config"]),
                    created_at=now,
                    updated_at=now,
                )
            )
            created_products += 1
        db.commit()
        print(
            "Bootstrap staging xong: "
            f"admin={'tao_moi' if created_admin else 'da_co'}, "
            f"site_products_tao_moi={created_products}."
        )
        return 0
    finally:
        db.close()
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())

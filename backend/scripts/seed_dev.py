"""Seed dữ liệu phát triển — TUYỆT ĐỐI không chạy trên production.

Cách dùng:
    export DATABASE_URL=postgresql://...
    export SEED_ADMIN_EMAIL=admin@dev.local
    export SEED_ADMIN_PASSWORD='...'
    python -m scripts.seed_dev

Tạo: tài khoản super admin dev, registry sản phẩm vệ tinh mẫu, affiliate mẫu,
và vài sự kiện đo lường mẫu để xem báo cáo. Idempotent theo khóa.
"""

from __future__ import annotations

import os
import sys
from datetime import timedelta
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.database import build_engine  # noqa: E402
from app.models import (  # noqa: E402
    AffiliateLink,
    AffiliateProduct,
    AnalyticsEvent,
    Base,
    SiteProduct,
    User,
    utcnow,
)
from app.security import hash_password, validate_password_policy  # noqa: E402
from app.services.common import new_id  # noqa: E402
from app.services.site_config import get_brand_name, get_site_url  # noqa: E402

PRODUCTION_ENVS = {"production", "prod"}
PRODUCT_SEEDS = [
    ("houseandlife", "House & Life", "brand", "active", {"path": "/house-and-life", "features": {}}),
    ("bds", "Bất động sản", "flagship", "active", {"path": "/", "features": {"listings": True}}),
    ("varena", "V-Arena", "satellite", "planned", {"path": "/varena", "features": {}}),
    (
        "iqkids",
        "IQ Kids",
        "satellite",
        "active",
        {
            "path": "/iqkids",
            "features": {},
            "public_url": "https://iqkids.houseandlife.vn",
            "admin_url": "https://iqkids.houseandlife.vn/admin",
            "admin_enabled": True,
        },
    ),
    ("nongsan", "Nông Sản Xanh", "satellite", "planned", {"path": "/nongsan", "features": {}}),
    ("giaitri", "Giải trí", "satellite", "planned", {"path": "/giaitri", "features": {}}),
]


def main() -> int:
    settings = get_settings()
    env = (settings.env or "").strip().lower()
    if env in PRODUCTION_ENVS:
        print("Từ chối chạy seed_dev: ENV đang là production.")
        return 1
    email = (os.environ.get("SEED_ADMIN_EMAIL") or "admin@dev.local").strip().lower()
    password = os.environ.get("SEED_ADMIN_PASSWORD") or ""
    if not password:
        print("Thiếu SEED_ADMIN_PASSWORD. Hãy export biến môi trường trước khi chạy seed dev.")
        return 1
    password_ok, password_error = validate_password_policy(password, email)
    if not password_ok:
        print(f"Mật khẩu seed không đạt chính sách: {password_error}")
        return 1

    engine = build_engine()
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(engine)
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
                name="Dev Admin",
                must_change_password=False,
                created_at=now,
                updated_at=now,
            )
            db.add(admin)
            db.flush()
            created_admin = True

        created_products = 0
        for key, name, kind, status, config in PRODUCT_SEEDS:
            existing = db.query(SiteProduct).filter(SiteProduct.key == key).first()
            if existing:
                continue
            domain = get_site_url() if key == "bds" else ("iqkids.houseandlife.vn" if key == "iqkids" else "")
            db.add(
                SiteProduct(
                    id=new_id("sp"),
                    key=key,
                    name=name,
                    domain=domain,
                    kind=kind,
                    status=status,
                    config=config,
                    created_at=now,
                    updated_at=now,
                )
            )
            created_products += 1
        db.flush()

        product = db.query(AffiliateProduct).filter(AffiliateProduct.name == "Demo affiliate").first()
        created_affiliate = 0
        if not product:
            product = AffiliateProduct(
                id=new_id("ap"),
                name="Demo affiliate",
                provider="Demo",
                url="https://example.com/demo",
                status="active",
                meta={"seeded": True},
                created_at=now,
                updated_at=now,
            )
            db.add(product)
            db.flush()
            created_affiliate += 1
        link = db.query(AffiliateLink).filter(AffiliateLink.slug == "demo-affiliate").first()
        if not link:
            link = AffiliateLink(
                id=new_id("al"),
                product_id=product.id,
                slug="demo-affiliate",
                target_url="https://example.com/demo",
                context_key="utility:loan",
                status="active",
                created_at=now,
            )
            db.add(link)
            db.flush()
            created_affiliate += 1

        sample_events = 0
        has_events = (
            db.query(AnalyticsEvent)
            .filter(AnalyticsEvent.event_type == "affiliate_click")
            .first()
            is not None
        )
        if not has_events:
            for offset, event_type in enumerate(("page_view", "property_view", "call_click", "affiliate_click")):
                db.add(
                    AnalyticsEvent(
                        occurred_at=now - timedelta(minutes=10 - offset),
                        site_key="bds",
                        session_id="dev-seed-session",
                        event_type=event_type,
                        entity_type="affiliate_link" if event_type == "affiliate_click" else "property",
                        entity_id=link.id if event_type == "affiliate_click" else "dev-seed-property",
                        page_path=f"/a/{link.slug}" if event_type == "affiliate_click" else "/",
                        utm_source="dev-seed",
                        device="desktop",
                        meta=(
                            {
                                "slug": link.slug,
                                "product_id": product.id,
                                "context_key": link.context_key,
                            }
                            if event_type == "affiliate_click"
                            else {"seeded": True}
                        ),
                    )
                )
                sample_events += 1
        db.commit()
        print(
            "Seed dev xong: "
            f"admin={'tao_moi' if created_admin else 'da_co'} ({email}), "
            f"site_products_tao_moi={created_products}, "
            f"affiliate_tao_moi={created_affiliate}, "
            f"events_mau={sample_events}, brand={get_brand_name()}."
        )
        return 0
    finally:
        db.close()
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())

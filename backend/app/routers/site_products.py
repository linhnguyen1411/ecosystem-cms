"""Registry sản phẩm vệ tinh (core.site_products)."""

from __future__ import annotations

import re

from fastapi import APIRouter, Body, Depends, Path
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import SiteProduct, utcnow
from ..responses import raise_error, success
from ..services.audit import write_audit
from ..services.common import iso_or_none, new_id

router = APIRouter()

KEY_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{1,31}$")
ALLOWED_KINDS = {"brand", "flagship", "satellite", "internal"}
ALLOWED_STATUSES = {"active", "inactive", "planned"}
PUBLIC_CONFIG_KEYS = ("path", "features", "brand", "hotline", "theme")


class SiteProductCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    key: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=1, max_length=200)
    domain: str = Field(default="", max_length=255)
    kind: str = Field(default="satellite", max_length=32)
    status: str = Field(default="active", max_length=32)
    config: dict = Field(default_factory=dict)

    @field_validator("key")
    @classmethod
    def validate_key(cls, value: str) -> str:
        cleaned = value.lower()
        if not KEY_PATTERN.match(cleaned):
            raise ValueError("Mã sản phẩm chỉ gồm chữ thường, số, gạch/dấu gạch dưới (2-32 ký tự).")
        return cleaned

    @field_validator("kind")
    @classmethod
    def validate_kind(cls, value: str) -> str:
        if value not in ALLOWED_KINDS:
            raise ValueError("Loại sản phẩm không hợp lệ.")
        return value

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        if value not in ALLOWED_STATUSES:
            raise ValueError("Trạng thái sản phẩm không hợp lệ.")
        return value

    @field_validator("domain")
    @classmethod
    def normalize_domain(cls, value: str) -> str:
        raw = (value or "").strip().lower().rstrip("/")
        if not raw:
            return ""
        if "://" in raw:
            from urllib.parse import urlparse

            raw = urlparse(raw).hostname or ""
        raw = raw.split("/")[0].split(":")[0]
        if raw and not re.match(r"^[a-z0-9.-]+$", raw):
            raise ValueError("Tên miền không hợp lệ.")
        return raw


class SiteProductUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=200)
    domain: str | None = Field(default=None, max_length=255)
    kind: str | None = Field(default=None, max_length=32)
    status: str | None = Field(default=None, max_length=32)
    config: dict | None = None

    @field_validator("kind")
    @classmethod
    def validate_kind(cls, value):
        if value is not None and value not in ALLOWED_KINDS:
            raise ValueError("Loại sản phẩm không hợp lệ.")
        return value

    @field_validator("status")
    @classmethod
    def validate_status(cls, value):
        if value is not None and value not in ALLOWED_STATUSES:
            raise ValueError("Trạng thái sản phẩm không hợp lệ.")
        return value

    @field_validator("domain")
    @classmethod
    def normalize_domain(cls, value):
        if value is None:
            return None
        raw = value.strip().lower().rstrip("/")
        if not raw:
            return ""
        if "://" in raw:
            from urllib.parse import urlparse

            raw = urlparse(raw).hostname or ""
        raw = raw.split("/")[0].split(":")[0]
        if raw and not re.match(r"^[a-z0-9.-]+$", raw):
            raise ValueError("Tên miền không hợp lệ.")
        return raw


def _serialize(row: SiteProduct) -> dict:
    config = row.config if isinstance(row.config, dict) else {}
    return {
        "id": row.id,
        "key": row.key,
        "name": row.name,
        "domain": row.domain or "",
        "kind": row.kind,
        "status": row.status,
        "config": config,
        "path": config.get("path") or "",
        "features": config.get("features") if isinstance(config.get("features"), dict) else {},
        "created_at": iso_or_none(row.created_at),
        "updated_at": iso_or_none(row.updated_at),
    }


def _public_dto(row: SiteProduct) -> dict:
    config = row.config if isinstance(row.config, dict) else {}
    public_config = {key: config[key] for key in PUBLIC_CONFIG_KEYS if key in config}
    return {
        "key": row.key,
        "name": row.name,
        "domain": row.domain or "",
        "kind": row.kind,
        "status": row.status,
        "path": config.get("path") or "",
        "features": config.get("features") if isinstance(config.get("features"), dict) else {},
        "config": public_config,
    }


@router.get("/api/public/site-products")
def public_site_products(db: Session = Depends(get_db)):
    rows = (
        db.query(SiteProduct)
        .filter(SiteProduct.status == "active")
        .order_by(SiteProduct.key.asc())
        .all()
    )
    return success([_public_dto(row) for row in rows])


@router.get("/api/site-products")
def list_site_products(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    rows = db.query(SiteProduct).order_by(SiteProduct.key.asc()).all()
    return success([_serialize(row) for row in rows])


@router.post("/api/site-products")
def create_site_product(
    payload: SiteProductCreate,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    if db.query(SiteProduct).filter(SiteProduct.key == payload.key).first():
        raise_error(409, "Mã sản phẩm vệ tinh đã tồn tại.")
    now = utcnow()
    row = SiteProduct(
        id=new_id("sp"),
        key=payload.key,
        name=payload.name,
        domain=payload.domain,
        kind=payload.kind,
        status=payload.status,
        config=payload.config,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    write_audit(
        db,
        ctx.user.id,
        "create",
        "site_product",
        row.id,
        after={"key": row.key, "name": row.name, "status": row.status},
    )
    db.commit()
    db.refresh(row)
    return success(_serialize(row))


@router.put("/api/site-products/{product_id}")
def update_site_product(
    product_id: str = Path(..., max_length=64),
    payload: SiteProductUpdate = Body(...),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    row = db.query(SiteProduct).filter(SiteProduct.id == product_id).first()
    if not row:
        raise_error(404, "Không tìm thấy sản phẩm vệ tinh.")
    before = {
        "name": row.name,
        "domain": row.domain,
        "kind": row.kind,
        "status": row.status,
        "config": row.config,
    }
    updates = payload.model_dump(exclude_unset=True)
    for field in ("name", "domain", "kind", "status", "config"):
        if field in updates and updates[field] is not None:
            setattr(row, field, updates[field])
    row.updated_at = utcnow()
    write_audit(
        db,
        ctx.user.id,
        "update",
        "site_product",
        row.id,
        before=before,
        after={
            "name": row.name,
            "domain": row.domain,
            "kind": row.kind,
            "status": row.status,
            "config": row.config,
        },
    )
    db.commit()
    db.refresh(row)
    return success(_serialize(row))


@router.get("/api/modules")
def list_cms_modules(ctx: AuthContext = Depends(get_current_auth)):
    ctx.require_scope("settings.system")
    from ..modules import list_modules

    return success(
        {
            "env": get_settings().env,
            "modules": list_modules(),
        }
    )

from urllib.parse import urlparse

from fastapi import APIRouter, Body, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import AdSlot, AffiliateLink, AffiliateProduct, utcnow
from ..responses import raise_error, success
from ..services.affiliate_meta import (
    delete_link_meta,
    get_all_link_meta,
    get_link_meta,
    normalize_meta_payload,
    public_meta_fields,
    save_link_meta,
    validate_revenue_evidence,
)
from ..services.analytics import build_event_fields, record_event
from ..services.audit import write_audit
from ..services.common import iso_or_none, new_id, slugify_value
from ..services.services_registry import known_service_keys, normalize_service_key

router = APIRouter()


def _serialize_product(row: AffiliateProduct) -> dict:
    meta = row.meta if isinstance(row.meta, dict) else {}
    flat = public_meta_fields(meta)
    return {
        "id": row.id,
        "name": row.name,
        "provider": row.provider,
        "url": row.url,
        "status": row.status,
        "metadata": row.meta,
        "service_key": flat["service_key"],
        "commission_note": flat["commission_note"],
        "revenue_note": flat["revenue_note"],
        "revenue_recorded": flat["revenue_recorded"],
        "revenue_evidence_present": flat["revenue_evidence_present"],
        "seeded": bool(meta.get("seeded")),
        "created_at": iso_or_none(row.created_at),
        "updated_at": iso_or_none(row.updated_at),
    }


def _serialize_link(
    row: AffiliateLink,
    product: AffiliateProduct | None = None,
    meta: dict | None = None,
) -> dict:
    link_meta = meta if meta is not None else {}
    dto = {
        "id": row.id,
        "product_id": row.product_id,
        "slug": row.slug,
        "target_url": row.target_url,
        "context_key": row.context_key,
        "status": row.status,
        "created_at": iso_or_none(row.created_at),
    }
    dto.update(public_meta_fields(link_meta))
    if product:
        product_meta = product.meta if isinstance(product.meta, dict) else {}
        dto["product"] = {
            "id": product.id,
            "name": product.name,
            "provider": product.provider,
            "service_key": public_meta_fields(product_meta)["service_key"],
        }
    return dto


def _serialize_ad_slot(row: AdSlot) -> dict:
    return {
        "id": row.id,
        "slot_key": row.slot_key,
        "title": row.title,
        "html": row.html,
        "context_key": row.context_key,
        "is_active": bool(row.is_active),
        "created_at": iso_or_none(row.created_at),
        "updated_at": iso_or_none(row.updated_at),
    }


@router.get("/api/affiliate/products")
def list_products(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    rows = db.query(AffiliateProduct).order_by(AffiliateProduct.created_at.desc()).all()
    return success([_serialize_product(row) for row in rows])


@router.post("/api/affiliate/products")
def create_product(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    name = str(body.get("name") or "").strip()
    if not name:
        raise_error(400, "Vui lòng nhập tên sản phẩm affiliate.")
    raw_meta = body.get("metadata") if isinstance(body.get("metadata"), dict) else {}
    product_meta = normalize_meta_payload(body, raw_meta)
    product_meta = validate_revenue_evidence(product_meta)
    if product_meta.get("service_key"):
        product_meta["service_key"] = normalize_service_key(product_meta["service_key"])
    now = utcnow()
    row = AffiliateProduct(
        id=new_id("ap"),
        name=name,
        provider=str(body.get("provider") or "").strip() or None,
        url=str(body.get("url") or "").strip() or None,
        status=str(body.get("status") or "active"),
        meta=product_meta or None,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    write_audit(db, ctx.user.id, "create", "affiliate_product", row.id, after={"name": row.name})
    db.commit()
    db.refresh(row)
    return success(_serialize_product(row))


@router.put("/api/affiliate/products/{product_id}")
def update_product(
    product_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    row = db.query(AffiliateProduct).filter(AffiliateProduct.id == product_id).first()
    if not row:
        raise_error(404, "Không tìm thấy sản phẩm affiliate.")
    before = {"name": row.name, "status": row.status}
    if "name" in body and str(body.get("name") or "").strip():
        row.name = str(body["name"]).strip()
    for field in ("provider", "url", "status"):
        if field in body:
            value = str(body[field] or "").strip() or None
            setattr(row, field, value if field != "status" else (value or "active"))
    raw_meta = row.meta if isinstance(row.meta, dict) else {}
    merged_meta = dict(raw_meta)
    if "metadata" in body:
        merged_meta = dict(body["metadata"]) if isinstance(body["metadata"], dict) else {}
    merged_meta = normalize_meta_payload(body, merged_meta)
    merged_meta = validate_revenue_evidence(merged_meta)
    if merged_meta.get("service_key"):
        merged_meta["service_key"] = normalize_service_key(merged_meta["service_key"])
    row.meta = merged_meta or None
    row.updated_at = utcnow()
    write_audit(
        db,
        ctx.user.id,
        "update",
        "affiliate_product",
        row.id,
        before=before,
        after={"name": row.name, "status": row.status},
    )
    db.commit()
    db.refresh(row)
    return success(_serialize_product(row))


@router.delete("/api/affiliate/products/{product_id}")
def delete_product(
    product_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    row = db.query(AffiliateProduct).filter(AffiliateProduct.id == product_id).first()
    if not row:
        raise_error(404, "Không tìm thấy sản phẩm affiliate.")
    db.query(AffiliateLink).filter(AffiliateLink.product_id == row.id).update(
        {AffiliateLink.product_id: None}
    )
    write_audit(db, ctx.user.id, "delete", "affiliate_product", row.id, before={"name": row.name})
    db.delete(row)
    db.commit()
    return success(message="Đã xóa sản phẩm affiliate.")


@router.get("/api/affiliate/links")
def list_affiliate_links(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    rows = db.query(AffiliateLink).order_by(AffiliateLink.created_at.desc()).all()
    products = {p.id: p for p in db.query(AffiliateProduct).all()}
    meta_map = get_all_link_meta(db)
    return success(
        [
            _serialize_link(row, products.get(row.product_id), meta_map.get(row.id) or {})
            for row in rows
        ]
    )


@router.post("/api/affiliate/links")
def create_affiliate_link(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    target_url = str(body.get("target_url") or body.get("targetUrl") or "").strip()
    product_id = body.get("product_id") or body.get("productId") or None
    product = None
    if product_id:
        product = db.query(AffiliateProduct).filter(AffiliateProduct.id == product_id).first()
        if not product:
            raise_error(404, "Không tìm thấy sản phẩm affiliate.")
        if not target_url and product.url:
            target_url = product.url
    if not target_url or not target_url.startswith(("http://", "https://")):
        raise_error(400, "URL đích affiliate không hợp lệ.")
    slug_input = str(body.get("slug") or "").strip().lower()
    slug = slugify_value(slug_input, max_length=48) if slug_input else ""
    if not slug:
        slug = slugify_value(product.name if product else "aff", max_length=32)
        suffix = new_id("x").split("-")[-1]
        slug = f"{slug}-{suffix}"
    if db.query(AffiliateLink).filter(AffiliateLink.slug == slug).first():
        raise_error(409, "Mã link affiliate đã tồn tại.")
    link_meta = normalize_meta_payload(body, {})
    if link_meta.get("service_key") and link_meta["service_key"] not in known_service_keys(db):
        raise_error(400, "Dịch vụ của link affiliate không tồn tại.")
    link_meta = validate_revenue_evidence(link_meta)
    row = AffiliateLink(
        id=new_id("al"),
        product_id=product.id if product else None,
        slug=slug,
        target_url=target_url,
        context_key=str(body.get("context_key") or body.get("contextKey") or "").strip() or None,
        status=str(body.get("status") or "active"),
        created_at=utcnow(),
    )
    db.add(row)
    db.flush()
    if link_meta:
        save_link_meta(db, row.id, link_meta)
    write_audit(
        db,
        ctx.user.id,
        "create",
        "affiliate_link",
        row.id,
        after={
            "slug": row.slug,
            "service_key": link_meta.get("service_key") or "",
            "position": link_meta.get("position") or "",
        },
    )
    db.commit()
    db.refresh(row)
    return success(_serialize_link(row, product, link_meta))


@router.put("/api/affiliate/links/{link_id}")
def update_affiliate_link(
    link_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    row = db.query(AffiliateLink).filter(AffiliateLink.id == link_id).first()
    if not row:
        raise_error(404, "Không tìm thấy link affiliate.")
    before = {"slug": row.slug, "status": row.status, "target_url": row.target_url}
    if "slug" in body and str(body.get("slug") or "").strip():
        slug = slugify_value(str(body["slug"]), max_length=48)
        if not slug:
            raise_error(400, "Mã link affiliate không hợp lệ.")
        clash = (
            db.query(AffiliateLink)
            .filter(AffiliateLink.slug == slug, AffiliateLink.id != row.id)
            .first()
        )
        if clash:
            raise_error(409, "Mã link affiliate đã tồn tại.")
        row.slug = slug
    if "target_url" in body or "targetUrl" in body:
        target_url = str(body.get("target_url", body.get("targetUrl")) or "").strip()
        if not target_url.startswith(("http://", "https://")):
            raise_error(400, "URL đích affiliate không hợp lệ.")
        row.target_url = target_url
    if "product_id" in body or "productId" in body:
        product_id = body.get("product_id", body.get("productId")) or None
        if product_id and not db.query(AffiliateProduct).filter(AffiliateProduct.id == product_id).first():
            raise_error(404, "Không tìm thấy sản phẩm affiliate.")
        row.product_id = product_id
    if "context_key" in body or "contextKey" in body:
        row.context_key = str(body.get("context_key", body.get("contextKey")) or "").strip() or None
    if "status" in body:
        row.status = str(body.get("status") or "active").strip() or "active"
    existing_meta = get_link_meta(db, row.id)
    merged_meta = normalize_meta_payload(body, existing_meta)
    if merged_meta.get("service_key") and merged_meta["service_key"] not in known_service_keys(db):
        raise_error(400, "Dịch vụ của link affiliate không tồn tại.")
    merged_meta = validate_revenue_evidence(merged_meta)
    save_link_meta(db, row.id, merged_meta)
    write_audit(
        db,
        ctx.user.id,
        "update",
        "affiliate_link",
        row.id,
        before=before,
        after={
            "slug": row.slug,
            "status": row.status,
            "target_url": row.target_url,
            "service_key": merged_meta.get("service_key") or "",
            "position": merged_meta.get("position") or "",
        },
    )
    db.commit()
    db.refresh(row)
    product = (
        db.query(AffiliateProduct).filter(AffiliateProduct.id == row.product_id).first()
        if row.product_id
        else None
    )
    return success(_serialize_link(row, product, merged_meta))


@router.delete("/api/affiliate/links/{link_id}")
def delete_affiliate_link(
    link_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    row = db.query(AffiliateLink).filter(AffiliateLink.id == link_id).first()
    if not row:
        raise_error(404, "Không tìm thấy link affiliate.")
    write_audit(db, ctx.user.id, "delete", "affiliate_link", row.id, before={"slug": row.slug})
    delete_link_meta(db, row.id)
    db.delete(row)
    db.commit()
    return success(message="Đã xóa link affiliate.")


@router.get("/api/ad-slots")
def list_ad_slots(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    rows = db.query(AdSlot).order_by(AdSlot.slot_key.asc()).all()
    return success([_serialize_ad_slot(row) for row in rows])


@router.post("/api/ad-slots")
def create_ad_slot(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    slot_key = slugify_value(str(body.get("slot_key") or body.get("slotKey") or ""), max_length=64)
    if not slot_key:
        raise_error(400, "Vui lòng nhập mã vị trí quảng cáo.")
    if db.query(AdSlot).filter(AdSlot.slot_key == slot_key).first():
        raise_error(409, "Mã vị trí quảng cáo đã tồn tại.")
    now = utcnow()
    row = AdSlot(
        id=new_id("ad"),
        slot_key=slot_key,
        title=str(body.get("title") or "").strip() or None,
        html=body.get("html"),
        context_key=str(body.get("context_key") or body.get("contextKey") or "").strip() or None,
        is_active=bool(body.get("is_active", True)),
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    write_audit(db, ctx.user.id, "create", "ad_slot", row.id, after={"slot_key": row.slot_key})
    db.commit()
    db.refresh(row)
    return success(_serialize_ad_slot(row))


@router.put("/api/ad-slots/{slot_id}")
def update_ad_slot(
    slot_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    row = db.query(AdSlot).filter(AdSlot.id == slot_id).first()
    if not row:
        raise_error(404, "Không tìm thấy vị trí quảng cáo.")
    before = {"slot_key": row.slot_key, "is_active": row.is_active}
    for field in ("title", "html", "context_key"):
        if field in body:
            value = body[field]
            setattr(row, field, str(value).strip() if isinstance(value, str) else value)
    if "is_active" in body:
        row.is_active = bool(body["is_active"])
    row.updated_at = utcnow()
    write_audit(
        db,
        ctx.user.id,
        "update",
        "ad_slot",
        row.id,
        before=before,
        after={"slot_key": row.slot_key, "is_active": row.is_active},
    )
    db.commit()
    db.refresh(row)
    return success(_serialize_ad_slot(row))


@router.delete("/api/ad-slots/{slot_id}")
def delete_ad_slot(
    slot_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    row = db.query(AdSlot).filter(AdSlot.id == slot_id).first()
    if not row:
        raise_error(404, "Không tìm thấy vị trí quảng cáo.")
    write_audit(db, ctx.user.id, "delete", "ad_slot", row.id, before={"slot_key": row.slot_key})
    db.delete(row)
    db.commit()
    return success(message="Đã xóa vị trí quảng cáo.")


@router.get("/api/public/affiliate")
def public_affiliate_links(
    request: Request,
    db: Session = Depends(get_db),
):
    context_key = str(request.query_params.get("context_key") or request.query_params.get("context") or "").strip()
    query = db.query(AffiliateLink).filter(AffiliateLink.status == "active")
    rows = query.order_by(AffiliateLink.created_at.desc()).all()
    if context_key:
        rows = [row for row in rows if row.context_key in (context_key, None, "")]
    products = {p.id: p for p in db.query(AffiliateProduct).all()}
    meta_map = get_all_link_meta(db)
    return success(
        [
            _serialize_link(row, products.get(row.product_id), meta_map.get(row.id) or {})
            for row in rows
        ]
    )


@router.get("/api/public/ad-slots")
def public_ad_slots(
    request: Request,
    db: Session = Depends(get_db),
):
    context_key = str(request.query_params.get("context_key") or request.query_params.get("context") or "").strip()
    slot_key = str(request.query_params.get("slot_key") or request.query_params.get("slotKey") or "").strip()
    rows = db.query(AdSlot).filter(AdSlot.is_active.is_(True)).order_by(AdSlot.slot_key.asc()).all()
    if slot_key:
        rows = [row for row in rows if row.slot_key == slot_key]
    if context_key:
        rows = [row for row in rows if row.context_key in (context_key, None, "")]
    return success([_serialize_ad_slot(row) for row in rows])


@router.get("/a/{slug}")
def redirect_affiliate(slug: str, request: Request, db: Session = Depends(get_db)):
    raw = str(slug or "").strip().lower()
    link = db.query(AffiliateLink).filter(AffiliateLink.slug == raw).first()
    if not link or link.status != "active":
        raise_error(404, "Liên kết affiliate không tồn tại hoặc đã tắt.")
    client_ip = request.client.host if request.client else None
    link_meta = get_link_meta(db, link.id)
    service_key = link_meta.get("service_key") or "bds"
    metadata = {
        "slug": link.slug,
        "product_id": link.product_id,
        "context_key": link.context_key,
        "service_key": service_key,
    }
    for key in ("position", "landing_page", "source_article", "content_slug"):
        value = link_meta.get(key) or request.query_params.get(key)
        if value:
            metadata[key] = value
    referer = request.headers.get("referer")
    if not metadata.get("landing_page"):
        if metadata.get("landing_page") or request.query_params.get("landing_page"):
            metadata["landing_page"] = request.query_params.get("landing_page")
        elif referer:
            try:
                parsed_path = urlparse(referer).path
            except ValueError:
                parsed_path = ""
            if parsed_path:
                metadata["landing_page"] = parsed_path
    fields = build_event_fields(
        {
            "event_type": "affiliate_click",
            "site_key": service_key,
            "page_path": f"/a/{link.slug}",
            "metadata": metadata,
        },
        user_agent=request.headers.get("user-agent"),
        referrer_header=referer,
        client_ip=client_ip,
        query_params=request.query_params,
        host=request.headers.get("host"),
    )
    fields["entity_type"] = "affiliate_link"
    fields["entity_id"] = link.id
    record_event(db, fields.pop("event_type"), **fields)
    db.commit()
    return RedirectResponse(url=link.target_url, status_code=302)

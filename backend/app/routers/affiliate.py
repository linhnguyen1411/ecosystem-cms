import hashlib

from fastapi import APIRouter, Body, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import AdSlot, AffiliateLink, AffiliateProduct, utcnow
from ..responses import raise_error, success
from ..services.analytics import record_event
from ..services.audit import write_audit
from ..services.common import iso_or_none, new_id, slugify_value

router = APIRouter()


def _serialize_product(row: AffiliateProduct) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "provider": row.provider,
        "url": row.url,
        "status": row.status,
        "metadata": row.meta,
        "created_at": iso_or_none(row.created_at),
        "updated_at": iso_or_none(row.updated_at),
    }


def _serialize_link(row: AffiliateLink, product: AffiliateProduct | None = None) -> dict:
    dto = {
        "id": row.id,
        "product_id": row.product_id,
        "slug": row.slug,
        "target_url": row.target_url,
        "context_key": row.context_key,
        "status": row.status,
        "created_at": iso_or_none(row.created_at),
    }
    if product:
        dto["product"] = {"id": product.id, "name": product.name, "provider": product.provider}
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


def _hash_ip(ip: str | None) -> str | None:
    if not ip:
        return None
    return hashlib.sha256(f"{get_settings().ip_hash_salt}:{ip}".encode("utf-8")).hexdigest()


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
    now = utcnow()
    row = AffiliateProduct(
        id=new_id("ap"),
        name=name,
        provider=str(body.get("provider") or "").strip() or None,
        url=str(body.get("url") or "").strip() or None,
        status=str(body.get("status") or "active"),
        meta=body.get("metadata") if isinstance(body.get("metadata"), dict) else None,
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
    if "metadata" in body:
        row.meta = body["metadata"] if isinstance(body["metadata"], dict) else None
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
    return success([_serialize_link(row, products.get(row.product_id)) for row in rows])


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
    write_audit(db, ctx.user.id, "create", "affiliate_link", row.id, after={"slug": row.slug})
    db.commit()
    db.refresh(row)
    return success(_serialize_link(row, product))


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
    write_audit(
        db,
        ctx.user.id,
        "update",
        "affiliate_link",
        row.id,
        before=before,
        after={"slug": row.slug, "status": row.status, "target_url": row.target_url},
    )
    db.commit()
    db.refresh(row)
    product = (
        db.query(AffiliateProduct).filter(AffiliateProduct.id == row.product_id).first()
        if row.product_id
        else None
    )
    return success(_serialize_link(row, product))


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
    return success([_serialize_link(row, products.get(row.product_id)) for row in rows])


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
    record_event(
        db,
        "affiliate_click",
        entity_type="affiliate_link",
        entity_id=link.id,
        page_path=f"/a/{link.slug}",
        referrer=request.headers.get("referer"),
        device=None,
        metadata={"slug": link.slug, "product_id": link.product_id, "context_key": link.context_key},
        ip_hash=_hash_ip(client_ip),
    )
    db.commit()
    return RedirectResponse(url=link.target_url, status_code=302)

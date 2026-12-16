from datetime import timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from ..models import (
    Property,
    PropertyImage,
    PropertyPriceHistory,
    PropertyStatusHistory,
    User,
    utcnow,
)
from ..responses import raise_error
from .audit import write_audit
from .common import iso_or_none, new_id, slugify_value
from .sales import (
    SALE_ROLES,
    assert_sale_can_publish,
    enforce_create_quota,
    enforce_renew_quota,
    enforce_update_quota,
)
from .settings import get_app_settings
from .site_config import get_brand_name
from .spam import apply_spam_flags

NEW_STATUSES = {
    "draft",
    "pending",
    "available",
    "deposited",
    "sold",
    "expired",
    "hidden",
    "rejected",
}
PUBLIC_VISIBLE_STATUSES = {"available"}
PUBLIC_DETAIL_STATUSES = {"available", "deposited", "sold", "expired"}
LEGACY_SALE_STATUSES = {"available", "sold", "hidden", "deposited", "expired"}

RESERVED_SLUGS = {
    "admin", "my", "dashboard", "api", "listings", "bds-da-nang",
    "login", "register", "dang-nhap", "dang-ky",
    "bat-dong-san", "can-ho", "dat-nen", "nha-pho", "du-an", "nam-da-nang",
    "can-ho-cao-cap-da-nang", "dat-nen-nam-hoa-xuan-da-nang",
    "bat-dong-san-nam-da-nang", "bat-dong-san-dau-tu-da-nang",
    "shophouse", "shophouse-khoi-de-da-nang", "bds-dau-tu", "bds-gia-dau-tu",
    "can-ho-sun-group-da-nang", "shophouse-sun-group-da-nang",
    "bang-gia-sun-group", "tin-tuc-dau-tu",
    "kien-thuc-dau-tu", "tin-thi-truong", "phan-tich", "review-khu-vuc",
    "gioi-thieu", "lien-he", "chinh-sach-bao-mat", "dieu-khoan-su-dung",
    "chinh-sach-cookie", "mien-tru-trach-nhiem", "chinh-sach-dang-tin", "dang-tin", "tac-gia",
    "dau-tu-da-nang", "dau-tu-nam-da-nang", "dau-tu-fpt-city",
    "can-ho-da-nang-cho-thue", "can-ho-dau-tu-da-nang",
    "nha-dau-tu-ha-noi-mua-bat-dong-san-da-nang", "dat-nen-nam-da-nang",
    "tai-lieu-dau-tu", "tin-tuc", "nha-dau-tu", "moi-gioi",
    "shophouse-sun-da-nang", "gia-shophouse-sun-da-nang",
    "shophouse-khoi-de-sun-symphony", "dau-tu-shophouse-sun-da-nang",
    "dong-tien-shophouse-sun", "cho-thue-shophouse-sun",
    "phap-ly-shophouse-sun", "chinh-sach-thanh-toan-shophouse-sun",
    "bang-gia-can-ho-sun-da-nang", "so-sanh-shophouse-va-can-ho-sun",
    "du-an-sun-group-da-nang",
    "nam-hoa-xuan", "hoa-xuan", "ngu-hanh-son", "fpt-city-va-lang-dai-hoc",
    "can-ho-hoa-xuan", "cho-thue", "khu-vuc", "kien-thuc", "tien-ich", "duong",
    "property-images", "sitemap.xml", "robots.txt",
}


def normalize_status(value: str | None, default: str = "available") -> str:
    text = str(value or "").strip().lower()
    return text if text in NEW_STATUSES else default


def sale_status_for(status: str) -> str:
    return status if status in LEGACY_SALE_STATUSES else "hidden"


def allocate_property_slug(db: Session, base: str, exclude_id: str | None = None) -> str:
    used = set(RESERVED_SLUGS)
    query = db.query(Property.slug)
    if exclude_id:
        query = query.filter(Property.id != exclude_id)
    for (slug,) in query.all():
        if slug:
            used.add(str(slug).strip().lower())
    root = slugify_value(base) or "bds"
    if root not in used:
        return root
    index = 2
    while f"{root}-{index}" in used:
        index += 1
    return f"{root}-{index}"


def property_access_resource(prop: Property) -> dict:
    return {
        "id": prop.id,
        "company_id": prop.company_id,
        "owner_user_id": prop.owner_user_id or prop.created_by_user_id,
        "created_by_user_id": prop.created_by_user_id,
        "team_id": prop.team_id,
        "assigned_member_ids": prop.assigned_member_ids or [],
    }


def is_public_property(prop: Property) -> bool:
    if prop.status not in PUBLIC_VISIBLE_STATUSES:
        return False
    metadata = prop.meta or {}
    dedupe = metadata.get("dedupe") if isinstance(metadata, dict) else None
    if isinstance(dedupe, dict) and dedupe.get("status") == "duplicate":
        return False
    return True


def _image_urls(db: Session, prop: Property) -> list[str]:
    rows = (
        db.query(PropertyImage)
        .filter(PropertyImage.property_id == prop.id)
        .order_by(PropertyImage.sort_order.asc(), PropertyImage.created_at.asc())
        .all()
    )
    urls = [row.url for row in rows if row.url]
    if not urls and prop.cover_image:
        urls = [prop.cover_image]
    return urls


def serialize_property(db: Session, prop: Property, *, include_history: bool = False) -> dict:
    metadata = prop.meta if isinstance(prop.meta, dict) else {}
    gallery = _image_urls(db, prop)
    primary = prop.cover_image or (gallery[0] if gallery else "")
    creator_id = prop.created_by_user_id or prop.owner_user_id
    agent_slug = None
    if creator_id:
        creator = db.query(User).filter(User.id == creator_id).first()
        if creator:
            suffix = (creator.id or "")[-4:]
            agent_slug = creator.public_slug or f"{slugify_value(creator.name or 'agent', max_length=48)}-{suffix}"
    dto = {
        "id": prop.id,
        "site_key": prop.site_key,
        "title": prop.title,
        "slug": prop.slug,
        "slug_history": prop.slug_history or [],
        "type": prop.property_type,
        "property_type": prop.property_type,
        "transaction_type": prop.transaction_type,
        "location": prop.location,
        "area_name": prop.area_name,
        "district": prop.district,
        "ward": prop.ward,
        "area": float(prop.area_m2 or 0),
        "area_m2": float(prop.area_m2 or 0),
        "dimensions": prop.dimensions,
        "floor_area": metadata.get("floor_area"),
        "price": float(prop.price or 0),
        "price_unit": prop.price_unit,
        "price_per_m2": float(prop.price_per_m2) if prop.price_per_m2 is not None else None,
        "legal_status": prop.legal_status or "",
        "direction": prop.direction or "",
        "road_width": float(prop.road_width_m or 0),
        "road_width_m": float(prop.road_width_m) if prop.road_width_m is not None else None,
        "floors": prop.floors,
        "bedrooms": prop.bedrooms,
        "bathrooms": prop.bathrooms,
        "garage": bool(metadata.get("garage", False)),
        "pool": bool(metadata.get("pool", False)),
        "description": prop.description or "",
        "rich_description": prop.rich_description or "",
        "weak_points": prop.weak_points,
        "internal_notes": prop.internal_notes,
        "selling_points": prop.selling_points or [],
        "project_name": prop.project_name,
        "market_zone": prop.market_zone,
        "block": prop.block,
        "lot": prop.lot,
        "street": prop.street,
        "contact_phone": prop.contact_phone,
        "sale_status": sale_status_for(prop.status),
        "status": prop.status,
        "is_featured": bool(prop.is_featured),
        "public_view_count": prop.view_count or 0,
        "view_count": prop.view_count or 0,
        "contact_count": prop.contact_count or 0,
        "last_public_view_at": metadata.get("last_public_view_at"),
        "images": primary,
        "cover_image": prop.cover_image,
        "gallery_images": gallery,
        "map_latitude": metadata.get("map_latitude"),
        "map_longitude": metadata.get("map_longitude"),
        "seo_title": prop.seo_title,
        "meta_description": prop.meta_description,
        "schema_json_ld": metadata.get("schema_json_ld"),
        "dedupe": metadata.get("dedupe"),
        "first_sale_user_id": metadata.get("first_sale_user_id") or creator_id,
        "last_updated_by": prop.last_updated_by,
        "supply_note": metadata.get("supply_note"),
        "distinctness_reason": metadata.get("distinctness_reason"),
        "distinctness_confirmed_by": metadata.get("distinctness_confirmed_by"),
        "distinctness_confirmed_at": metadata.get("distinctness_confirmed_at"),
        "spam_flags": metadata.get("spam_flags") or [],
        "ai_posts": metadata.get("ai_posts"),
        "company_id": prop.company_id,
        "owner_user_id": prop.owner_user_id,
        "created_by_user_id": prop.created_by_user_id,
        "assigned_sale_id": prop.assigned_sale_id,
        "assigned_member_ids": prop.assigned_member_ids or [],
        "team_id": prop.team_id,
        "listing_source": prop.listing_source,
        "legacy_id": prop.legacy_id,
        "published_at": iso_or_none(prop.published_at),
        "approved_at": iso_or_none(prop.approved_at),
        "approved_by": prop.approved_by,
        "expires_at": iso_or_none(prop.expires_at),
        "created_at": iso_or_none(prop.created_at),
        "updated_at": iso_or_none(prop.updated_at),
        "agent_slug": agent_slug,
        "version": prop.version or 0,
    }
    if include_history:
        dto["price_history"] = get_price_history(db, prop.id)
        dto["status_history"] = get_status_history(db, prop.id)
    return dto


def to_public_property_dto(dto: dict) -> dict:
    allowlist = (
        "id",
        "title",
        "price",
        "price_unit",
        "price_per_m2",
        "area",
        "area_name",
        "district",
        "ward",
        "location",
        "type",
        "transaction_type",
        "sale_status",
        "is_featured",
        "public_view_count",
        "direction",
        "legal_status",
        "description",
        "rich_description",
        "images",
        "gallery_images",
        "selling_points",
        "project_name",
        "road_width",
        "floors",
        "bedrooms",
        "bathrooms",
        "slug",
        "seo_title",
        "meta_description",
        "schema_json_ld",
        "market_zone",
        "block",
        "lot",
        "street",
        "created_at",
        "updated_at",
        "agent_slug",
        "listing_source",
    )
    result = {key: dto.get(key) for key in allowlist}
    price = float(dto.get("price") or 0)
    area = float(dto.get("area") or dto.get("area_m2") or 0)
    if price > 0 and area > 0 and str(dto.get("transaction_type") or "") != "Cho thuê":
        result["price_per_m2"] = round((price * 1000.0) / area, 2)
    else:
        result["price_per_m2"] = None
    return result


def public_property_dto(db: Session, prop: Property) -> dict:
    result = to_public_property_dto(serialize_property(db, prop))
    primary = ""
    gallery: list[str] = []
    for index, raw in enumerate(_image_urls(db, prop)):
        text = str(raw or "").strip()
        if not text:
            continue
        if text.startswith("data:"):
            public_url = f"/property-images/{prop.id}/{index}.jpg"
            gallery.append(public_url)
            if not primary:
                primary = public_url
        elif text.startswith(("http://", "https://", "/")):
            gallery.append(text)
            if not primary:
                primary = text
    result["images"] = primary
    result["gallery_images"] = gallery
    return result


def get_price_history(db: Session, property_id: str) -> list[dict]:
    rows = (
        db.query(PropertyPriceHistory)
        .filter(PropertyPriceHistory.property_id == property_id)
        .order_by(PropertyPriceHistory.changed_at.asc())
        .all()
    )
    result: list[dict] = []
    previous = None
    for row in rows:
        entry = {
            "price": float(row.price or 0),
            "changed_by": row.changed_by,
            "changed_at": iso_or_none(row.changed_at),
            "note": row.note,
        }
        if previous is not None:
            entry["previous_price"] = previous
        result.append(entry)
        previous = float(row.price or 0)
    return result


def get_status_history(db: Session, property_id: str) -> list[dict]:
    rows = (
        db.query(PropertyStatusHistory)
        .filter(PropertyStatusHistory.property_id == property_id)
        .order_by(PropertyStatusHistory.changed_at.asc())
        .all()
    )
    return [
        {
            "from": row.from_status,
            "to": row.to_status,
            "reason": row.reason,
            "changed_by": row.changed_by,
            "changed_at": iso_or_none(row.changed_at),
        }
        for row in rows
    ]


def add_price_history(
    db: Session, property_id: str, price: float, changed_by: str | None, note: str | None = None
) -> None:
    db.add(
        PropertyPriceHistory(
            id=new_id("pph"),
            property_id=property_id,
            price=Decimal(str(price)),
            changed_by=changed_by,
            changed_at=utcnow(),
            note=note,
        )
    )


def add_status_history(
    db: Session,
    property_id: str,
    from_status: str | None,
    to_status: str,
    changed_by: str | None,
    reason: str | None = None,
) -> None:
    db.add(
        PropertyStatusHistory(
            id=new_id("psh"),
            property_id=property_id,
            from_status=from_status,
            to_status=to_status,
            reason=reason,
            changed_by=changed_by,
            changed_at=utcnow(),
        )
    )


def _to_float(value, label: str) -> float:
    try:
        number = float(str(value))
    except (TypeError, ValueError):
        from ..responses import raise_error

        raise_error(400, f"{label} phải là số lớn hơn 0.")
    if number <= 0:
        from ..responses import raise_error

        raise_error(400, f"{label} phải là số lớn hơn 0.")
    return number


def _maybe_float(value):
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _maybe_int(value):
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def sync_images(db: Session, prop: Property, primary: str | None, gallery: list[str] | None) -> None:
    urls: list[str] = []
    if isinstance(gallery, list):
        for url in gallery:
            text = str(url or "").strip()
            if text and text not in urls:
                urls.append(text)
    if primary:
        primary_text = str(primary).strip()
        if primary_text and primary_text not in urls:
            urls.insert(0, primary_text)
    prop.cover_image = primary or (urls[0] if urls else None)
    prop.images_count = len(urls)
    db.query(PropertyImage).filter(PropertyImage.property_id == prop.id).delete()
    for index, url in enumerate(urls):
        db.add(
            PropertyImage(
                id=new_id("pimg"),
                property_id=prop.id,
                url=url,
                sort_order=index,
                is_cover=index == 0,
                created_at=utcnow(),
            )
        )


def create_property(db: Session, ctx, body: dict) -> dict:
    listing_source = body.get("listing_source")
    if listing_source in (None, ""):
        listing_source = "broker"
    if listing_source not in ("broker", "owner"):
        raise_error(400, "Nguồn tin không hợp lệ. Vui lòng chọn Môi giới hoặc Chính chủ.")
    price = _to_float(body.get("price"), "Giá")
    area = _to_float(body.get("area", body.get("area_m2")), "Diện tích")
    enforce_create_quota(db, ctx)
    title = str(body.get("title") or "").strip() or "BĐS Chưa đặt tên"
    transaction_type = (
        "Cho thuê" if str(body.get("transaction_type") or "").lower() == "cho thuê" else "Bán"
    )
    requested_slug = str(body.get("slug") or title)
    slug = allocate_property_slug(db, requested_slug)
    now = utcnow()
    is_super = ctx.scope_all
    company_id = body.get("company_id") if is_super and body.get("company_id") is not None else ctx.user.company_id
    owner_user_id = body.get("owner_user_id") if is_super and body.get("owner_user_id") else ctx.user.id
    team_id = (body.get("team_id") or ctx.resolved.team_id) if is_super else ctx.resolved.team_id
    assigned = (
        [ctx.user.id]
        if ctx.resolved.role_key == "member"
        else (list(body.get("assigned_member_ids") or []))
    )
    from .settings import get_app_settings, listing_requires_approval

    create_settings = get_app_settings(db)
    requires_approval = listing_requires_approval(
        create_settings, ctx.resolved.role_key, ctx.user.agent_tier
    )
    if "status" in body or "sale_status" in body:
        status_value = normalize_status(body.get("status") or body.get("sale_status"), default="available")
    else:
        status_value = "pending" if requires_approval else "available"
    if requires_approval and status_value != "draft":
        status_value = "pending"
    metadata = {
        "floor_area": _maybe_float(body.get("floor_area")),
        "garage": bool(body.get("garage")),
        "pool": bool(body.get("pool")),
        "map_latitude": _maybe_float(body.get("map_latitude")),
        "map_longitude": _maybe_float(body.get("map_longitude")),
        "schema_json_ld": body.get("schema_json_ld"),
        "first_sale_user_id": ctx.user.id,
        "supply_note": body.get("supply_note"),
        "dedupe": body.get("dedupe"),
        "ai_posts": body.get("ai_posts"),
    }
    metadata = {key: value for key, value in metadata.items() if value is not None}

    prop = Property(
        id=new_id("p"),
        site_key="bds",
        title=title,
        slug=slug,
        slug_history=[],
        property_type=str(body.get("type") or body.get("property_type") or "Khác"),
        transaction_type=transaction_type,
        area_name=body.get("area_name"),
        district=body.get("district"),
        ward=body.get("ward"),
        street=body.get("street"),
        location=str(body.get("location") or ""),
        project_name=body.get("project_name") or None,
        market_zone=body.get("market_zone") or None,
        block=body.get("block") or None,
        lot=body.get("lot") or None,
        area_m2=Decimal(str(area)),
        dimensions=body.get("dimensions"),
        direction=body.get("direction") or "",
        road_width_m=Decimal(str(_maybe_float(body.get("road_width", body.get("road_width_m"))) or 0)),
        floors=_maybe_int(body.get("floors")),
        bedrooms=_maybe_int(body.get("bedrooms")),
        bathrooms=_maybe_int(body.get("bathrooms")),
        legal_status=body.get("legal_status") or "",
        price=Decimal(str(price)),
        price_unit=body.get("price_unit") or "tỷ",
        price_per_m2=Decimal(str(round(price / area, 4))) if area else None,
        status=status_value,
        listing_source=listing_source,
        owner_user_id=owner_user_id,
        created_by_user_id=ctx.user.id,
        assigned_sale_id=body.get("assigned_sale_id") or owner_user_id,
        company_id=company_id,
        team_id=team_id,
        assigned_member_ids=assigned,
        description=body.get("description") or "",
        rich_description=body.get("rich_description") or body.get("description") or "",
        weak_points=body.get("weak_points"),
        internal_notes=body.get("internal_notes") or "",
        selling_points=list(body.get("selling_points") or []) if isinstance(body.get("selling_points"), list) else ([body.get("selling_points")] if body.get("selling_points") else []),
        contact_phone=body.get("contact_phone"),
        is_featured=bool(body.get("is_featured")),
        seo_title=body.get("seo_title") or f"{title} | {get_brand_name(db)}",
        meta_description=body.get("meta_description") or f"{title} tại Đà Nẵng.",
        published_at=now if status_value == "available" else None,
        approved_at=now if status_value == "available" else None,
        approved_by=ctx.user.id if status_value == "available" else None,
        last_updated_by=ctx.user.id,
        meta=metadata,
        version=0,
        created_at=now,
        updated_at=now,
    )
    db.add(prop)
    db.flush()
    sync_images(db, prop, body.get("images"), body.get("gallery_images"))
    add_price_history(db, prop.id, price, ctx.user.id, "Giá đăng lần đầu")
    add_status_history(db, prop.id, None, status_value, ctx.user.id, None)
    apply_spam_flags(db, prop)
    write_audit(
        db,
        ctx.user.id,
        "create",
        "property",
        prop.id,
        after={"title": prop.title, "price": float(prop.price), "status": prop.status},
    )
    db.commit()
    db.refresh(prop)
    return serialize_property(db, prop, include_history=True)


def update_property(db: Session, ctx, prop: Property, body: dict) -> dict:
    before = serialize_property(db, prop)
    is_super = ctx.scope_all
    is_admin_role = ctx.resolved.role_key in ("super_admin", "team_lead") or ctx.resolved.company_wide
    now = utcnow()

    if "price" in body:
        next_price = _to_float(body.get("price"), "Giá")
    else:
        next_price = float(prop.price or 0)
    if "area" in body or "area_m2" in body:
        next_area = _to_float(body.get("area", body.get("area_m2")), "Diện tích")
    else:
        next_area = float(prop.area_m2 or 0)
    if "listing_source" in body and body.get("listing_source") not in (None, ""):
        if body.get("listing_source") not in ("broker", "owner"):
            raise_error(400, "Nguồn tin không hợp lệ. Vui lòng chọn Môi giới hoặc Chính chủ.")

    price_changed = abs(next_price - float(prop.price or 0)) > 1e-9
    price_note = str(body.get("price_change_note") or "").strip() or None
    status_reason = str(body.get("status_change_reason") or "").strip() or None
    enforce_update_quota(db, ctx, prop, price_changed=price_changed)

    next_status = prop.status
    if body.get("status") is not None or body.get("sale_status") is not None:
        next_status = normalize_status(body.get("status") or body.get("sale_status"), default=prop.status)
    if (
        ctx.resolved.role_key in SALE_ROLES
        and next_status == "available"
        and prop.status not in ("available", "deposited", "sold", "expired")
    ):
        raise_error(
            403,
            "Tin cần được quản trị viên kiểm duyệt trước khi đăng công khai.",
            code="MODERATION_REQUIRED",
        )
    status_changed = next_status != prop.status

    title_changed = body.get("title") is not None and str(body.get("title")).strip() != prop.title
    if title_changed:
        next_title = str(body.get("title")).strip() or prop.title
        next_slug = allocate_property_slug(db, next_title, exclude_id=prop.id)
        previous_slug = prop.slug
        prop.slug = next_slug
        if previous_slug and previous_slug != next_slug:
            history = list(prop.slug_history or [])
            if previous_slug not in history:
                history.insert(0, previous_slug)
            prop.slug_history = history[:20]
        prop.title = next_title

    scalar_fields = (
        "location",
        "area_name",
        "district",
        "ward",
        "street",
        "project_name",
        "market_zone",
        "block",
        "lot",
        "dimensions",
        "direction",
        "legal_status",
        "description",
        "rich_description",
        "weak_points",
        "internal_notes",
        "contact_phone",
        "seo_title",
        "meta_description",
        "assigned_sale_id",
        "listing_source",
    )
    for field in scalar_fields:
        if field in body and body[field] is not None:
            if field == "listing_source" and body[field] not in ("broker", "owner"):
                continue
            setattr(prop, field, body[field])
    if "type" in body and body["type"]:
        prop.property_type = str(body["type"])
    if "property_type" in body and body["property_type"]:
        prop.property_type = str(body["property_type"])
    if "transaction_type" in body and body["transaction_type"]:
        prop.transaction_type = (
            "Cho thuê" if str(body["transaction_type"]).lower() == "cho thuê" else "Bán"
        )
    if "price" in body:
        prop.price = Decimal(str(next_price))
    if "area" in body or "area_m2" in body:
        prop.area_m2 = Decimal(str(next_area))
    if prop.area_m2:
        prop.price_per_m2 = Decimal(str(round(float(prop.price) / float(prop.area_m2), 4)))
    if "legal_status" in body and body["legal_status"] == "":
        prop.legal_status = ""
    if "direction" in body and body["direction"] == "":
        prop.direction = ""
    if "description" in body and body["description"] == "":
        prop.description = ""
    if "internal_notes" in body and body["internal_notes"] == "":
        prop.internal_notes = ""
    if "road_width" in body or "road_width_m" in body:
        prop.road_width_m = Decimal(
            str(_maybe_float(body.get("road_width", body.get("road_width_m"))) or 0)
        )
    for field in ("floors", "bedrooms", "bathrooms"):
        if field in body:
            setattr(prop, field, _maybe_int(body[field]))
    if "is_featured" in body:
        prop.is_featured = bool(body["is_featured"])
    if "selling_points" in body:
        points = body["selling_points"]
        if isinstance(points, list):
            prop.selling_points = points
        elif points:
            prop.selling_points = [points]
        else:
            prop.selling_points = []
    if "owner_user_id" in body and is_super and body["owner_user_id"]:
        prop.owner_user_id = body["owner_user_id"]
    if "company_id" in body and (is_super or is_admin_role):
        prop.company_id = body["company_id"]
    if "team_id" in body and is_super and body["team_id"]:
        prop.team_id = body["team_id"]
    if "assigned_member_ids" in body and isinstance(body["assigned_member_ids"], list):
        prop.assigned_member_ids = body["assigned_member_ids"]

    metadata = dict(prop.meta or {})
    for key in ("floor_area", "map_latitude", "map_longitude"):
        if key in body:
            metadata[key] = _maybe_float(body[key])
    for key in ("garage", "pool"):
        if key in body:
            metadata[key] = bool(body[key])
    for key in ("schema_json_ld", "dedupe", "ai_posts", "supply_note"):
        if key in body:
            metadata[key] = body[key]
    prop.meta = {key: value for key, value in metadata.items() if value is not None}
    apply_spam_flags(db, prop)

    if "images" in body or "gallery_images" in body:
        gallery = body.get("gallery_images")
        if gallery is None and "images" in body:
            gallery = [body["images"]] if body["images"] else []
        sync_images(db, prop, body.get("images"), gallery)

    if status_changed:
        prop.status = next_status
        if next_status == "available" and not prop.published_at:
            prop.published_at = now
            prop.approved_at = now
            prop.approved_by = ctx.user.id
        add_status_history(db, prop.id, before["status"], next_status, ctx.user.id, status_reason)
    if price_changed:
        add_price_history(db, prop.id, next_price, ctx.user.id, price_note)

    prop.last_updated_by = ctx.user.id
    prop.version = (prop.version or 0) + 1
    prop.updated_at = now
    write_audit(
        db,
        ctx.user.id,
        "update",
        "property",
        prop.id,
        before={"title": before["title"], "price": before["price"], "status": before["status"]},
        after={"title": prop.title, "price": float(prop.price), "status": prop.status},
    )
    db.commit()
    db.refresh(prop)
    return serialize_property(db, prop, include_history=True)


def renew_property(db: Session, ctx, prop: Property, body: dict | None = None) -> dict:
    body = body or {}
    now = utcnow()
    if prop.status not in ("available", "expired"):
        raise_error(400, "Chỉ tin đang đăng hoặc tin đã hết hạn mới có thể gia hạn.")
    if prop.status == "available" and prop.expires_at and prop.expires_at > now + timedelta(days=3):
        raise_error(400, "Tin còn hạn hơn 3 ngày, chưa cần gia hạn.")
    assert_sale_can_publish(db, ctx, prop)
    enforce_renew_quota(db, ctx)
    settings_values = get_app_settings(db)
    try:
        expire_days = int(settings_values.get("listing_expiry_days") or 30)
    except (TypeError, ValueError):
        expire_days = 30
    expire_days = min(365, max(1, expire_days))
    previous = prop.status
    previous_expires = prop.expires_at
    prop.status = "available"
    prop.expires_at = now + timedelta(days=expire_days)
    prop.published_at = prop.published_at or now
    prop.last_updated_by = ctx.user.id
    prop.version = (prop.version or 0) + 1
    prop.updated_at = now
    reason = str(body.get("reason") or "").strip() or "Gia hạn tin"
    if previous != "available":
        add_status_history(db, prop.id, previous, "available", ctx.user.id, reason)
    write_audit(
        db,
        ctx.user.id,
        "renew",
        "property",
        prop.id,
        before={"status": previous, "expires_at": iso_or_none(previous_expires)},
        after={"status": "available", "expires_at": iso_or_none(prop.expires_at), "reason": reason},
    )
    db.commit()
    db.refresh(prop)
    return serialize_property(db, prop, include_history=True)

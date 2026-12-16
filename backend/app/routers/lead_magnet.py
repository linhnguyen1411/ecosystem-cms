from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import Lead, LeadEvent, utcnow
from ..responses import raise_error, success
from ..services.common import new_id
from ..services.lead_magnet_content import (
    get_content,
    get_magnet,
    list_content_meta,
    list_magnets,
)

router = APIRouter()


@router.get("/api/lead-magnet-content")
def lead_magnet_content_meta(
    ctx: AuthContext = Depends(get_current_auth),
):
    ctx.require_scope("investor_leads")
    return success(list_content_meta())


@router.get("/api/public/lead-magnets")
def public_lead_magnets():
    return success(list_magnets())


@router.get("/api/public/lead-magnets/{slug}/content")
def public_lead_magnet_content(
    slug: str,
    request: Request,
    db: Session = Depends(get_db),
):
    magnet = get_magnet(slug)
    if not magnet:
        raise_error(404, "Không tìm thấy tài liệu.")
    token = str(request.query_params.get("token") or "").strip()
    if not token:
        raise_error(403, "Cần đăng ký để xem nội dung.", requires_form=True)
    lead = (
        db.query(Lead)
        .filter(Lead.access_token == token, Lead.magnet_slug == slug)
        .order_by(Lead.updated_at.desc(), Lead.id.desc())
        .first()
    )
    if not lead:
        raise_error(403, "Token không hợp lệ.", requires_form=True)
    content = get_content(slug)
    if not content:
        raise_error(404, "Nội dung tài liệu chưa sẵn sàng.")
    db.add(
        LeadEvent(
            id=new_id("lev"),
            lead_id=lead.id,
            event_type="download_report" if "bao-cao" in slug else "ebook_download",
            event_data={"magnet_slug": slug},
            created_at=utcnow(),
        )
    )
    db.commit()
    return success({"magnet": magnet, "content": content, "lead_name": lead.name})

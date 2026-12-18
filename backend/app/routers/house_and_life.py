"""Router landing House & Life: SSR, API công khai, form tách House/Life, sàn game, đo lường."""

from __future__ import annotations

import html
import mimetypes
from pathlib import Path

from fastapi import APIRouter, Body, Depends, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..responses import raise_error, success
from ..services import house_and_life as hol
from ..services.site_config import get_house_crm_webhook_url

router = APIRouter()

ASSET_SUFFIXES = {
    ".css",
    ".js",
    ".webp",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".svg",
    ".ico",
    ".woff2",
    ".html",
    ".json",
    ".mp3",
    ".ogg",
    ".wav",
}
GAME_SUFFIXES = {".html"}
ASSET_ROOT = (hol.STATIC_DIR / "assets").resolve()

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Frame-Options": "SAMEORIGIN",
}


def _request_origin(request: Request) -> str:
    host = (request.headers.get("host") or request.url.netloc or "").strip()
    scheme = request.url.scheme or "http"
    if host:
        return f"{scheme}://{host}".rstrip("/")
    return str(request.base_url).rstrip("/")


def _request_host(request: Request) -> str:
    return (request.headers.get("host") or request.url.netloc or "").strip()


def _landing_headers(preview: bool) -> dict:
    headers = {
        **SECURITY_HEADERS,
        "Cache-Control": "no-cache" if preview else "public, max-age=60",
        "Content-Security-Policy": (
            "default-src 'self'; "
            "img-src 'self' data: https:; "
            "style-src 'self' 'unsafe-inline'; "
            "script-src 'self' 'unsafe-inline'; "
            "connect-src 'self'; "
            "frame-src 'self'; "
            "font-src 'self' data:; "
            "base-uri 'self'; "
            "form-action 'self'"
        ),
    }
    if preview:
        headers["X-Robots-Tag"] = "noindex, nofollow"
    return headers


@router.get("/house-and-life", include_in_schema=False)
def house_and_life_page(request: Request, db: Session = Depends(get_db)):
    origin = _request_origin(request)
    preview = hol.is_preview_host(_request_host(request))
    content = hol.render_landing_html(db, origin=origin, path=hol.LANDING_PATH)
    return HTMLResponse(content=content, headers=_landing_headers(preview))


@router.get("/api/public/house-and-life/config")
def public_landing_config(request: Request, db: Session = Depends(get_db)):
    origin = _request_origin(request)
    preview = hol.is_preview_host(_request_host(request))
    data = hol.public_config(db, origin=origin, path=hol.LANDING_PATH)
    headers = {"Cache-Control": "no-store", **SECURITY_HEADERS}
    if preview:
        headers["X-Robots-Tag"] = "noindex, nofollow"
    return JSONResponse(content={"status": "success", "data": data}, headers=headers)


@router.get("/house-and-life/assets/{asset_path:path}", include_in_schema=False)
def house_and_life_asset(asset_path: str):
    clean = str(asset_path or "").replace("\\", "/").lstrip("/")
    if not clean or ".." in clean or not hol.ASSET_SAFE_RE.match(clean):
        raise_error(404, "Not found")
    suffix = Path(clean).suffix.lower()
    if suffix not in ASSET_SUFFIXES:
        raise_error(404, "Not found")
    candidate = (ASSET_ROOT / clean).resolve()
    try:
        candidate.relative_to(ASSET_ROOT)
    except ValueError:
        raise_error(404, "Not found")
    if not candidate.is_file():
        raise_error(404, "Not found")
    media_type = mimetypes.guess_type(candidate.name)[0]
    if candidate.suffix.lower() == ".webp":
        media_type = "image/webp"
    elif candidate.suffix.lower() == ".woff2":
        media_type = "font/woff2"
    cache = "public, max-age=300" if suffix in (".css", ".js") else "public, max-age=86400"
    headers = {
        **SECURITY_HEADERS,
        "Cache-Control": cache,
    }
    if clean.startswith("games/"):
        headers["X-Robots-Tag"] = "noindex, nofollow"
    return FileResponse(candidate, media_type=media_type, headers=headers)


@router.get("/house-and-life/game/{slug}", include_in_schema=False)
def house_and_life_game_frame(slug: str):
    entry = hol.resolve_game_entry(slug)
    if entry is None:
        raise_error(404, "Chưa có game này hoặc game chưa được duyệt phát hành.")
    headers = {
        "Cache-Control": "no-store",
        "X-Robots-Tag": "noindex, nofollow",
        "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": (
            "default-src 'self'; "
            "img-src 'self' data: https:; "
            "media-src 'self' https:; "
            "script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; "
            "frame-ancestors 'self'"
        ),
    }
    return FileResponse(entry, media_type="text/html; charset=utf-8", headers=headers)


@router.get("/house-and-life/sitemap.xml", include_in_schema=False)
def house_and_life_sitemap(request: Request, db: Session = Depends(get_db)):
    if hol.is_preview_host(_request_host(request)):
        raise_error(404, "Not found")
    origin = _request_origin(request)
    config = hol.public_config(db, origin=origin, path=hol.LANDING_PATH)
    canonical = html.escape(config["seo"]["canonical"], quote=True)
    body = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        "  <url>\n"
        f"    <loc>{canonical}</loc>\n"
        "    <changefreq>weekly</changefreq>\n"
        "    <priority>1.0</priority>\n"
        "  </url>\n"
        "</urlset>\n"
    )
    return Response(
        content=body,
        media_type="application/xml; charset=utf-8",
        headers={**SECURITY_HEADERS, "Cache-Control": "public, max-age=600"},
    )


@router.post("/api/public/house-and-life/house-lead")
def house_lead_submit(request: Request, body: dict = Body(default={}), db: Session = Depends(get_db)):
    lead = hol.validate_house_lead(body)
    host = _request_host(request)
    preview = hol.is_preview_host(host)
    configured = bool(get_house_crm_webhook_url())
    if configured:
        forwarded_ok, forward_status = hol.forward_house_lead(lead)
    else:
        forwarded_ok, forward_status = False, "not_configured"
    metadata = {
        "area": lead["area"],
        "budget": lead["budget"],
        "property_type": lead["property_type"],
        "form_type": "house_and_life_house",
        "forward_status": forward_status,
        "is_test": preview or not configured,
    }
    if configured and forwarded_ok:
        metadata["forward_status"] = "forwarded"
    hol.record_landing_event(
        db,
        event_type="house_lead_submit",
        request=request,
        body=body,
        metadata=metadata,
        entity_type="form",
        entity_id="house_lead",
    )
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise_error(500, "Chưa ghi nhận được nhu cầu. Vui lòng thử lại sau.")
    if not configured:
        if preview:
            return success(
                {
                    "test_mode": True,
                    "forwarded": False,
                    "stored_in_shared_cms": False,
                },
                message=(
                    "Form test staging: nhu cầu House đã được ghi nhận để kiểm thử, "
                    "chưa gửi tới CRM BĐS và không lưu thành lead trong CMS dùng chung."
                ),
            )
        raise_error(
            503,
            "Kênh nhận nhu cầu House chưa được nối CRM BĐS. Vui lòng gọi hotline hoặc thử lại sau.",
        )
    if not forwarded_ok:
        raise_error(
            502,
            "Chưa gửi được nhu cầu tới hệ thống BĐS. Vui lòng thử lại hoặc gọi hotline.",
        )
    return success(
        {
            "test_mode": False,
            "forwarded": True,
            "stored_in_shared_cms": False,
        },
        message="Đã gửi nhu cầu mua nhà đất tới hệ thống BĐS. Bộ phận phụ trách sẽ liên hệ theo thông tin bạn cung cấp.",
    )


@router.post("/api/public/house-and-life/life-registration")
def life_registration_submit(
    request: Request,
    body: dict = Body(default={}),
    db: Session = Depends(get_db),
):
    data = hol.validate_life_registration(body)
    row = hol.create_life_registration(db, data, request=request)
    metadata = {
        "service_key": data["service_key"],
        "contact_channel": data["contact_channel"],
        "form_type": "house_and_life_life",
        "is_test": bool(row.is_test),
        "source_channel": "life_form",
    }
    hol.record_landing_event(
        db,
        event_type="life_registration",
        request=request,
        body=body,
        metadata=metadata,
        entity_type="life_service",
        entity_id=data["service_key"],
    )
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise_error(500, "Chưa lưu được đăng ký. Vui lòng thử lại sau.")
    db.refresh(row)
    service_name = next(
        (item["name"] for item in hol.LIFE_SERVICES if item["key"] == data["service_key"]),
        data["service_key"],
    )
    if row.is_test:
        message = (
            f"Đã ghi nhận đăng ký quan tâm {service_name} (bản ghi test staging). "
            "Chưa gửi liên hệ thật."
        )
    else:
        message = (
            f"Đã ghi nhận đăng ký quan tâm {service_name}. "
            "Chúng tôi sẽ liên hệ khi dịch vụ có thông tin phù hợp."
        )
    return success(
        {
            "id": row.id,
            "service_key": row.service_key,
            "contact_channel": row.contact_channel,
            "is_test": bool(row.is_test),
            "stored": True,
        },
        message=message,
    )


@router.get("/api/house-and-life/summary")
def house_and_life_summary(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    return success(hol.landing_summary(db))

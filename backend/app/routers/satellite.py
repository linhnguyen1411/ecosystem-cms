"""API công khai cho bài viết vệ tinh: danh sách, chi tiết, sitemap/robots theo miền dịch vụ."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from ..database import get_db
from ..responses import success
from ..services.satellite_bridge import satellite_config, satellite_placement
from ..services.satellite_content import (
    SATELLITE_SERVICES,
    get_public_article,
    list_public_articles,
    robots_txt,
    sitemap_xml,
)

router = APIRouter()


@router.get("/api/public/satellites/{service_key}/config")
def public_satellite_config(service_key: str, db: Session = Depends(get_db)):
    return success(satellite_config(db, service_key))


@router.get("/api/public/affiliate/placements/{placement_code}")
def public_affiliate_placement(
    placement_code: str,
    service_key: str | None = Query(default=None),
    page: str = Query(default=""),
    db: Session = Depends(get_db),
):
    return success(satellite_placement(db, placement_code, service_key=service_key))


@router.get("/api/public/satellite/articles")
def public_satellite_articles(
    service_key: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    key = str(service_key or "").strip().lower() or None
    if key and key not in SATELLITE_SERVICES:
        key = key
    return success(list_public_articles(db, key))


@router.get("/api/public/satellite/articles/{service_key}/{slug}")
def public_satellite_article(service_key: str, slug: str, db: Session = Depends(get_db)):
    return success(get_public_article(db, str(service_key or "").strip().lower(), str(slug or "").strip()))


@router.get("/api/public/satellite/{service_key}/sitemap.xml")
def public_satellite_sitemap(service_key: str, db: Session = Depends(get_db)):
    xml = sitemap_xml(db, str(service_key or "").strip().lower())
    return Response(content=xml, media_type="application/xml")


@router.get("/api/public/satellite/{service_key}/robots.txt")
def public_satellite_robots(service_key: str, db: Session = Depends(get_db)):
    text = robots_txt(db, str(service_key or "").strip().lower())
    return Response(content=text, media_type="text/plain; charset=utf-8")

"""API kho deal affiliate + vị trí hiển thị cho vệ tinh."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Query, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..responses import raise_error, success
from ..services import deal_vault as vault
from ..services.audit import write_audit

router = APIRouter()


def _require_admin(ctx: AuthContext) -> None:
    ctx.require_scope("settings.system")


@router.get("/api/deal-vault/summary")
def deal_summary(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_admin(ctx)
    return success(vault.summary(db))


@router.get("/api/deal-vault/providers")
def deal_providers(
    ctx: AuthContext = Depends(get_current_auth),
    probe: bool = False,
):
    _require_admin(ctx)
    return success(vault.provider_status(probe=probe))


@router.post("/api/deal-vault/providers/shopee/probe")
def deal_shopee_probe(ctx: AuthContext = Depends(get_current_auth)):
    _require_admin(ctx)
    return success(vault.shopee_probe())


@router.post("/api/deal-vault/sync")
def deal_sync(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_admin(ctx)
    service_key = str(body.get("service_key") or "").strip()
    if not service_key:
        raise_error(400, "Thiếu service_key.")
    keywords = body.get("keywords")
    if isinstance(keywords, str):
        keywords = [part.strip() for part in keywords.split(",") if part.strip()]
    if keywords is not None and not isinstance(keywords, list):
        raise_error(400, "keywords phải là danh sách.")
    result = vault.sync_provider(
        db,
        service_key=service_key,
        provider=str(body.get("provider") or "shopee"),
        keywords=keywords,
        limit=int(body.get("limit") or 20),
    )
    write_audit(
        db,
        ctx.user.id,
        "sync",
        "deal_vault",
        service_key,
        after={
            "provider": result.get("provider"),
            "status": result.get("status"),
            "imported": result.get("imported"),
            "updated": result.get("updated"),
        },
    )
    db.commit()
    return success(result)


@router.get("/api/deal-vault/taxonomy")
def deal_taxonomy(
    service_key: str = "bds",
    ctx: AuthContext = Depends(get_current_auth),
):
    _require_admin(ctx)
    return success(vault.categories_for(service_key))


@router.get("/api/deal-vault/placements")
def deal_placements(
    service_key: str | None = None,
    ctx: AuthContext = Depends(get_current_auth),
):
    _require_admin(ctx)
    return success(vault.placements_for(service_key))


@router.get("/api/deal-vault/placements/{placement_code}/embed")
def deal_embed(
    placement_code: str,
    request: Request,
    ctx: AuthContext = Depends(get_current_auth),
):
    _require_admin(ctx)
    origin = str(request.base_url).rstrip("/")
    return success(vault.embed_code(placement_code, origin))


@router.get("/api/deal-vault/deals")
def deal_list(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    service_key: str | None = None,
    category: str | None = None,
    keyword: str | None = None,
    min_discount: str | None = None,
    min_commission: str | None = None,
    min_price: str | None = None,
    max_price: str | None = None,
    min_sales: str | None = None,
    min_rating: str | None = None,
    shop_type: str | None = None,
    in_stock: bool = False,
    expiring_soon: bool = False,
    visible_only: bool = False,
    sort: str = "score",
):
    _require_admin(ctx)
    data = vault.list_deals(
        db,
        service_key=service_key,
        category=category,
        keyword=keyword,
        min_discount=min_discount,
        min_commission=min_commission,
        min_price=min_price,
        max_price=max_price,
        min_sales=min_sales,
        min_rating=min_rating,
        shop_type=shop_type,
        in_stock=in_stock,
        expiring_soon=expiring_soon,
        visible_only=visible_only,
        sort=sort,
    )
    return success(data)


@router.post("/api/deal-vault/deals/import")
def deal_import(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_admin(ctx)
    service_key = str(body.get("service_key") or "").strip()
    items = body.get("items")
    if items is None and isinstance(body.get("deal"), dict):
        items = [body["deal"]]
    if items is None and body.get("product_id"):
        items = [body]
    source = str(body.get("source") or "manual").strip().lower()
    result = vault.import_deals(db, service_key, items or [], source=source)
    write_audit(
        db,
        ctx.user.id,
        "import",
        "deal_vault",
        result["service_key"],
        after={
            "source": result["source"],
            "created": result["created"],
            "updated": result["updated"],
        },
    )
    db.commit()
    return success(result)


@router.patch("/api/deal-vault/deals/{deal_id}")
def deal_update(
    deal_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_admin(ctx)
    result = vault.update_deal(db, deal_id, dict(body or {}))
    write_audit(
        db,
        ctx.user.id,
        "update",
        "deal",
        deal_id,
        after={
            "status": result.get("status"),
            "hidden_reasons": result.get("hidden_reasons"),
        },
    )
    db.commit()
    return success(result)


@router.get("/api/deal-vault/deals/{deal_id}/history")
def deal_history(
    deal_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_admin(ctx)
    return success(vault.deal_history(db, deal_id))


@router.get("/api/deal-vault/carts")
def cart_list(
    service_key: str | None = None,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_admin(ctx)
    return success(vault.list_carts(db, service_key))


@router.post("/api/deal-vault/carts")
def cart_create(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_admin(ctx)
    result = vault.create_cart(db, dict(body or {}))
    write_audit(
        db, ctx.user.id, "create", "deal_cart", result["id"],
        after={"service_key": result["service_key"], "name": result["name"], "deal_count": result["deal_count"]},
    )
    db.commit()
    return success(result)


@router.put("/api/deal-vault/carts/{cart_id}")
def cart_update(
    cart_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_admin(ctx)
    result = vault.update_cart(db, cart_id, dict(body or {}))
    write_audit(
        db, ctx.user.id, "update", "deal_cart", cart_id,
        after={"name": result["name"], "enabled": result["enabled"], "deal_count": result["deal_count"]},
    )
    db.commit()
    return success(result)


@router.delete("/api/deal-vault/carts/{cart_id}")
def cart_delete(
    cart_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_admin(ctx)
    vault.delete_cart(db, cart_id)
    write_audit(db, ctx.user.id, "delete", "deal_cart", cart_id)
    db.commit()
    return success(message="Đã xóa giỏ deal.")


@router.get("/api/deal-vault/assignments")
def assignment_list(
    service_key: str | None = None,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_admin(ctx)
    return success(vault.list_assignments(db, service_key))


@router.post("/api/deal-vault/assignments")
def assignment_create(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_admin(ctx)
    result = vault.create_assignment(db, dict(body or {}))
    write_audit(
        db, ctx.user.id, "create", "deal_assignment", result["id"],
        after={"placement_code": result["placement_code"], "cart_id": result["cart_id"]},
    )
    db.commit()
    return success(result)


@router.delete("/api/deal-vault/assignments/{assignment_id}")
def assignment_delete(
    assignment_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_admin(ctx)
    vault.delete_assignment(db, assignment_id)
    write_audit(db, ctx.user.id, "delete", "deal_assignment", assignment_id)
    db.commit()
    return success(message="Đã gỡ lịch gán vị trí.")


@router.get("/api/public/deal-widget")
def public_deal_widget(
    request: Request,
    placement: str = Query(...),
    db: Session = Depends(get_db),
):
    payload, etag = vault.build_widget(db, placement)
    headers = {
        "Cache-Control": f"public, max-age={vault.CACHE_TTL_SECONDS}",
        "ETag": etag,
    }
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return JSONResponse(payload, headers=headers)


@router.get("/go/deal/{deal_id}")
def deal_click_redirect(
    deal_id: str,
    request: Request,
    placement: str | None = None,
    cart: str | None = None,
    db: Session = Depends(get_db),
):
    result = vault.click_deal(
        db,
        deal_id,
        placement_code=placement,
        cart_id=cart,
        query_params=dict(request.query_params),
        user_agent=request.headers.get("user-agent"),
        referrer=request.headers.get("referer"),
        client_ip=vault.request_client_ip(request),
        host=request.headers.get("host"),
    )
    return RedirectResponse(
        url=result["redirect_url"],
        status_code=302,
        headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"},
    )


WIDGET_JS = r"""
(function () {
  var script = document.currentScript;
  var base = script && script.src ? new URL(script.src).origin : '';
  function esc(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function money(value) {
    if (value == null || value === '') return '';
    try { return Number(value).toLocaleString('vi-VN') + 'đ'; } catch (e) { return esc(value) + 'đ'; }
  }
  function render(root, data) {
    if (!data || !Array.isArray(data.items) || data.items.length === 0) {
      var msg = data && data.empty_state ? data.empty_state.message : 'Chưa có deal khả dụng.';
      root.innerHTML = '<div class="ec-dw-empty" style="padding:10px;border:1px dashed #cbd5e1;border-radius:10px;font:12px/1.5 system-ui;color:#64748b">' + esc(msg) + '</div>';
      return;
    }
    var cards = data.items.map(function (item) {
      var img = item.image ? '<img src="' + esc(item.image) + '" alt="' + esc(item.name) + '" loading="lazy" style="width:56px;height:56px;object-fit:cover;border-radius:8px;flex:0 0 auto" />' : '';
      var discount = item.discount_percent != null ? '<span style="background:#fee2e2;color:#b91c1c;font-weight:700;padding:1px 6px;border-radius:999px">-' + esc(Math.round(item.discount_percent)) + '%</span>' : '';
      var old = item.original_price && item.original_price > item.current_price ? '<span style="text-decoration:line-through;color:#94a3b8">' + esc(money(item.original_price)) + '</span>' : '';
      var meta = [];
      if (item.shop_name) meta.push(esc(item.shop_name));
      if (item.rating != null) meta.push('★ ' + esc(item.rating));
      if (item.sales != null) meta.push(esc(item.sales) + ' đã bán');
      if (item.commission_percent != null) meta.push('HH ' + esc(item.commission_percent) + '%');
      return '<a href="' + esc(base + item.click_url) + '" target="_blank" rel="' + esc(item.rel || 'sponsored nofollow noopener') + '" ' +
        'style="display:flex;gap:8px;align-items:center;text-decoration:none;color:#0f172a;border:1px solid #e2e8f0;border-radius:10px;padding:8px;background:#fff">' +
        img +
        '<span style="min-width:0;flex:1">' +
        '<span style="display:block;font:600 12px/1.35 system-ui;overflow:hidden;text-overflow:ellipsis;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical">' + esc(item.name) + '</span>' +
        '<span style="display:block;margin-top:2px;font:700 12px/1.2 system-ui;color:#dc2626">' + esc(money(item.current_price)) + ' ' + old + ' ' + discount + '</span>' +
        (meta.length ? '<span style="display:block;margin-top:2px;font:11px/1.3 system-ui;color:#64748b">' + meta.join(' · ') + '</span>' : '') +
        '<span style="display:inline-block;margin-top:3px;font:10px/1.2 system-ui;color:#7c3aed">' + esc(item.affiliate_disclosure || 'Affiliate') + '</span>' +
        '</span></a>';
    }).join('');
    var title = data.cart && data.cart.name ? '<div style="font:700 13px/1.3 system-ui;margin-bottom:6px">' + esc(data.cart.name) + '</div>' : '';
    var disclosure = data.disclosure ? '<div style="margin-top:6px;font:10px/1.4 system-ui;color:#64748b">' + esc(data.disclosure) + '</div>' : '';
    root.innerHTML = '<div class="ec-deal-widget" style="display:grid;gap:6px;max-width:100%">' + title + cards + disclosure + '</div>';
  }
  function mount() {
    var nodes = document.querySelectorAll('[data-deal-widget]');
    nodes.forEach(function (root) {
      if (root.getAttribute('data-ec-dw-ready')) return;
      root.setAttribute('data-ec-dw-ready', '1');
      var placement = root.getAttribute('data-deal-widget');
      fetch(base + '/api/public/deal-widget?placement=' + encodeURIComponent(placement))
        .then(function (res) { if (!res.ok) throw new Error('HTTP ' + res.status); return res.json(); })
        .then(function (data) { render(root, data); })
        .catch(function () { render(root, { empty_state: { message: 'Chưa tải được deal affiliate.' } }); });
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount); else mount();
})();
"""


@router.get("/widgets/deal-widget.js")
def deal_widget_script():
    return Response(
        content=WIDGET_JS,
        media_type="application/javascript; charset=utf-8",
        headers={"Cache-Control": "public, max-age=300"},
    )

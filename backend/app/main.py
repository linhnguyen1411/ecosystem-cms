import re

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import get_settings
from .hlcp_errors import (
    HlcpError,
    generic_hlcp_error,
    hlcp_error_content,
    hlcp_error_response,
    is_hlcp_path,
    request_id_for,
)
from .rate_limit import RateLimitMiddleware
from .routers import (
    affiliate,
    ai_gateway,
    ai_keys,
    analytics,
    audit,
    auth,
    automations,
    blog,
    bds_source,
    channels,
    chat,
    customers,
    dashboard,
    deal_vault,
    dedupe,
    health,
    hlcp,
    house_and_life,
    lead_magnet,
    leads,
    moderation,
    notifications,
    properties,
    public,
    rbac_admin,
    sales,
    seo,
    service_cms,
    satellite,
    settings as settings_router,
    site_products,
    shortlinks,
    team,
    users,
    utilities,
    viewings,
    wallet,
)

settings = get_settings()

app = FastAPI(title="CMS API", version="0.1.0")

cors_origins = [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]
app.add_middleware(RateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


API_VERSION = "v1"
HLCP_ALLOW_HEADERS = (
    "Content-Type, X-HLCP-Public-Key, X-HLCP-Service-Key, X-HLCP-Timestamp, "
    "X-HLCP-Nonce, X-HLCP-Signature, X-Request-Id"
)
REQUESTED_HEADERS_PATTERN = re.compile(r"^[A-Za-z0-9,_\-\s]{1,500}$")
ORIGIN_PATTERN = re.compile(r"^https?://[^\s/]+$", re.IGNORECASE)


def _hlcp_headers(request: Request) -> dict[str, str]:
    headers = {"X-Request-Id": request_id_for(request)}
    allowed_origin = getattr(getattr(request, "state", None), "hlcp_allowed_origin", None)
    if allowed_origin:
        headers["Access-Control-Allow-Origin"] = str(allowed_origin)
        headers["Vary"] = "Origin"
    return headers


def _hlcp_preflight(request: Request) -> Response:
    headers = {
        "X-API-Version": API_VERSION,
        "X-Request-Id": request_id_for(request),
        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
        "Access-Control-Max-Age": "600",
        "Vary": "Origin",
    }
    origin = str(request.headers.get("origin") or "").strip()
    if ORIGIN_PATTERN.match(origin):
        headers["Access-Control-Allow-Origin"] = origin
    requested = str(request.headers.get("access-control-request-headers") or "").strip()
    if requested and REQUESTED_HEADERS_PATTERN.match(requested):
        headers["Access-Control-Allow-Headers"] = requested
    else:
        headers["Access-Control-Allow-Headers"] = HLCP_ALLOW_HEADERS
    return Response(status_code=204, headers=headers)


@app.middleware("http")
async def api_version_middleware(request: Request, call_next):
    path = request.scope.get("path") or ""
    hlcp_path = is_hlcp_path(path)
    if hlcp_path:
        request_id_for(request)
        if request.method.upper() == "OPTIONS":
            return _hlcp_preflight(request)
    elif path.startswith("/api/v1/"):
        request.scope["path"] = "/api/" + path[len("/api/v1/") :]
        request.scope["raw_path"] = request.scope["path"].encode("utf-8")
    response = await call_next(request)
    if hlcp_path:
        if "x-request-id" not in response.headers:
            response.headers["X-Request-Id"] = request_id_for(request)
        allowed_origin = getattr(request.state, "hlcp_allowed_origin", None)
        if allowed_origin and "access-control-allow-origin" not in response.headers:
            response.headers["Access-Control-Allow-Origin"] = str(allowed_origin)
            vary = response.headers.get("Vary") or ""
            parts = [part.strip().lower() for part in vary.split(",") if part.strip()]
            if "origin" not in parts:
                response.headers["Vary"] = f"{vary}, Origin" if vary else "Origin"
    response.headers["X-API-Version"] = API_VERSION
    return response


@app.exception_handler(HlcpError)
async def hlcp_exception_handler(request: Request, exc: HlcpError):
    response = hlcp_error_response(request, exc)
    for key, value in _hlcp_headers(request).items():
        if key.lower() not in {name.lower() for name in response.headers.keys()}:
            response.headers[key] = value
    return response


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    if is_hlcp_path(request.scope.get("path")):
        code, message = generic_hlcp_error(exc.status_code)
        headers = _hlcp_headers(request)
        if exc.headers:
            for key, value in exc.headers.items():
                headers.setdefault(key, value)
        return JSONResponse(
            status_code=exc.status_code,
            content=hlcp_error_content(code, message, request_id_for(request)),
            headers=headers,
        )
    detail = exc.detail
    body: dict = {"status": "error", "message": "Có lỗi xảy ra."}
    if isinstance(detail, dict):
        body["message"] = str(detail.get("message") or "Có lỗi xảy ra.")
        if detail.get("code"):
            body["code"] = detail["code"]
        for key, value in detail.items():
            if key not in ("message", "code"):
                body[key] = value
    elif isinstance(detail, str) and detail:
        body["message"] = detail
    return JSONResponse(status_code=exc.status_code, content=body)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    if is_hlcp_path(request.scope.get("path")):
        return JSONResponse(
            status_code=400,
            content=hlcp_error_content(
                "invalid_request", "request failed validation", request_id_for(request)
            ),
            headers=_hlcp_headers(request),
        )
    return JSONResponse(
        status_code=400,
        content={"status": "error", "message": "Dữ liệu gửi lên không hợp lệ."},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    if is_hlcp_path(request.scope.get("path")):
        return JSONResponse(
            status_code=500,
            content=hlcp_error_content(
                "internal_error", "unexpected server error", request_id_for(request)
            ),
            headers=_hlcp_headers(request),
        )
    message = str(exc) if settings.env != "production" else "Có lỗi hệ thống. Vui lòng thử lại."
    return JSONResponse(status_code=500, content={"status": "error", "message": message})


for module in (
    health,
    auth,
    ai_gateway,
    ai_keys,
    automations,
    channels,
    dedupe,
    wallet,
    properties,
    moderation,
    public,
    lead_magnet,
    chat,
    customers,
    leads,
    notifications,
    audit,
    viewings,
    settings_router,
    shortlinks,
    affiliate,
    utilities,
    analytics,
    sales,
    users,
    team,
    rbac_admin,
    blog,
    dashboard,
    site_products,
    bds_source,
    service_cms,
    deal_vault,
    satellite,
    house_and_life,
    hlcp,
    seo,
):
    app.include_router(module.router)

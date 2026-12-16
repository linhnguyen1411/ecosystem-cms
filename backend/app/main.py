from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import get_settings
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


@app.middleware("http")
async def api_version_middleware(request: Request, call_next):
    path = request.scope.get("path") or ""
    if path.startswith("/api/v1/"):
        request.scope["path"] = "/api/" + path[len("/api/v1/") :]
        request.scope["raw_path"] = request.scope["path"].encode("utf-8")
    response = await call_next(request)
    response.headers["X-API-Version"] = API_VERSION
    return response


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(_request: Request, exc: StarletteHTTPException):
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
async def validation_exception_handler(_request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=400,
        content={"status": "error", "message": "Dữ liệu gửi lên không hợp lệ."},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception):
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
    seo,
):
    app.include_router(module.router)

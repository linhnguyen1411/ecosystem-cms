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
    blog,
    channels,
    chat,
    customers,
    dashboard,
    dedupe,
    health,
    leads,
    moderation,
    notifications,
    properties,
    public,
    rbac_admin,
    sales,
    seo,
    settings as settings_router,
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
    channels,
    dedupe,
    wallet,
    properties,
    moderation,
    public,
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
    seo,
):
    app.include_router(module.router)

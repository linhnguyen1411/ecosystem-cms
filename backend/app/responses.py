from fastapi.responses import JSONResponse
from fastapi import HTTPException


def success(data=None, message: str | None = None, **extra) -> dict:
    payload: dict = {"status": "success"}
    if message is not None:
        payload["message"] = message
    if data is not None:
        payload["data"] = data
    payload.update(extra)
    return payload


def error_response(status_code: int, message: str, code: str | None = None, **extra) -> JSONResponse:
    body: dict = {"status": "error", "message": message}
    if code:
        body["code"] = code
    body.update(extra)
    return JSONResponse(status_code=status_code, content=body)


def raise_error(status_code: int, message: str, code: str | None = None, **extra):
    detail: dict = {"message": message}
    if code:
        detail["code"] = code
    detail.update(extra)
    raise HTTPException(status_code=status_code, detail=detail)

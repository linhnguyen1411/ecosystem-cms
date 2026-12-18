"""Endpoint chuẩn hlcp/1: ingestion event/batch, placement affiliate, config dịch vụ."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..hlcp_errors import HlcpError, request_id_for
from ..rate_limit import client_ip
from ..services import hlcp as hlcp_service
from ..services.hlcp_auth import (
    authenticate_request,
    enforce_delivery_rate_limit,
    enforce_ingestion_rate_limit,
)
from ..services.hlcp_schema import (
    MAX_BATCH_BYTES,
    MAX_EVENT_BYTES,
    validate_batch_envelope,
)

router = APIRouter()


def _client_ip_or_none(request: Request) -> str | None:
    value = client_ip(request)
    if not value or value == "unknown":
        return None
    return value


async def _read_body(request: Request, limit: int) -> bytes:
    declared = request.headers.get("content-length")
    if declared:
        try:
            if int(declared) > limit:
                raise HlcpError(413, "payload_too_large", "request body is too large")
        except ValueError:
            pass
    chunks = bytearray()
    async for chunk in request.stream():
        if not chunk:
            continue
        if len(chunks) + len(chunk) > limit:
            raise HlcpError(413, "payload_too_large", "request body is too large")
        chunks.extend(chunk)
    return bytes(chunks)


def _reject_constant(value: str):
    raise ValueError(f"invalid JSON constant: {value}")


def _parse_json(body: bytes):
    if not body or not body.strip():
        raise HlcpError(400, "invalid_request", "request body is required")
    try:
        text = body.decode("utf-8")
        return json.loads(text, parse_constant=_reject_constant)
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise HlcpError(400, "invalid_request", "request body must be valid JSON")


def _json_response(request: Request, payload: dict, status_code: int) -> JSONResponse:
    response = JSONResponse(status_code=status_code, content=payload)
    response.headers["X-Request-Id"] = request_id_for(request)
    return response


@router.post("/api/v1/analytics/events")
async def ingest_single_event(request: Request, db: Session = Depends(get_db)):
    body = await _read_body(request, MAX_EVENT_BYTES)
    auth = authenticate_request(db, request, body=body)
    enforce_ingestion_rate_limit(request, auth, event_count=1)
    payload = _parse_json(body)
    ack = hlcp_service.ingest_event(
        db, auth, payload, client_ip=_client_ip_or_none(request)
    )
    return _json_response(request, ack, 202)


@router.post("/api/v1/analytics/events/batch")
async def ingest_event_batch(request: Request, db: Session = Depends(get_db)):
    body = await _read_body(request, MAX_BATCH_BYTES)
    auth = authenticate_request(db, request, body=body)
    payload = _parse_json(body)
    events = validate_batch_envelope(
        payload, auth_mode=auth.mode, auth_service_key=auth.service_key
    )
    enforce_ingestion_rate_limit(request, auth, event_count=len(events))
    ack = hlcp_service.ingest_batch(
        db, auth, events, client_ip=_client_ip_or_none(request)
    )
    return _json_response(request, ack, 202)


@router.get("/api/v1/affiliate/placements/{placement_code}")
def get_placement(
    placement_code: str,
    request: Request,
    db: Session = Depends(get_db),
    page: str | None = None,
):
    if page is not None and len(page) > 500:
        raise HlcpError(400, "invalid_request", "page must be at most 500 characters")
    auth = authenticate_request(db, request)
    enforce_delivery_rate_limit(request, auth)
    payload = hlcp_service.build_hlcp_placement(db, placement_code, auth)
    return _json_response(request, payload, 200)


@router.get("/api/v1/config/{service_key}")
def get_config(
    service_key: str,
    request: Request,
    db: Session = Depends(get_db),
):
    auth = authenticate_request(db, request)
    enforce_delivery_rate_limit(request, auth)
    payload = hlcp_service.build_config_payload(db, service_key, auth)
    return _json_response(request, payload, 200)

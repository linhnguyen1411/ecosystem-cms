"""Super-admin AI provider key pool: encrypted storage, quota tracking and rotation."""

from __future__ import annotations

import base64
import json
import os
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy.orm import Session

from ..models import AiProviderAccount, iso, utcnow

KEY_CONTEXT = "ai_key"
CURRENT_KID = "k1"
PREVIOUS_KID = "k0"

AI_PROVIDER_PRESETS: list[dict] = [
    {
        "id": "groq",
        "label": "Groq",
        "baseUrl": "https://api.groq.com/openai/v1",
        "models": ["qwen/qwen3.8-27b", "openai/gpt-oss-120b", "openai/gpt-oss-20b"],
        "defaultModel": "qwen/qwen3.8-27b",
        "note": "Free tier mạnh, tốc độ cao. Groq đã gỡ các model Llama 3.x, chỉ dùng model trong danh sách này. Tạo key tại console.groq.com",
    },
    {
        "id": "cerebras",
        "label": "Cerebras",
        "baseUrl": "https://api.cerebras.ai/v1",
        "models": ["qwen-3.8-27b", "gpt-oss-120b"],
        "defaultModel": "qwen-3.8-27b",
        "note": "Free trial rất nhanh. Tạo key tại cloud.cerebras.ai",
    },
    {
        "id": "mistral",
        "label": "Mistral",
        "baseUrl": "https://api.mistral.ai/v1",
        "models": ["mistral-small-4-0-26-03", "ministral-3-14b-25-12", "mistral-large-4-0"],
        "defaultModel": "mistral-small-4-0-26-03",
        "note": "Có free tier thử nghiệm. Tạo key tại console.mistral.ai",
    },
    {
        "id": "gemini",
        "label": "Google Gemini",
        "baseUrl": "https://generativelanguage.googleapis.com/v1beta",
        "models": ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-2.5-flash"],
        "defaultModel": "gemini-3.5-flash-lite",
        "note": "Free tier: chỉ gemini-3.5-flash-lite (3.5-flash tính phí). Tạo key tại aistudio.google.com/apikey",
    },
    {
        "id": "zai",
        "label": "Z.ai (GLM)",
        "baseUrl": "https://api.z.ai/api/paas/v4",
        "models": ["glm-5.3-flash", "glm-5.3", "glm-4.7-flash"],
        "defaultModel": "glm-5.3-flash",
        "note": "GLM-5.3-Flash đang miễn phí có thời hạn, GLM-4.x-Flash free vĩnh viễn. Tạo key tại z.ai",
    },
    {
        "id": "cloudflare",
        "label": "Cloudflare Workers AI",
        "baseUrl": "https://api.cloudflare.com/client/v4/accounts/<ACCOUNT_ID>/ai/v1",
        "models": ["@cf/meta/llama-3.1-8b-instruct"],
        "defaultModel": "@cf/meta/llama-3.1-8b-instruct",
        "note": "Free 10.000 Neurons/ngày. Thay <ACCOUNT_ID> bằng Account ID Cloudflare; token tạo ở My Profile > API Tokens (quyền Workers AI).",
    },
    {
        "id": "qwen",
        "label": "Qwen (Alibaba)",
        "baseUrl": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
        "models": ["qwen3.8-flash", "qwen3.7-plus", "qwen3.8-max"],
        "defaultModel": "qwen3.8-flash",
        "note": "Free 1 triệu token/model trong 90 ngày. Nếu endpoint cũ lỗi, dán Base URL trong console (https://<workspace-id>.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1). Tạo key tại modelstudio.console.alibabacloud.com",
    },
    {
        "id": "kimi",
        "label": "Kimi (Moonshot)",
        "baseUrl": "https://api.moonshot.ai/v1",
        "models": ["kimi-k2.6", "kimi-k3", "kimi-k2.7-code"],
        "defaultModel": "kimi-k2.6",
        "note": "Không có free tier, cần nạp tối thiểu $1. Tạo key tại platform.moonshot.ai/console/api-keys",
    },
    {
        "id": "openai",
        "label": "OpenAI",
        "baseUrl": "https://api.openai.com/v1",
        "models": ["gpt-4o-mini", "gpt-4.1-mini", "gpt-4o"],
        "defaultModel": "gpt-4o-mini",
        "note": "Trả phí theo token. platform.openai.com/api-keys",
    },
    {
        "id": "custom",
        "label": "Khác (OpenAI-compatible)",
        "baseUrl": "",
        "models": [],
        "defaultModel": "",
        "note": "Bất kỳ endpoint /chat/completions tương thích OpenAI",
    },
]


class _ProviderTimeout(RuntimeError):
    pass


def normalize_endpoint(endpoint: str) -> str:
    return str(endpoint or "").strip().rstrip("/")


def is_gemini_provider(provider: str) -> bool:
    return str(provider or "").lower() == "gemini"


def preset_for(provider: str) -> dict | None:
    pid = str(provider or "").lower()
    for preset in AI_PROVIDER_PRESETS:
        if preset["id"] == pid:
            return preset
    return None


# ---------------------------------------------------------------------------
# Secret encryption (AES-256-GCM, tương thích envelope `enc:k1:iv:tag:data` của Node cũ)
# ---------------------------------------------------------------------------


def _parse_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    values: dict[str, str] = {}
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        key, value = line.split("=", 1)
        key = key.strip()
        if not key:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        values[key] = value
    return values


def _env_secret(name: str) -> str:
    direct = str(os.environ.get(name) or "").strip()
    if direct:
        return direct
    root = Path(__file__).resolve().parents[3]
    candidates = [Path.cwd() / ".env", root / ".env", root / "backend" / ".env"]
    seen: set[Path] = set()
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
        except OSError:
            continue
        if resolved in seen:
            continue
        seen.add(resolved)
        value = str(_parse_env_file(resolved).get(name) or "").strip()
        if value:
            return value
    return ""


def _derive_key(master_secret: str, context: str) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"",
        info=f"settings-secret:{context}".encode("utf-8"),
    ).derive(master_secret.encode("utf-8"))


def _master_secret(kid: str) -> str:
    if kid == CURRENT_KID:
        value = _env_secret("TOKEN_ENCRYPTION_KEY")
        if not value:
            raise RuntimeError("Thiếu TOKEN_ENCRYPTION_KEY để mã hoá API key.")
        return value
    if kid == PREVIOUS_KID:
        value = _env_secret("TOKEN_ENCRYPTION_KEY_PREVIOUS")
        if not value:
            raise RuntimeError("Thiếu TOKEN_ENCRYPTION_KEY_PREVIOUS cho khoá k0.")
        return value
    raise ValueError(f"Khoá mã hoá không hỗ trợ: {kid}")


def encrypt_secret(plaintext: str, context: str = KEY_CONTEXT) -> str:
    if not plaintext:
        return ""
    key = _derive_key(_master_secret(CURRENT_KID), context)
    iv = os.urandom(12)
    sealed = AESGCM(key).encrypt(iv, plaintext.encode("utf-8"), None)
    tag, ciphertext = sealed[-16:], sealed[:-16]
    return (
        f"enc:{CURRENT_KID}:{base64.b64encode(iv).decode()}:"
        f"{base64.b64encode(tag).decode()}:{base64.b64encode(ciphertext).decode()}"
    )


def decrypt_secret(value: str | None, context: str = KEY_CONTEXT) -> str:
    if not value:
        return ""
    trimmed = str(value).strip()
    if not trimmed.startswith("enc:"):
        return trimmed
    parts = trimmed.split(":")
    if len(parts) != 5:
        raise ValueError("Định dạng secret mã hoá không hợp lệ.")
    _, kid, iv_b64, tag_b64, data_b64 = parts
    if kid not in (CURRENT_KID, PREVIOUS_KID):
        raise ValueError(f"Khoá mã hoá không hỗ trợ: {kid}")
    key = _derive_key(_master_secret(kid), context)
    iv = base64.b64decode(iv_b64)
    tag = base64.b64decode(tag_b64)
    ciphertext = base64.b64decode(data_b64)
    plain = AESGCM(key).decrypt(iv, ciphertext + tag, None)
    return plain.decode("utf-8")


def mask_key(plain: str) -> str:
    key = str(plain or "")
    if not key:
        return ""
    if len(key) <= 8:
        return "••••"
    return f"{key[:3]}••••{key[-4:]}"


def decrypt_key(enc: str) -> str:
    try:
        return decrypt_secret(enc, KEY_CONTEXT)
    except Exception:  # noqa: BLE001
        return ""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _today_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _month_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def _to_number(value) -> int | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number < 0:  # NaN hoặc âm
        return None
    return int(number)


def _percent(used: int, limit: int | None) -> float | None:
    if limit is None or limit <= 0:
        return None
    return min(100, round((used / limit) * 1000) / 10)


def _is_within_quota(row: AiProviderAccount) -> bool:
    if row.daily_token_limit is not None and (row.used_tokens_today or 0) >= row.daily_token_limit:
        return False
    if row.monthly_token_limit is not None and (row.used_tokens_month or 0) >= row.monthly_token_limit:
        return False
    return True


def refresh_usage_windows(db: Session) -> None:
    day = _today_key()
    month = _month_key()
    changed = False
    rows = db.query(AiProviderAccount).all()
    for row in rows:
        if row.usage_day != day:
            row.used_tokens_today = 0
            row.usage_day = day
            changed = True
        if row.usage_month != month:
            row.used_tokens_month = 0
            row.usage_month = month
            changed = True
    if changed:
        db.commit()


def to_view(row: AiProviderAccount) -> dict:
    plain = decrypt_key(row.api_key_enc)
    preset = preset_for(row.provider)
    return {
        "id": row.id,
        "provider": row.provider,
        "providerLabel": (preset or {}).get("label") or row.provider,
        "label": row.label,
        "baseUrl": row.base_url,
        "model": row.model,
        "enabled": bool(row.enabled),
        "priority": row.priority,
        "hasKey": bool(plain),
        "apiKeyMasked": mask_key(plain),
        "dailyTokenLimit": row.daily_token_limit,
        "monthlyTokenLimit": row.monthly_token_limit,
        "usedTokensToday": row.used_tokens_today or 0,
        "usedTokensMonth": row.used_tokens_month or 0,
        "todayPercent": _percent(row.used_tokens_today or 0, row.daily_token_limit),
        "monthPercent": _percent(row.used_tokens_month or 0, row.monthly_token_limit),
        "quotaExhausted": not _is_within_quota(row),
        "lastError": row.last_error,
        "lastUsedAt": iso(row.last_used_at),
        "lastTestedAt": iso(row.last_tested_at),
        "lastTestOk": row.last_test_ok,
        "createdAt": iso(row.created_at),
        "updatedAt": iso(row.updated_at),
    }


def _validate_input(db: Session, input_data: dict, existing: AiProviderAccount | None = None) -> dict:
    provider = str(input_data.get("provider") or (existing.provider if existing else "") or "").strip().lower()
    if not provider:
        raise ValueError("Thiếu nhà cung cấp (provider).")
    preset = preset_for(provider)

    api_key_raw = str(input_data.get("apiKey") or "").strip()
    looks_masked = "••••" in api_key_raw or "****" in api_key_raw or "…" in api_key_raw
    new_key = api_key_raw if api_key_raw and not looks_masked else ""
    if not existing and not new_key:
        raise ValueError("Thiếu API key.")

    raw_base_url = input_data.get("baseUrl")
    if raw_base_url is None:
        raw_base_url = existing.base_url if existing else (preset or {}).get("baseUrl", "")
    base_url = normalize_endpoint(str(raw_base_url or "").strip())
    if not base_url:
        raise ValueError("Thiếu Base URL.")
    if not base_url.lower().startswith(("http://", "https://")):
        raise ValueError("Base URL phải bắt đầu bằng http(s)://.")

    raw_model = input_data.get("model")
    if raw_model is None:
        raw_model = existing.model if existing else (preset or {}).get("defaultModel", "")
    model = str(raw_model or "").strip()
    if not model:
        raise ValueError("Thiếu model.")

    raw_label = input_data.get("label")
    if raw_label is None:
        raw_label = existing.label if existing else (preset or {}).get("label", "")
    label = str(raw_label or "").strip() or (preset or {}).get("label") or provider

    priority_raw = _to_number(input_data.get("priority"))
    priority = priority_raw if priority_raw is not None else ((existing.priority if existing else None) or 100)

    if "dailyTokenLimit" in input_data:
        daily_limit = _to_number(input_data.get("dailyTokenLimit"))
    else:
        daily_limit = existing.daily_token_limit if existing else None
    if "monthlyTokenLimit" in input_data:
        monthly_limit = _to_number(input_data.get("monthlyTokenLimit"))
    else:
        monthly_limit = existing.monthly_token_limit if existing else None

    if "enabled" in input_data and input_data.get("enabled") is not None:
        enabled = bool(input_data.get("enabled"))
    else:
        enabled = bool(existing.enabled) if existing else True

    return {
        "provider": provider,
        "label": label,
        "baseUrl": base_url,
        "model": model,
        "newKey": new_key,
        "enabled": enabled,
        "priority": priority,
        "dailyTokenLimit": daily_limit,
        "monthlyTokenLimit": monthly_limit,
    }


def list_accounts(db: Session) -> list[dict]:
    refresh_usage_windows(db)
    rows = (
        db.query(AiProviderAccount)
        .order_by(AiProviderAccount.priority.asc(), AiProviderAccount.created_at.asc())
        .all()
    )
    return [to_view(row) for row in rows]


def create_account(db: Session, input_data: dict) -> dict:
    values = _validate_input(db, input_data or {})
    row = AiProviderAccount(
        id=f"aikey-{uuid.uuid4().hex[:16]}",
        provider=values["provider"],
        label=values["label"],
        base_url=values["baseUrl"],
        model=values["model"],
        api_key_enc=encrypt_secret(values["newKey"], KEY_CONTEXT),
        enabled=values["enabled"],
        priority=values["priority"],
        daily_token_limit=values["dailyTokenLimit"],
        monthly_token_limit=values["monthlyTokenLimit"],
        used_tokens_today=0,
        used_tokens_month=0,
        usage_day=_today_key(),
        usage_month=_month_key(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return to_view(row)


def update_account(db: Session, account_id: str, input_data: dict) -> dict | None:
    existing = db.query(AiProviderAccount).filter(AiProviderAccount.id == account_id).first()
    if not existing:
        return None
    values = _validate_input(db, input_data or {}, existing)
    existing.provider = values["provider"]
    existing.label = values["label"]
    existing.base_url = values["baseUrl"]
    existing.model = values["model"]
    existing.enabled = values["enabled"]
    existing.priority = values["priority"]
    existing.daily_token_limit = values["dailyTokenLimit"]
    existing.monthly_token_limit = values["monthlyTokenLimit"]
    if values["newKey"]:
        existing.api_key_enc = encrypt_secret(values["newKey"], KEY_CONTEXT)
        existing.last_error = None
    existing.updated_at = utcnow()
    db.commit()
    db.refresh(existing)
    return to_view(existing)


def delete_account(db: Session, account_id: str) -> bool:
    existing = db.query(AiProviderAccount).filter(AiProviderAccount.id == account_id).first()
    if not existing:
        return False
    db.delete(existing)
    db.commit()
    return True


def reset_usage(db: Session, account_id: str) -> dict | None:
    existing = db.query(AiProviderAccount).filter(AiProviderAccount.id == account_id).first()
    if not existing:
        return None
    existing.used_tokens_today = 0
    existing.used_tokens_month = 0
    existing.usage_day = _today_key()
    existing.usage_month = _month_key()
    existing.updated_at = utcnow()
    db.commit()
    db.refresh(existing)
    return to_view(existing)


def get_pool_summary(db: Session) -> dict:
    refresh_usage_windows(db)
    rows = db.query(AiProviderAccount).all()
    enabled = [row for row in rows if row.enabled]
    available = [row for row in enabled if _is_within_quota(row)]
    return {
        "total": len(rows),
        "enabled": len(enabled),
        "available": len(available),
        "exhausted": len(enabled) - len(available),
    }


def pick_pool_accounts(db: Session) -> list[dict]:
    refresh_usage_windows(db)
    rows = (
        db.query(AiProviderAccount)
        .filter(AiProviderAccount.enabled.is_(True))
        .order_by(AiProviderAccount.priority.asc(), AiProviderAccount.created_at.asc())
        .all()
    )
    accounts: list[dict] = []
    for row in rows:
        if not _is_within_quota(row):
            continue
        api_key = decrypt_key(row.api_key_enc)
        if not api_key:
            continue
        accounts.append(
            {
                "id": row.id,
                "provider": row.provider,
                "label": row.label,
                "baseUrl": row.base_url,
                "model": row.model,
                "apiKey": api_key,
            }
        )
    return accounts


def record_account_usage(db: Session, account_id: str, tokens: int) -> None:
    amount = max(0, int(tokens or 0))
    if not amount:
        return
    try:
        row = db.query(AiProviderAccount).filter(AiProviderAccount.id == account_id).first()
        if not row:
            return
        row.used_tokens_today = (row.used_tokens_today or 0) + amount
        row.used_tokens_month = (row.used_tokens_month or 0) + amount
        row.usage_day = _today_key()
        row.usage_month = _month_key()
        row.last_used_at = utcnow()
        row.last_error = None
        db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()


def mark_account_error(db: Session, account_id: str, error: str) -> None:
    try:
        row = db.query(AiProviderAccount).filter(AiProviderAccount.id == account_id).first()
        if not row:
            return
        row.last_error = str(error or "")[:500]
        row.last_used_at = utcnow()
        db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()


# ---------------------------------------------------------------------------
# HTTP helper + live test
# ---------------------------------------------------------------------------


def estimate_tokens(text: str) -> int:
    return max(1, (len(str(text or "")) + 3) // 4)


def resolve_token_usage(usage: dict | None, prompt_text: str, output_text: str) -> int:
    if isinstance(usage, dict):
        reported = usage.get("total_tokens")
        if reported is None:
            reported = usage.get("totalTokenCount")
        try:
            if reported is not None and float(reported) > 0:
                return int(float(reported))
        except (TypeError, ValueError):
            pass
    return estimate_tokens(prompt_text) + estimate_tokens(output_text)


def _post_json(url: str, payload: dict, headers: dict, timeout_seconds: float) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            body = response.read().decode("utf-8", "ignore")
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "ignore")
        message = raw
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                err = parsed.get("error")
                if isinstance(err, dict):
                    message = str(err.get("message") or err.get("status") or raw)
                elif isinstance(err, str):
                    message = err
                elif parsed.get("message"):
                    message = str(parsed["message"])
        except ValueError:
            pass
        raise RuntimeError(f"{message[:300]}" if message else f"HTTP {exc.code}") from exc
    except (TimeoutError, socket.timeout) as exc:
        raise _ProviderTimeout("Hết thời gian chờ phản hồi.") from exc
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, (TimeoutError, socket.timeout)) or "timed out" in str(reason).lower():
            raise _ProviderTimeout("Hết thời gian chờ phản hồi.") from exc
        raise RuntimeError(f"Không kết nối được: {reason}") from exc


def _call_gemini_generate(
    base_url: str,
    model: str,
    api_key: str,
    prompt: str,
    *,
    system: str = "",
    temperature: float = 0.2,
    max_output_tokens: int | None = None,
    timeout_seconds: float = 20.0,
) -> tuple[str, int]:
    base = normalize_endpoint(base_url)
    generation_config: dict = {"temperature": temperature}
    if max_output_tokens:
        generation_config["maxOutputTokens"] = max_output_tokens
    payload: dict = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": generation_config,
    }
    if system:
        payload["systemInstruction"] = {"parts": [{"text": system}]}
    data = _post_json(
        f"{base}/models/{urllib.parse.quote(model, safe='')}:generateContent",
        payload,
        {"x-goog-api-key": api_key},
        timeout_seconds,
    )
    candidates = data.get("candidates") if isinstance(data, dict) else None
    parts: list[dict] = []
    if isinstance(candidates, list) and candidates:
        parts = ((candidates[0] or {}).get("content") or {}).get("parts") or []
    text = "".join(
        str(part.get("text") or "")
        for part in parts
        if isinstance(part, dict) and not part.get("thought")
    ).strip()
    if not text:
        raise RuntimeError("Phản hồi rỗng.")
    tokens = resolve_token_usage(data.get("usageMetadata"), prompt + "\n" + system, text)
    return text, tokens


def _call_openai_compatible(
    base_url: str,
    model: str,
    api_key: str,
    prompt: str,
    *,
    system: str = "",
    temperature: float = 0.2,
    max_output_tokens: int | None = None,
    timeout_seconds: float = 20.0,
) -> tuple[str, int]:
    base = normalize_endpoint(base_url)
    messages: list[dict] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    payload: dict = {"model": model, "temperature": temperature, "messages": messages}
    if max_output_tokens:
        payload["max_tokens"] = max_output_tokens
    data = _post_json(
        f"{base}/chat/completions",
        payload,
        {"Authorization": f"Bearer {api_key}"},
        timeout_seconds,
    )
    choices = data.get("choices") if isinstance(data, dict) else None
    text = ""
    finish_reason = ""
    if isinstance(choices, list) and choices:
        message = (choices[0] or {}).get("message") or {}
        text = str(message.get("content") or "")
        finish_reason = str((choices[0] or {}).get("finish_reason") or "")
    if not text and isinstance(data, dict):
        text = str(data.get("output_text") or "")
    text = text.strip()
    if not text:
        if finish_reason == "length":
            raise RuntimeError(
                "Hết token trước khi trả lời (model reasoning) — tăng giới hạn hoặc dùng model không reasoning."
            )
        raise RuntimeError("Phản hồi rỗng.")
    prompt_text = "\n".join(str(m.get("content") or "") for m in messages)
    tokens = resolve_token_usage(data.get("usage"), prompt_text, text)
    return text, tokens


def test_account_config(input_data: dict) -> dict:
    started = time.monotonic()
    provider = str(input_data.get("provider") or "")
    base_url = str(input_data.get("baseUrl") or "")
    model = str(input_data.get("model") or "")
    api_key = str(input_data.get("apiKey") or "")
    timeout_ms = input_data.get("timeoutMs")
    timeout = max(5000.0, float(timeout_ms or 20000)) / 1000.0
    prompt = "Trả lời đúng một từ: OK"
    try:
        if not api_key:
            raise RuntimeError("Thiếu API key.")
        if not base_url or not normalize_endpoint(base_url):
            raise RuntimeError("Thiếu Base URL.")
        if not model:
            raise RuntimeError("Thiếu model.")
        if is_gemini_provider(provider):
            text, tokens = _call_gemini_generate(
                base_url,
                model,
                api_key,
                prompt,
                temperature=0,
                max_output_tokens=16,
                timeout_seconds=timeout,
            )
        else:
            text, tokens = _call_openai_compatible(
                base_url,
                model,
                api_key,
                prompt,
                temperature=0,
                max_output_tokens=256,
                timeout_seconds=timeout,
            )
        latency_ms = int((time.monotonic() - started) * 1000)
        return {
            "ok": True,
            "latencyMs": latency_ms,
            "message": f"Kết nối OK · {model}",
            "sample": (text[:120] or None) if text else None,
            "tokens": tokens,
        }
    except Exception as exc:  # noqa: BLE001
        latency_ms = int((time.monotonic() - started) * 1000)
        message = "Hết thời gian chờ phản hồi." if isinstance(exc, _ProviderTimeout) else str(exc)
        return {
            "ok": False,
            "latencyMs": latency_ms,
            "message": message[:300],
            "sample": None,
            "tokens": 0,
        }


def test_saved_account(db: Session, account_id: str) -> dict | None:
    row = db.query(AiProviderAccount).filter(AiProviderAccount.id == account_id).first()
    if not row:
        return None
    api_key = decrypt_key(row.api_key_enc)
    result = test_account_config(
        {
            "provider": row.provider,
            "baseUrl": row.base_url,
            "model": row.model,
            "apiKey": api_key,
        }
    )
    row.last_tested_at = utcnow()
    row.last_test_ok = bool(result["ok"])
    row.last_error = None if result["ok"] else result["message"]
    db.commit()
    return result


# ---------------------------------------------------------------------------
# Pool gateway provider (dùng bởi services/ai.py)
# ---------------------------------------------------------------------------


def _call_pool_account(
    account: dict,
    system: str,
    prompt: str,
    temperature: float,
    max_output_tokens: int | None,
    timeout_seconds: float,
) -> tuple[str, int]:
    if is_gemini_provider(account["provider"]):
        return _call_gemini_generate(
            account["baseUrl"],
            account["model"],
            account["apiKey"],
            prompt,
            system=system,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            timeout_seconds=timeout_seconds,
        )
    return _call_openai_compatible(
        account["baseUrl"],
        account["model"],
        account["apiKey"],
        prompt,
        system=system,
        temperature=temperature,
        max_output_tokens=max_output_tokens,
        timeout_seconds=timeout_seconds,
    )


def pool_chat(
    db: Session,
    system: str,
    prompt: str,
    temperature: float,
    max_output_tokens: int | None,
    timeout_seconds: float,
) -> str:
    accounts = pick_pool_accounts(db)
    if not accounts:
        raise RuntimeError("Chưa có API key khả dụng trong kho (hoặc đã hết hạn mức).")
    errors: list[str] = []
    for account in accounts:
        started = time.monotonic()
        try:
            text, tokens = _call_pool_account(
                account,
                system,
                prompt,
                temperature,
                max_output_tokens,
                timeout_seconds,
            )
            record_account_usage(db, account["id"], tokens)
            return text
        except Exception as exc:  # noqa: BLE001
            message = str(exc) or exc.__class__.__name__
            errors.append(f"{account['label']}: {message[:200]}")
            mark_account_error(db, account["id"], message)
            continue
    raise RuntimeError("Tất cả key trong kho đều lỗi. " + " | ".join(errors))

"""AI provider calls for FastAPI, mirroring legacy Gemini → Kira → Ollama fallback."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

from sqlalchemy.orm import Session

from .ai_keys import decrypt_secret
from .settings import DEFAULT_SETTINGS, SECRET_CONTEXTS, get_app_settings

_MASK_MARKERS = ("****", "...", "…")


def _looks_masked(value: str) -> bool:
    return any(marker in value for marker in _MASK_MARKERS)


def _parse_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    values: dict[str, str] = {}
    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        return {}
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


def _env_value(name: str) -> str:
    direct = str(os.environ.get(name) or "").strip()
    if direct:
        return direct
    candidates = [Path.cwd() / ".env", Path(__file__).resolve().parents[3] / ".env"]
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


def _settings_or_default(settings: dict | None) -> dict:
    merged = dict(DEFAULT_SETTINGS)
    if isinstance(settings, dict):
        merged.update(settings)
    return merged


def _from_settings(settings: dict, key: str) -> str:
    raw = str(settings.get(key) or "").strip()
    if not raw:
        return ""
    if raw.startswith("enc:"):
        try:
            raw = decrypt_secret(raw, SECRET_CONTEXTS.get(key, key)).strip()
        except Exception:  # noqa: BLE001
            return ""
    if _looks_masked(raw):
        return ""
    return raw


def resolve_gemini_api_key(settings: dict | None = None) -> str:
    merged = _settings_or_default(settings)
    return _from_settings(merged, "gemini_api_key") or _env_value("GEMINI_API_KEY")


def resolve_openai_api_key(settings: dict | None = None) -> str:
    merged = _settings_or_default(settings)
    return (
        _from_settings(merged, "openai_api_key")
        or _env_value("KIRA_API_KEY")
        or _env_value("OPENAI_API_KEY")
    )


def gemini_model() -> str:
    return _env_value("GEMINI_MODEL") or "gemini-2.5-flash"


def gemini_fallback_model() -> str | None:
    primary = gemini_model()
    fallback = _env_value("GEMINI_FALLBACK_MODEL") or "gemini-3.5-flash-lite"
    return fallback if fallback and fallback != primary else None


def kira_base_url() -> str:
    raw = _env_value("KIRA_BASE_URL") or _env_value("OPENAI_BASE_URL") or "https://kiraai.vn/api/v1"
    return raw.rstrip("/")


def kira_model(settings: dict | None = None) -> str:
    merged = _settings_or_default(settings)
    return (
        str(merged.get("openai_model") or "").strip()
        or _env_value("KIRA_MODEL")
        or _env_value("OPENAI_MODEL")
        or "kira-mini-1.0"
    )


def ollama_endpoint(settings: dict | None = None) -> str:
    merged = _settings_or_default(settings)
    raw = (
        str(merged.get("ollama_endpoint") or "").strip()
        or _env_value("OLLAMA_ENDPOINT")
        or "http://localhost:11434"
    )
    return raw.rstrip("/")


def ollama_model(settings: dict | None = None) -> str:
    merged = _settings_or_default(settings)
    return (
        str(merged.get("ollama_model") or "").strip()
        or _env_value("OLLAMA_MODEL")
        or "qwen2.5"
    )


def strip_thinking(text: str) -> str:
    value = re.sub(r"<think>[\s\S]*?</think>", "", str(text or ""), flags=re.IGNORECASE)
    value = re.sub(r"</?untrusted_data>", "", value, flags=re.IGNORECASE)
    return value.strip()


class AIProviderError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def _is_quota_error(error: Exception) -> bool:
    message = str(error).lower()
    if isinstance(error, AIProviderError) and error.status_code == 429:
        return True
    return any(
        marker in message
        for marker in ("resource_exhausted", "quota", "rate limit", "too many requests", "429")
    )


def _post_json(url: str, payload: dict, headers: dict, timeout_seconds: float) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "aistudio-build", **headers},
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
        raise AIProviderError(f"HTTP {exc.code}: {message[:500]}", status_code=exc.code) from exc
    except urllib.error.URLError as exc:
        raise AIProviderError(f"Không kết nối được: {exc.reason}") from exc
    except TimeoutError as exc:
        raise AIProviderError("Hết thời gian chờ phản hồi AI.") from exc


def _gemini_call(model: str, api_key: str, system: str, user_prompt: str, temperature: float, max_output_tokens: int | None, timeout_seconds: float) -> str:
    generation_config: dict = {"temperature": temperature}
    if max_output_tokens:
        generation_config["maxOutputTokens"] = max_output_tokens
    raw_budget = _env_value("GEMINI_THINKING_BUDGET")
    if raw_budget:
        try:
            budget = int(float(raw_budget))
            if budget >= 0:
                generation_config["thinkingConfig"] = {"thinkingBudget": budget}
        except ValueError:
            pass
    elif re.search(r"gemini-2\.5-flash", model, re.IGNORECASE) and (max_output_tokens or 0) <= 1600:
        generation_config["thinkingConfig"] = {"thinkingBudget": 0}

    payload: dict = {
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": generation_config,
    }
    if system:
        payload["systemInstruction"] = {"parts": [{"text": system}]}
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    data = _post_json(url, payload, {"x-goog-api-key": api_key}, timeout_seconds)
    candidates = data.get("candidates") if isinstance(data, dict) else None
    if not candidates:
        feedback = data.get("promptFeedback") if isinstance(data, dict) else None
        reason = ""
        if isinstance(feedback, dict):
            reason = str(feedback.get("blockReason") or "")
        raise AIProviderError(f"Gemini không trả về nội dung{(': ' + reason) if reason else ''}.")
    parts = ((candidates[0] or {}).get("content") or {}).get("parts") or []
    text = "".join(str(part.get("text") or "") for part in parts if isinstance(part, dict) and not part.get("thought"))
    return strip_thinking(text)


def _gemini_chat(settings: dict, system: str, prompt: str, temperature: float, max_output_tokens: int | None, timeout_seconds: float) -> str:
    api_key = resolve_gemini_api_key(settings)
    if not api_key:
        raise AIProviderError("GEMINI_API_KEY chưa được cấu hình.")
    model = gemini_model()
    try:
        text = _gemini_call(model, api_key, system, prompt, temperature, max_output_tokens, timeout_seconds)
    except Exception as exc:
        fallback = gemini_fallback_model()
        if not fallback or not _is_quota_error(exc):
            raise
        text = _gemini_call(fallback, api_key, system, prompt, temperature, max_output_tokens, timeout_seconds)
    if not text:
        raise AIProviderError("Gemini trả về nội dung rỗng.")
    return text


def _kira_chat(settings: dict, system: str, prompt: str, temperature: float, max_output_tokens: int | None, timeout_seconds: float) -> str:
    api_key = resolve_openai_api_key(settings)
    if not api_key:
        raise AIProviderError("KIRA_API_KEY / OPENAI_API_KEY chưa được cấu hình.")
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    payload = {
        "model": kira_model(settings),
        "temperature": temperature,
        "messages": messages,
    }
    if max_output_tokens:
        payload["max_tokens"] = max_output_tokens
    data = _post_json(
        f"{kira_base_url()}/chat/completions",
        payload,
        {"Authorization": f"Bearer {api_key}"},
        timeout_seconds,
    )
    choices = data.get("choices") if isinstance(data, dict) else None
    text = ""
    if isinstance(choices, list) and choices:
        message = (choices[0] or {}).get("message") or {}
        text = str(message.get("content") or "")
    if not text and isinstance(data, dict):
        text = str(data.get("output_text") or "")
    text = strip_thinking(text)
    if not text:
        raise AIProviderError("Kira trả về nội dung rỗng.")
    return text


def _ollama_chat(settings: dict, system: str, prompt: str, temperature: float, max_output_tokens: int | None, timeout_seconds: float) -> str:
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    payload = {
        "model": ollama_model(settings),
        "think": False,
        "messages": messages,
        "stream": False,
        "options": {
            "temperature": temperature,
            "num_ctx": 8192,
            "num_predict": max_output_tokens or 700,
        },
    }
    data = _post_json(f"{ollama_endpoint(settings)}/api/chat", payload, {}, timeout_seconds)
    message = (data.get("message") or {}) if isinstance(data, dict) else {}
    text = strip_thinking(str(message.get("content") or (data.get("response") if isinstance(data, dict) else "") or ""))
    if not text:
        raise AIProviderError("Local LLM trả về nội dung rỗng.")
    return text


def provider_order(ai_mode: str | None) -> list[str]:
    mode = str(ai_mode or "auto").strip().lower()
    if mode == "ollama":
        return ["ollama", "pool", "gemini", "openai"]
    if mode == "openai":
        return ["openai", "pool", "gemini", "ollama"]
    if mode == "gemini":
        return ["gemini", "pool", "openai", "ollama"]
    return ["pool", "gemini", "openai", "ollama"]


def generate_text(
    db: Session | None,
    system_instruction: str,
    prompt: str,
    *,
    temperature: float = 0.2,
    max_output_tokens: int | None = None,
    timeout_ms: int | None = None,
    preferred_providers: list[str] | None = None,
) -> str:
    settings = get_app_settings(db) if db is not None else dict(DEFAULT_SETTINGS)
    preferred = preferred_providers or provider_order(settings.get("ai_mode"))
    timeout_override = (timeout_ms / 1000.0) if timeout_ms else None

    errors: list[str] = []
    for provider in preferred:
        try:
            if provider == "pool":
                if db is None:
                    raise RuntimeError("Kho API key cần kết nối cơ sở dữ liệu.")
                from . import ai_keys

                return ai_keys.pool_chat(
                    db,
                    system_instruction,
                    prompt,
                    temperature,
                    max_output_tokens,
                    timeout_override or 45.0,
                )
            if provider == "gemini":
                return _gemini_chat(
                    settings,
                    system_instruction,
                    prompt,
                    temperature,
                    max_output_tokens,
                    timeout_override or 45.0,
                )
            if provider == "openai":
                return _kira_chat(
                    settings,
                    system_instruction,
                    prompt,
                    temperature,
                    max_output_tokens,
                    timeout_override or 45.0,
                )
            if provider == "ollama":
                return _ollama_chat(
                    settings,
                    system_instruction,
                    prompt,
                    temperature,
                    max_output_tokens,
                    timeout_override or 30.0,
                )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{provider}: {str(exc)[:200]}")
            continue
    raise RuntimeError("Không có nhà cung cấp AI khả dụng (" + "; ".join(errors) + ")")


def get_ai_provider_status(settings: dict | None = None) -> list[dict]:
    merged = _settings_or_default(settings)
    gemini_key = resolve_gemini_api_key(merged)
    openai_key = resolve_openai_api_key(merged)
    return [
        {
            "provider": "gemini",
            "id": "gemini",
            "ok": bool(gemini_key),
            "model": gemini_model(),
            "message": "Đã cấu hình Gemini." if gemini_key else "Chưa cấu hình GEMINI_API_KEY.",
        },
        {
            "provider": "openai",
            "id": "kira",
            "ok": bool(openai_key),
            "model": kira_model(merged),
            "endpoint": kira_base_url(),
            "message": "Đã cấu hình Kira/OpenAI." if openai_key else "Chưa cấu hình KIRA_API_KEY / OPENAI_API_KEY.",
        },
        {
            "provider": "ollama",
            "id": "local",
            "ok": True,
            "model": ollama_model(merged),
            "endpoint": ollama_endpoint(merged),
            "message": "Dùng Ollama local khi các provider trước không khả dụng.",
        },
    ]


def get_ai_runtime_summary(db: Session | None = None, settings: dict | None = None) -> dict:
    merged = _settings_or_default(settings)
    providers = get_ai_provider_status(merged)
    pool = {"total": 0, "enabled": 0, "available": 0, "exhausted": 0}
    if db is not None:
        try:
            from . import ai_keys

            pool = ai_keys.get_pool_summary(db)
        except Exception:  # noqa: BLE001
            pool = {"total": 0, "enabled": 0, "available": 0, "exhausted": 0}
    gemini = next((item for item in providers if item.get("provider") == "gemini"), {})
    kira = next((item for item in providers if item.get("provider") == "openai"), {})
    label = ""
    if int(pool.get("available") or 0) > 0:
        label = f"Kho API Key AI ({pool['available']} key khả dụng)"
    elif gemini.get("ok"):
        label = f"Gemini ({gemini.get('model')})"
    elif kira.get("ok"):
        label = f"Kira ({kira.get('model')})"
    elif str(merged.get("ai_mode") or "").strip().lower() == "ollama":
        label = f"Ollama local ({ollama_model(merged)})"
    return {
        "aiStatus": "Working" if label else "Offline",
        "aiStatusLabel": label or "Chưa cấu hình AI",
        "pool": pool,
        "providers": providers,
    }

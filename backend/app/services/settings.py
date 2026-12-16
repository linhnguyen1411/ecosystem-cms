import logging

from sqlalchemy.orm import Session

from ..models import AppSetting, utcnow
from .ai_keys import decrypt_secret, encrypt_secret

logger = logging.getLogger(__name__)

APPROVAL_ROLE_KEYS = ("super_admin", "team_lead", "member", "pending_member", "independent")
AGENT_TIERS = ("legendary", "diamond", "gold", "silver", "bronze", "normal")
DEFAULT_APPROVAL_POLICY = {
    "require_roles": ["member", "pending_member", "independent"],
    "exempt_tiers": [],
}

DEFAULT_SETTINGS = {
    "site_name": "House & Life",
    "site_url": "",
    "site_domain": "",
    "hotline": "0947 92 43 43",
    "hotline_display": "0947 92 43 43",
    "project_display_order": [],
    "market_zones": [],
    "listing_expiry_days": 30,
    "dedupe_enabled": True,
    "dedupe_warn_on_create": True,
    "dedupe_confident_threshold": 85,
    "dedupe_suspected_threshold": 55,
    "dedupe_lead_attribution": "both",
    "require_sale_approval": True,
    "require_phone_verified_to_publish": True,
    "phone_otp_ttl_minutes": 10,
    "phone_otp_resend_seconds": 60,
    "phone_otp_max_attempts": 5,
    "approval_policy": DEFAULT_APPROVAL_POLICY,
    "ai_mode": "auto",
    "ollama_endpoint": "http://localhost:11434",
    "ollama_model": "qwen3:8b",
    "openai_model": "gpt-5-mini",
    "agent_tone": "sang trọng và chuyên nghiệp",
    "finding_ai_gate_enabled": True,
    "telegram_enabled": False,
    "telegram_bot_token": "",
    "telegram_chat_id": "",
    "telegram_min_score": 70,
    "telegram_only_with_phone": True,
    "telegram_include_phone": True,
    "telegram_include_budget": True,
    "telegram_include_location": True,
    "telegram_include_link": True,
    "agent_sync_enabled": False,
    "agent_sync_vps_url": "",
    "agent_sync_key_id": "",
    "agent_sync_secret": "",
    "agent_sync_company_id": "comp-da-nang",
    "agent_sync_worker_id": "local-worker-1",
    "agent_sync_batch_size": 20,
    "agent_sync_timeout_ms": 15000,
    "gemini_api_key": "",
    "openai_api_key": "",
}

SECRET_FIELDS = (
    "telegram_bot_token",
    "agent_sync_secret",
    "gemini_api_key",
    "openai_api_key",
)

# Contexts must match legacy Node server/security/settingsCrypto.ts usage so
# existing enc:k1:... rows in production decrypt correctly.
SECRET_CONTEXTS = {
    "gemini_api_key": "gemini",
    "openai_api_key": "openai",
    "telegram_bot_token": "telegram",
    "agent_sync_secret": "agent_sync",
}

_MASK_MARKERS = ("••••", "…", "****")


def _decrypt_settings_secrets(data: dict) -> dict:
    result = dict(data)
    for key, context in SECRET_CONTEXTS.items():
        value = result.get(key)
        if not isinstance(value, str) or not value.strip().startswith("enc:"):
            continue
        try:
            result[key] = decrypt_secret(value, context)
        except Exception:  # noqa: BLE001
            logger.warning(
                "Không giải mã được cấu hình bí mật %s (thiếu hoặc sai TOKEN_ENCRYPTION_KEY).",
                key,
            )
            result[key] = ""
    return result


def _is_masked_secret(value) -> bool:
    return isinstance(value, str) and any(marker in value for marker in _MASK_MARKERS)


def get_app_settings(db: Session) -> dict:
    row = db.query(AppSetting).filter(AppSetting.key == "app").first()
    merged = dict(DEFAULT_SETTINGS)
    if row and isinstance(row.data, dict):
        merged.update(row.data)
    return _decrypt_settings_secrets(merged)


def get_approval_policy(settings: dict | None = None) -> dict:
    raw = settings.get("approval_policy") if isinstance(settings, dict) else None
    policy = raw if isinstance(raw, dict) else {}
    require_roles = policy.get("require_roles")
    exempt_tiers = policy.get("exempt_tiers")
    return {
        "require_roles": [
            role for role in APPROVAL_ROLE_KEYS if isinstance(require_roles, list) and role in require_roles
        ]
        if isinstance(require_roles, list)
        else list(DEFAULT_APPROVAL_POLICY["require_roles"]),
        "exempt_tiers": [
            tier for tier in AGENT_TIERS if isinstance(exempt_tiers, list) and tier in exempt_tiers
        ]
        if isinstance(exempt_tiers, list)
        else list(DEFAULT_APPROVAL_POLICY["exempt_tiers"]),
    }


def listing_requires_approval(settings: dict, role_key: str | None, agent_tier: str | None) -> bool:
    policy = get_approval_policy(settings)
    if role_key not in policy["require_roles"]:
        return False
    normalized_tier = str(agent_tier or "normal").strip().lower()
    return normalized_tier not in policy["exempt_tiers"]


def mask_settings(settings: dict) -> dict:
    masked = dict(settings)
    for key in SECRET_FIELDS:
        value = masked.get(key)
        if value:
            text = str(value)
            masked[key] = f"••••{text[-4:]}" if len(text) > 4 else "••••"
    return masked


def save_app_settings(db: Session, updates: dict, actor_id: str | None = None) -> dict:
    row = db.query(AppSetting).filter(AppSetting.key == "app").first()
    stored = dict(DEFAULT_SETTINGS)
    if row and isinstance(row.data, dict):
        stored.update(row.data)
    for key, value in updates.items():
        if key in SECRET_FIELDS:
            # Mirror legacy updateSettings: never wipe or overwrite a secret
            # with an empty or masked placeholder from the form.
            if value is None or (isinstance(value, str) and (not value.strip() or _is_masked_secret(value))):
                continue
        stored[key] = value
    for key, context in SECRET_CONTEXTS.items():
        value = stored.get(key)
        if isinstance(value, str) and value.strip() and not value.strip().startswith("enc:"):
            stored[key] = encrypt_secret(value.strip(), context)
    if row:
        row.data = stored
        row.updated_at = utcnow()
    else:
        db.add(AppSetting(key="app", data=stored, updated_at=utcnow()))
    db.commit()
    return _decrypt_settings_secrets(stored)

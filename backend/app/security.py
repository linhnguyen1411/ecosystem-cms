import base64
import hashlib
import hmac
import json
import secrets
import time
import uuid

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from .config import get_settings

ARGON2_HASHER = PasswordHasher(
    memory_cost=65536,
    time_cost=3,
    parallelism=1,
    type=Type.ID,
)

COMMON_PASSWORDS = {
    "1234567890",
    "123456789",
    "12345678",
    "password123",
    "password1234",
    "admin12345",
    "admin123456",
    "bdsdanang123",
    "iloveyou123",
    "qwertyuiop",
    "welcome1234",
    "pass1234567",
    "sunshine123",
    "danang12345",
    "danangcity123",
    "superadmin1",
    "administrator",
    "letmein1234",
    "football123",
    "monkey12345",
    "dragon12345",
    "master12345",
}


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def _auth_secret() -> str:
    return get_settings().auth_secret


def sign_token(payload: dict) -> str:
    body = _b64url_encode(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    signature = hmac.new(_auth_secret().encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    return f"{body}.{_b64url_encode(signature)}"


def build_token_for_user(user) -> str:
    iat = int(time.time() * 1000)
    payload = {
        "sub": user.id,
        "role": user.role,
        "company_id": user.company_id,
        "token_version": user.token_version or 1,
        "jti": str(uuid.uuid4()),
        "iat": iat,
        "exp": iat + 1000 * 60 * 60,
    }
    return sign_token(payload)


def verify_token(token: str | None) -> dict | None:
    if not token or "." not in token:
        return None
    parts = token.split(".")
    if len(parts) != 2:
        return None
    body, signature = parts
    expected = _b64url_encode(
        hmac.new(_auth_secret().encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    )
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        decoded = json.loads(_b64url_decode(body).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    exp = decoded.get("exp")
    if not isinstance(exp, (int, float)) or exp < time.time() * 1000:
        return None
    return decoded


def validate_password_policy(password: str, email: str | None = None) -> tuple[bool, str | None]:
    if not password or not isinstance(password, str):
        return False, "Mật khẩu không được để trống."
    if len(password) < 10:
        return False, "Mật khẩu phải có độ dài tối thiểu 10 ký tự."
    normalized = password.lower().strip()
    if normalized in COMMON_PASSWORDS:
        return False, "Mật khẩu quá đơn giản, vui lòng chọn mật khẩu phức tạp hơn."
    if email and isinstance(email, str):
        clean_email = email.lower().strip()
        local_part, _, domain_part = clean_email.partition("@")
        domain_prefix = domain_part.split(".")[0] if domain_part else ""
        if (
            normalized == clean_email
            or (local_part and len(local_part) >= 3 and local_part in normalized)
            or (domain_prefix and len(domain_prefix) >= 3 and domain_prefix in normalized)
        ):
            return False, "Mật khẩu không được chứa thông tin từ địa chỉ email của bạn."
    return True, None


def hash_password(plain_text: str) -> str:
    return ARGON2_HASHER.hash(plain_text)


def verify_password(plain_text: str, stored_hash: str) -> bool:
    if not plain_text or not stored_hash:
        return False
    if stored_hash.startswith("$argon2"):
        try:
            return ARGON2_HASHER.verify(stored_hash, plain_text)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False
    parts = stored_hash.split("$")
    if len(parts) == 6 and parts[0] == "scrypt":
        try:
            n = int(parts[1])
            r = int(parts[2])
            p = int(parts[3])
            salt = base64.b64decode(parts[4])
            expected = base64.b64decode(parts[5])
            derived = hashlib.scrypt(
                plain_text.encode("utf-8"),
                salt=salt,
                n=n,
                r=r,
                p=p,
                dklen=len(expected),
                maxmem=64 * 1024 * 1024,
            )
            return hmac.compare_digest(derived, expected)
        except (ValueError, TypeError):
            return False
    return False


def verify_plaintext_legacy(plain_text: str, legacy_password: str) -> bool:
    if not plain_text or not legacy_password:
        return False
    return hmac.compare_digest(plain_text.encode("utf-8"), legacy_password.encode("utf-8"))


def needs_rehash(stored_hash: str | None) -> bool:
    if not stored_hash or not stored_hash.startswith("$argon2id$"):
        return True
    return ARGON2_HASHER.check_needs_rehash(stored_hash)


def random_token(num_bytes: int = 24) -> str:
    return secrets.token_hex(num_bytes)

import base64
import hashlib
import hmac
import json
import time

from app.security import (
    build_token_for_user,
    hash_password,
    needs_rehash,
    sign_token,
    validate_password_policy,
    verify_password,
    verify_plaintext_legacy,
    verify_token,
)
from app.services.common import normalize_phone, slugify_value
from app.services.rbac import DEFAULT_ROLE_PERMISSIONS_MATRIX, DISTINCT_PERMISSION_KEYS


def test_token_roundtrip_and_tamper():
    payload = {
        "sub": "usr-1",
        "role": "super_admin",
        "company_id": "comp-1",
        "token_version": 1,
        "jti": "jti-1",
        "iat": int(time.time() * 1000),
        "exp": int(time.time() * 1000) + 60_000,
    }
    token = sign_token(payload)
    decoded = verify_token(token)
    assert decoded is not None
    assert decoded["sub"] == "usr-1"

    body, sig = token.split(".")
    assert verify_token(f"{body}.{sig[:-2]}xx") is None
    assert verify_token("not-a-token") is None


def test_token_rejects_expired():
    now = int(time.time() * 1000)
    token = sign_token({"sub": "usr-1", "iat": now - 10_000, "exp": now - 1})
    assert verify_token(token) is None


def test_token_matches_legacy_node_format():
    class FakeUser:
        id = "usr-legacy"
        role = "member"
        company_id = "comp-1"
        token_version = 2

    token = build_token_for_user(FakeUser())
    body, signature = token.split(".")
    expected_sig = base64.urlsafe_b64encode(
        hmac.new(b"test-auth-secret-for-pytest", body.encode("ascii"), hashlib.sha256).digest()
    ).rstrip(b"=").decode("ascii")
    assert signature == expected_sig
    payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    assert payload["sub"] == "usr-legacy"
    assert payload["token_version"] == 2
    assert payload["exp"] - payload["iat"] == 3_600_000


def test_argon2_hash_verify_and_rehash_flag():
    hashed = hash_password("StrongPass123!")
    assert hashed.startswith("$argon2id$")
    assert verify_password("StrongPass123!", hashed)
    assert not verify_password("WrongPass123!", hashed)
    assert needs_rehash(hashed) is False


def test_legacy_scrypt_verify():
    salt = b"0123456789abcdef"
    derived = hashlib.scrypt(b"ScryptPass123!", salt=salt, n=16384, r=8, p=1, dklen=64)
    stored = "scrypt$16384$8$1${}${}".format(
        base64.b64encode(salt).decode(), base64.b64encode(derived).decode()
    )
    assert verify_password("ScryptPass123!", stored)
    assert not verify_password("wrong", stored)
    assert needs_rehash(stored) is True


def test_plaintext_legacy_and_policy():
    assert verify_plaintext_legacy("abc123", "abc123")
    assert not verify_plaintext_legacy("abc124", "abc123")
    assert validate_password_policy("short")[0] is False
    assert validate_password_policy("password123")[0] is False
    assert validate_password_policy("myemail12345", "myemail12345@example.com")[0] is False
    assert validate_password_policy("StrongPass123!", "user@example.com")[0] is True


def test_slugify_and_normalize_phone():
    assert slugify_value("Đất nền Nam Hòa Xuân Đà Nẵng") == "dat-nen-nam-hoa-xuan-da-nang"
    assert normalize_phone("+84 912 345 678") == "0912345678"
    assert normalize_phone("0912345678") == "0912345678"
    assert normalize_phone("") is None


def test_rbac_default_matrix_complete():
    keys = {row["permission_key"] for row in DEFAULT_ROLE_PERMISSIONS_MATRIX}
    assert keys == set(DISTINCT_PERMISSION_KEYS)
    platform_admin = [r for r in DEFAULT_ROLE_PERMISSIONS_MATRIX if r["permission_key"] == "platform.admin"]
    assert {r["role_key"]: r["scope"] for r in platform_admin} == {
        "super_admin": "all",
        "team_lead": "none",
        "member": "none",
        "pending_member": "none",
        "independent": "none",
    }

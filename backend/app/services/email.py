"""Transactional email helpers (Resend / Brevo), mirroring server/leadEmailService.ts."""

from __future__ import annotations

import json
import logging
import os
import re
import urllib.error
import urllib.request

from .site_config import get_brand_name, get_site_domain

logger = logging.getLogger(__name__)


def _send_email(to: str, subject: str, html: str) -> None:
    resend_key = (os.environ.get("RESEND_API_KEY") or "").strip()
    brevo_key = (os.environ.get("BREVO_API_KEY") or "").strip()
    sender = os.environ.get("EMAIL_FROM") or f"{get_brand_name()} <contact@{get_site_domain()}>"

    if resend_key:
        payload = json.dumps({"from": sender, "to": [to], "subject": subject, "html": html}).encode(
            "utf-8"
        )
        request = urllib.request.Request(
            "https://api.resend.com/emails",
            data=payload,
            headers={
                "Authorization": f"Bearer {resend_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                if response.status >= 400:
                    raise RuntimeError(f"Resend error: {response.read().decode('utf-8', 'ignore')}")
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "ignore")
            raise RuntimeError(f"Resend error: {body}") from exc
        return

    if brevo_key:
        match = re.search(r"<(.+)>", sender)
        sender_email = match.group(1) if match else f"contact@{get_site_domain()}"
        payload = json.dumps(
            {
                "sender": {"name": get_brand_name(), "email": sender_email},
                "to": [{"email": to}],
                "subject": subject,
                "htmlContent": html,
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            "https://api.brevo.com/v3/smtp/email",
            data=payload,
            headers={"api-key": brevo_key, "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                if response.status >= 400:
                    raise RuntimeError(f"Brevo error: {response.read().decode('utf-8', 'ignore')}")
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "ignore")
            raise RuntimeError(f"Brevo error: {body}") from exc
        return

    logger.info("[LeadEmail] No provider configured. Would send to %s: %s", to, subject)


def send_password_reset_email(email: str, name: str, reset_url: str) -> None:
    safe_name = name or "bạn"
    _send_email(
        email,
        "Đặt lại mật khẩu — House & Life",
        f"""
    <p>Xin chào <strong>{safe_name}</strong>,</p>
    <p>Chúng tôi nhận được yêu cầu đặt lại mật khẩu cho tài khoản House & Life của bạn.</p>
    <p><a href="{reset_url}">Đặt lại mật khẩu</a></p>
    <p>Liên kết có hiệu lực 30 phút. Nếu bạn không thực hiện yêu cầu này, hãy bỏ qua email.</p>
    """,
    )

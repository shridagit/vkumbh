"""Send WhatsApp messages via Twilio or Meta Cloud API (optional env configuration)."""

from __future__ import annotations

import logging
import os
from typing import Literal

import httpx

logger = logging.getLogger(__name__)

DeliveryStatus = Literal[
    "sent_twilio",
    "sent_meta",
    "failed_twilio",
    "failed_meta",
    "skipped_no_provider",
]


def build_confirmation_text(full_name: str, reference_id: str) -> str:
    return (
        f"Namaste {full_name}, your volunteer registration is confirmed. "
        f"Reference ID: {reference_id}. Please keep this message for onboarding verification."
    )


def send_whatsapp_confirmation(
    phone_10_digits: str,
    body: str,
) -> tuple[DeliveryStatus, str | None]:
    """
    Try Twilio first (if env vars set), then Meta Cloud API.
    Returns (status, detail) where detail is Twilio SID / Meta message id, or error text on failure.
    """
    twilio = _try_twilio(phone_10_digits, body)
    if twilio is not None:
        return twilio

    meta = _try_meta(phone_10_digits, body)
    if meta is not None:
        return meta

    return ("skipped_no_provider", None)


def _try_twilio(phone_10_digits: str, body: str) -> tuple[DeliveryStatus, str | None] | None:
    account_sid = os.environ.get("TWILIO_ACCOUNT_SID")
    auth_token = os.environ.get("TWILIO_AUTH_TOKEN")
    from_number = os.environ.get("TWILIO_WHATSAPP_FROM")

    if not account_sid or not auth_token or not from_number:
        return None

    to_wa = f"whatsapp:+91{phone_10_digits}"
    url = f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json"

    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.post(
                url,
                auth=(account_sid, auth_token),
                data={"From": from_number, "To": to_wa, "Body": body},
            )
    except httpx.HTTPError as exc:
        logger.exception("Twilio WhatsApp request failed: %s", exc)
        err = str(exc)[:500]
        return ("failed_twilio", err)

    if response.status_code in (200, 201):
        try:
            sid = response.json().get("sid")
        except Exception:
            sid = None
        return ("sent_twilio", sid)

    snippet = response.text[:800]
    logger.warning("Twilio WhatsApp error %s: %s", response.status_code, snippet)
    return ("failed_twilio", snippet)


def _try_meta(phone_10_digits: str, body: str) -> tuple[DeliveryStatus, str | None] | None:
    token = os.environ.get("META_WHATSAPP_TOKEN")
    phone_number_id = os.environ.get("META_WHATSAPP_PHONE_NUMBER_ID")

    if not token or not phone_number_id:
        return None

    url = f"https://graph.facebook.com/v21.0/{phone_number_id}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "to": f"91{phone_10_digits}",
        "type": "text",
        "text": {"preview_url": False, "body": body},
    }
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.post(url, headers=headers, json=payload)
    except httpx.HTTPError as exc:
        logger.exception("Meta WhatsApp request failed: %s", exc)
        err = str(exc)[:500]
        return ("failed_meta", err)

    if response.is_success:
        try:
            data = response.json()
            mids = data.get("messages", [])
            mid = mids[0].get("id") if mids else None
        except Exception:
            mid = None
        return ("sent_meta", mid)

    snippet = response.text[:800]
    logger.warning("Meta WhatsApp error %s: %s", response.status_code, snippet)
    return ("failed_meta", snippet)

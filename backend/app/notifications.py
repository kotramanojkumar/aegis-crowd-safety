"""Notification adapters (SMTP Email, Telegram Bot API, Twilio SMS/WhatsApp, Outbound Webhook)."""
from __future__ import annotations

import json
import logging
import os
import smtplib
import urllib.parse
import urllib.request
from email.message import EmailMessage

logger = logging.getLogger("crowdsafety.notifications")


def send_email(to_email: str, subject: str, body: str) -> dict:
    host = os.getenv("CS_SMTP_HOST", "")
    port = int(os.getenv("CS_SMTP_PORT", "587"))
    user = os.getenv("CS_SMTP_USER", "")
    password = os.getenv("CS_SMTP_PASSWORD", "")
    sender = os.getenv("CS_SMTP_FROM", user or "noreply@crowdsafety.local")
    if not host or not to_email:
        logger.info("[dry_run][email] to=%s subject=%s", to_email, subject)
        return {"channel": "email", "status": "dry_run"}
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(host, port, timeout=5) as smtp:
            smtp.starttls()
            if user and password:
                smtp.login(user, password)
            smtp.send_message(msg)
        return {"channel": "email", "status": "sent"}
    except Exception as exc:
        logger.warning("Email send failed: %s", exc)
        return {"channel": "email", "status": "failed", "error": str(exc)}


def send_telegram(chat_id: str, text: str) -> dict:
    bot_token = os.getenv("CS_TELEGRAM_BOT_TOKEN", "")
    if not bot_token or not chat_id:
        logger.info("[dry_run][telegram] chat_id=%s", chat_id)
        return {"channel": "telegram", "status": "dry_run"}
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    data = json.dumps({"chat_id": chat_id, "text": text}).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return {"channel": "telegram", "status": "sent" if resp.status == 200 else "failed"}
    except Exception as exc:
        logger.warning("Telegram send failed: %s", exc)
        return {"channel": "telegram", "status": "failed", "error": str(exc)}


def send_twilio_sms(to_phone: str, text: str) -> dict:
    sid = os.getenv("CS_TWILIO_SID", "")
    token = os.getenv("CS_TWILIO_TOKEN", "")
    from_phone = os.getenv("CS_TWILIO_FROM", "")
    if not (sid and token and from_phone and to_phone):
        logger.info("[dry_run][sms] to=%s", to_phone)
        return {"channel": "sms", "status": "dry_run"}
    url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
    data = urllib.parse.urlencode({"To": to_phone, "From": from_phone, "Body": text}).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    import base64

    auth = base64.b64encode(f"{sid}:{token}".encode()).decode()
    req.add_header("Authorization", f"Basic {auth}")
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return {"channel": "sms", "status": "sent" if resp.status in (200, 201) else "failed"}
    except Exception as exc:
        logger.warning("Twilio SMS failed: %s", exc)
        return {"channel": "sms", "status": "failed", "error": str(exc)}


def dispatch_to_responder(
    *,
    name: str,
    email: str,
    phone: str,
    telegram_chat_id: str,
    subject: str,
    message: str,
) -> list[dict]:
    results = []
    if email:
        results.append(send_email(email, subject, message))
    if telegram_chat_id:
        results.append(send_telegram(telegram_chat_id, message))
    if phone:
        results.append(send_twilio_sms(phone, message))
    return results

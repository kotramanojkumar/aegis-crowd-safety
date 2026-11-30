"""Honest Web Push and Telegram Bot notification dispatcher."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

NotificationChannel = Literal["web_push", "telegram"]
NotificationDeliveryStatus = Literal["sent", "failed", "unconfigured"]


class NotificationResult(BaseModel):
    """Result of attempting to deliver an incident notification to a responder."""

    model_config = ConfigDict(extra="forbid")

    responder_id: str
    channel: NotificationChannel
    delivery_status: NotificationDeliveryStatus
    detail: str


class NotificationTarget(BaseModel):
    """Optional channel-specific delivery target metadata for a responder."""

    model_config = ConfigDict(extra="forbid")

    responder_id: str
    subscription_info: dict[str, Any] | None = None
    telegram_chat_id: str | None = None


class NotificationState(BaseModel):
    """Recorded notification attempt state for an incident."""

    model_config = ConfigDict(extra="forbid")

    incident_id: str
    notified_at: datetime
    target_responder_ids: list[str]
    results: list[NotificationResult] = Field(default_factory=list)


def build_telegram_callback_data(action: str, incident_id: str, responder_id: str) -> str:
    """Build Telegram inline_keyboard callback_data strictly <= 64 UTF-8 bytes."""
    raw = f"{action}:{incident_id}:{responder_id}"
    encoded = raw.encode("utf-8")
    if len(encoded) <= 64:
        return raw
    # Compact using fixed-length prefixes so callback_data stays within Telegram's 64-byte cap.
    compact = f"{action[:8]}:{incident_id[:24]}:{responder_id[:24]}"
    return compact.encode("utf-8")[:64].decode("utf-8", errors="ignore")


class NotificationDispatcher:
    """Dispatches incident notifications via Web Push or Telegram without fabricating delivery."""

    def __init__(
        self,
        *,
        vapid_private_key: str | None = None,
        vapid_claims_sub: str | None = None,
        telegram_bot_token: str | None = None,
        timeout_sec: float = 5.0,
    ) -> None:
        self.vapid_private_key = (
            vapid_private_key
            if vapid_private_key is not None
            else os.getenv("AEGIS_VAPID_PRIVATE_KEY", "")
        )
        self.vapid_claims_sub = (
            vapid_claims_sub
            if vapid_claims_sub is not None
            else os.getenv("AEGIS_VAPID_CLAIMS_SUB", "")
        )
        self.telegram_bot_token = (
            telegram_bot_token
            if telegram_bot_token is not None
            else os.getenv("AEGIS_TELEGRAM_BOT_TOKEN", "")
        )
        self.timeout_sec = timeout_sec

    def send_web_push(
        self,
        *,
        responder_id: str,
        subscription_info: dict[str, Any] | None,
        payload: dict[str, Any],
    ) -> NotificationResult:
        """Attempt Web Push delivery; return 'unconfigured' or 'failed' if unable to send."""
        if not self.vapid_private_key or not self.vapid_claims_sub or not subscription_info:
            return NotificationResult(
                responder_id=responder_id,
                channel="web_push",
                delivery_status="unconfigured",
                detail="VAPID keys or responder Web Push subscription not configured.",
            )

        try:
            import pywebpush  # type: ignore[import-not-found]
        except ImportError:
            return NotificationResult(
                responder_id=responder_id,
                channel="web_push",
                delivery_status="unconfigured",
                detail="pywebpush dependency is not installed.",
            )

        try:
            pywebpush.webpush(
                subscription_info=subscription_info,
                data=json.dumps(payload),
                vapid_private_key=self.vapid_private_key,
                vapid_claims={"sub": self.vapid_claims_sub},
            )
            return NotificationResult(
                responder_id=responder_id,
                channel="web_push",
                delivery_status="sent",
                detail="Web Push notification delivered.",
            )
        except Exception as exc:
            return NotificationResult(
                responder_id=responder_id,
                channel="web_push",
                delivery_status="failed",
                detail=f"Web Push delivery failed: {exc}",
            )

    def send_telegram(
        self,
        *,
        responder_id: str,
        chat_id: str | None,
        incident_id: str,
        text: str,
    ) -> NotificationResult:
        """Attempt Telegram Bot sendMessage with inline_keyboard (callback_data <= 64 bytes)."""
        if not self.telegram_bot_token or not chat_id:
            return NotificationResult(
                responder_id=responder_id,
                channel="telegram",
                delivery_status="unconfigured",
                detail="AEGIS_TELEGRAM_BOT_TOKEN or responder chat_id not configured.",
            )

        reply_markup = {
            "inline_keyboard": [
                [
                    {
                        "text": "Acknowledge",
                        "callback_data": build_telegram_callback_data(
                            "ack", incident_id, responder_id
                        ),
                    },
                    {
                        "text": "Decline",
                        "callback_data": build_telegram_callback_data(
                            "dec", incident_id, responder_id
                        ),
                    },
                ]
            ]
        }
        body = json.dumps(
            {
                "chat_id": chat_id,
                "text": text,
                "reply_markup": reply_markup,
            }
        ).encode("utf-8")

        url = f"https://api.telegram.org/bot{self.telegram_bot_token}/sendMessage"
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                raw = resp.read().decode("utf-8")
                parsed = json.loads(raw)
                if getattr(resp, "status", 200) == 200 and parsed.get("ok") is True:
                    return NotificationResult(
                        responder_id=responder_id,
                        channel="telegram",
                        delivery_status="sent",
                        detail="Telegram notification delivered.",
                    )
                return NotificationResult(
                    responder_id=responder_id,
                    channel="telegram",
                    delivery_status="failed",
                    detail=f"Telegram API error: {parsed.get('description', 'unknown error')}",
                )
        except (
            urllib.error.URLError,
            TimeoutError,
            OSError,
            ValueError,
            json.JSONDecodeError,
        ) as exc:
            return NotificationResult(
                responder_id=responder_id,
                channel="telegram",
                delivery_status="failed",
                detail=f"Telegram delivery failed: {exc}",
            )

    def notify_responder(
        self,
        *,
        target: NotificationTarget,
        incident_id: str,
        title: str,
        severity: str,
        zone_id: str,
    ) -> list[NotificationResult]:
        """Attempt configured notification channels for a responder."""
        payload = {
            "incident_id": incident_id,
            "title": title,
            "severity": severity,
            "zone_id": zone_id,
            "ts": datetime.now(timezone.utc).isoformat(),
        }
        text = f"[{severity.upper()}] {title} (zone={zone_id}, incident={incident_id})"

        results: list[NotificationResult] = []
        if target.subscription_info is not None:
            results.append(
                self.send_web_push(
                    responder_id=target.responder_id,
                    subscription_info=target.subscription_info,
                    payload=payload,
                )
            )
        if target.telegram_chat_id is not None:
            results.append(
                self.send_telegram(
                    responder_id=target.responder_id,
                    chat_id=target.telegram_chat_id,
                    incident_id=incident_id,
                    text=text,
                )
            )

        if not results:
            # Neither channel target was provided; report honest unconfigured state.
            results.append(
                self.send_web_push(
                    responder_id=target.responder_id,
                    subscription_info=None,
                    payload=payload,
                )
            )
            results.append(
                self.send_telegram(
                    responder_id=target.responder_id,
                    chat_id=None,
                    incident_id=incident_id,
                    text=text,
                )
            )
        return results

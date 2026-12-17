"""Opt-in, aggregate-only completion notifications."""

from __future__ import annotations

import os
import smtplib
import ssl
import sys
from contextvars import ContextVar
from email.message import EmailMessage

import httpx

from .analysis import metrics

session: ContextVar[Session | None] = ContextVar("integration_session", default=None)
CHANNELS = {"slack": "DELI_SLACK_URL", "teams": "DELI_TEAMS_URL", "email": "DELI_SMTP_HOST"}


def available():
    result = {k: bool(os.getenv(v)) for k, v in CHANNELS.items()}
    result["email"] = result["email"] and bool(
        os.getenv("DELI_SMTP_TO") and os.getenv("DELI_SMTP_FROM")
    )
    return result


def send(channel, summary):
    url = os.environ[CHANNELS[channel]]
    stats = metrics(summary)
    text = (
        "deli · "
        + ("PASS" if summary["passed"] else "FAIL")
        + " · "
        + ", ".join(f"{k}={v}" for k, v in stats.items())
    )
    if channel == "email":
        msg = EmailMessage()
        msg["To"] = os.environ["DELI_SMTP_TO"]
        msg["From"] = os.environ["DELI_SMTP_FROM"]
        msg["Subject"] = "deli · " + ("PASS" if summary["passed"] else "FAIL")
        msg.set_content(text)
        with smtplib.SMTP(url, int(os.getenv("DELI_SMTP_PORT", "587")), timeout=6) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if os.getenv("DELI_SMTP_USER"):
                smtp.login(os.environ["DELI_SMTP_USER"], os.environ["DELI_SMTP_PASSWORD"])
            smtp.send_message(msg)
        return
    payload = {"text": text}
    if channel == "teams":
        card = {
            "type": "AdaptiveCard",
            "version": "1.4",
            "body": [{"type": "TextBlock", "text": text, "wrap": True}],
        }
        payload = {
            "type": "message",
            "attachments": [
                {"contentType": "application/vnd.microsoft.card.adaptive", "content": card}
            ],
        }
    httpx.post(url, json=payload, timeout=6).raise_for_status()


class Session:
    def __init__(self, args):
        self.channels = set(filter(None, (args.notify or "").split(",")))
        if self.channels - {"slack", "teams", "email"}:
            raise ValueError("Use slack,teams,email")
        for channel in self.channels:
            if not available()[channel]:
                raise ValueError(f"Configure {CHANNELS[channel]} and notification settings")
        self.summary = None

    def close(self):
        if self.summary:
            for channel in sorted(self.channels):
                try:
                    send(channel, self.summary)
                    print(f"{channel} · sent", file=sys.stderr)
                except Exception as exc:
                    print(f"{channel} · {type(exc).__name__}", file=sys.stderr)


def enrich(summary):
    from .analysis import findings

    summary["findings"] = findings(summary)
    current = session.get()
    if current:
        current.summary = summary
    return summary

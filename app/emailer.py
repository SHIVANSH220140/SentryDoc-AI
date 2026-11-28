"""Transactional email abstraction. Credentials stay server-side."""
from __future__ import annotations

import html
import json
import smtplib
import ssl
import sys
import urllib.request
from dataclasses import dataclass
from email.message import EmailMessage as MimeMessage


@dataclass
class EmailMessage:
    to: str
    subject: str
    text: str
    html: str


class EmailProvider:
    def send(self, msg: EmailMessage) -> None:  # pragma: no cover - interface
        raise NotImplementedError


class DevProvider(EmailProvider):
    """Development only: keeps messages in memory and prints them to stderr.
    Refused in production by config validation."""

    def __init__(self) -> None:
        self.outbox: list[EmailMessage] = []

    def send(self, msg: EmailMessage) -> None:
        self.outbox.append(msg)
        print(f"[DEV EMAIL] to={msg.to}\n{msg.text}", file=sys.stderr)


class ResendProvider(EmailProvider):
    def __init__(self, api_key: str, sender: str):
        self.api_key, self.sender = api_key, sender

    def send(self, msg: EmailMessage) -> None:
        payload = {"from": self.sender, "to": [msg.to], "subject": msg.subject, "html": msg.html, "text": msg.text}
        req = urllib.request.Request(
            "https://api.resend.com/emails",
            data=json.dumps(payload).encode(),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "User-Agent": "sentrydoc-ai/1.0",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as r:  # noqa: S310 - fixed https URL
            r.read()


class SMTPProvider(EmailProvider):
    def __init__(self, host: str, port: int, user: str, password: str, sender: str):
        self.host, self.port, self.user, self.password, self.sender = host, port, user, password, sender

    def send(self, msg: EmailMessage) -> None:
        m = MimeMessage()
        m["From"], m["To"], m["Subject"] = self.sender, msg.to, msg.subject
        m.set_content(msg.text)
        m.add_alternative(msg.html, subtype="html")
        ctx = ssl.create_default_context()
        if self.port == 465:  # implicit TLS (SMTPS)
            with smtplib.SMTP_SSL(self.host, self.port, timeout=20, context=ctx) as s:
                if self.user:
                    s.login(self.user, self.password)
                s.send_message(m)
            return
        with smtplib.SMTP(self.host, self.port, timeout=20) as s:  # STARTTLS (587)
            s.starttls(context=ctx)
            if self.user:
                s.login(self.user, self.password)
            s.send_message(m)


def build_provider(settings) -> EmailProvider:
    p = settings.email_provider
    if p == "dev":
        return DevProvider()
    if p == "resend":
        return ResendProvider(settings.resend_api_key, settings.email_from)
    if p == "smtp":
        return SMTPProvider(settings.smtp_host, settings.smtp_port, settings.smtp_user, settings.smtp_password, settings.email_from)
    raise RuntimeError(f"Unknown EMAIL_PROVIDER '{p}' (use dev, resend or smtp)")


def otp_message(to: str, code: str, ttl_minutes: int, support_email: str) -> EmailMessage:
    support = support_email or "[SUPPORT EMAIL - set SUPPORT_EMAIL]"
    subject = f"{code} is your SentryDoc AI verification code"
    text = (
        f"SentryDoc AI verification code: {code}\n\n"
        f"This code expires in {ttl_minutes} minutes and can be used once.\n"
        "Never share this code with anyone. SentryDoc AI will never ask you for it.\n"
        "If you did not request it, you can ignore this email.\n\n"
        f"Support: {support}\n"
    )
    c, s = html.escape(code), html.escape(support)
    body = f"""<!doctype html><html lang="en"><body style="margin:0;background:#f6f7f9;font-family:Arial,Helvetica,sans-serif;color:#14181f">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:24px 12px">
<table role="presentation" width="100%" style="max-width:480px;background:#fff;border:1px solid #c9ced8;border-radius:8px">
<tr><td style="padding:24px"><p style="margin:0 0 4px;font-size:18px;font-weight:bold">SentryDoc AI</p>
<p style="margin:0 0 16px">Use this code to sign in:</p>
<p style="margin:0 0 16px;font-size:32px;letter-spacing:6px;font-weight:bold;font-family:monospace">{c}</p>
<p style="margin:0 0 8px">It expires in {ttl_minutes} minutes and works once.</p>
<p style="margin:0 0 8px"><strong>Never share this code.</strong> We will never ask for it. If you did not request it, ignore this email.</p>
<p style="margin:16px 0 0;font-size:13px;color:#4a5260">Support: {s}</p></td></tr></table></td></tr></table></body></html>"""
    return EmailMessage(to=to, subject=subject, text=text, html=body)

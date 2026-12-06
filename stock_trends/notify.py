"""Optional e-mail delivery of alerts.

E-mail is sent only when these environment variables are set:
    ALERT_EMAIL_TO      where alerts go
    SMTP_HOST           e.g. smtp.gmail.com
    SMTP_PORT           default 587 (STARTTLS)
    SMTP_USER           login user (also used as the From address)
    SMTP_PASSWORD       for Gmail, use an App Password
"""
from __future__ import annotations

import logging
import os
import smtplib
from email.message import EmailMessage

log = logging.getLogger(__name__)


def email_enabled() -> bool:
    return bool(os.environ.get("ALERT_EMAIL_TO") and os.environ.get("SMTP_HOST"))


def send_email(subject: str, body: str) -> bool:
    if not email_enabled():
        return False
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = os.environ.get("SMTP_USER") or os.environ["ALERT_EMAIL_TO"]
    msg["To"] = os.environ["ALERT_EMAIL_TO"]
    msg.set_content(body)
    try:
        with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", "587")), timeout=20) as s:
            s.starttls()
            if os.environ.get("SMTP_USER"):
                s.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASSWORD", ""))
            s.send_message(msg)
        return True
    except Exception as e:  # never let e-mail problems break the checker
        log.warning("Could not send alert e-mail: %s", e)
        return False

"""Sends plain-text email through any SMTP provider (Brevo, Resend, Gmail, ...)."""
import os
import re
import smtplib
from email.message import EmailMessage


class EmailNotSent(Exception):
    pass


def send_email(to, subject, body):
    host = os.getenv("SMTP_HOST")
    if not host:
        if os.getenv("FLASK_DEBUG") == "1":
            # Local development without an email account: show only the links, not personal details.
            print("[EMAIL] SMTP not configured. Links in this email:", *re.findall(r"https?://\S+", body))
            return
        raise EmailNotSent("SMTP_HOST is not set in .env")

    message = EmailMessage()
    message["From"] = os.getenv("MAIL_FROM", "")
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    try:
        with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=15) as smtp:
            smtp.starttls()
            smtp.login(os.getenv("SMTP_USER", ""), os.getenv("SMTP_PASSWORD", ""))
            smtp.send_message(message)
    except (smtplib.SMTPException, OSError) as error:
        # Only the error type: SMTP messages can contain the recipient's address, which must not reach logs.
        raise EmailNotSent(type(error).__name__) from error

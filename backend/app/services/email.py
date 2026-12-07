import html
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Literal

import boto3

from ..config import Settings, get_settings

EmailMode = Literal["ses", "smtp", "local"]


class EmailDeliveryError(RuntimeError):
    """Raised when sending an email through an external provider fails."""


@dataclass
class EmailDeliveryResult:
    """Result of delivering an OTP verification email."""

    mode: EmailMode
    dev_code: str | None = None


class EmailService:
    """Sends OTP verification codes via AWS SES, SMTP (e.g. Gmail), or local dev logs."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @property
    def mode(self) -> EmailMode:
        """Return active email delivery backend ('ses', 'smtp', or 'local')."""
        if self.settings.is_ses_configured:
            return "ses"
        if self.settings.is_smtp_configured:
            return "smtp"
        return "local"

    def _ses_client(self):
        kwargs = {
            "region_name": self.settings.aws_region.strip() or "us-east-1",
        }
        if self.settings.has_explicit_aws_keys:
            kwargs["aws_access_key_id"] = self.settings.aws_access_key_id.strip()
            kwargs["aws_secret_access_key"] = self.settings.aws_secret_access_key.strip()
        return boto3.client("ses", **kwargs)

    def _send_via_smtp(
        self,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: str,
    ) -> None:
        """Send a multipart text+HTML message over SMTP or SMTP_SSL with TLS verification."""
        host = self.settings.smtp_host.strip()
        port = self.settings.smtp_port
        username = self.settings.smtp_username.strip()
        password = self.settings.resolved_smtp_password
        ssl_context = ssl.create_default_context()

        try:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = self.settings.resolved_smtp_from_email
            msg["To"] = to_email
            msg.set_content(text_body)
            msg.add_alternative(html_body, subtype="html")

            if port == 465:
                with smtplib.SMTP_SSL(host, port, timeout=15, context=ssl_context) as server:
                    server.login(username, password)
                    server.send_message(msg)
            else:
                with smtplib.SMTP(host, port, timeout=15) as server:
                    server.ehlo()
                    if self.settings.smtp_use_tls:
                        server.starttls(context=ssl_context)
                        server.ehlo()
                    server.login(username, password)
                    server.send_message(msg)
        except (smtplib.SMTPException, OSError, ValueError) as exc:
            raise EmailDeliveryError("Could not deliver verification email via SMTP.") from exc

    def send_otp_code(
        self,
        to_email: str,
        code: str,
        purpose: str,
        baby_name: str = "Baby",
    ) -> EmailDeliveryResult:
        """Deliver a 6-digit OTP verification code via SES, SMTP, or print a dev banner."""
        action_label = "create your parent account" if purpose == "register" else "sign in"
        clean_baby_name = " ".join(baby_name.split()) or "Baby"
        subject = f"{clean_baby_name}'s Wishlist verification code: {code}"

        text_body = (
            f"Use this 6-digit verification code to {action_label} on {clean_baby_name}'s Wishlist:\n\n"
            f"  {code}\n\n"
            "This code expires in 10 minutes. If you did not request it, you can safely ignore this email."
        )

        safe_baby = html.escape(clean_baby_name)
        safe_code = html.escape(code)
        safe_action = html.escape(action_label)
        html_body = (
            "<div style=\"font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; "
            "max-width: 480px; margin: 0 auto; padding: 24px; color: #2d3748;\">"
            f"<h2 style=\"margin-top: 0;\">{safe_baby}'s Wishlist</h2>"
            f"<p>Use this 6-digit verification code to {safe_action}:</p>"
            "<div style=\"font-size: 32px; font-weight: 700; letter-spacing: 8px; "
            "padding: 16px 20px; background: #f7fafc; border-radius: 10px; "
            f"text-align: center; margin: 20px 0;\">{safe_code}</div>"
            "<p style=\"color: #718096; font-size: 14px;\">"
            "This code expires in 10 minutes. If you did not request it, you can safely ignore this email."
            "</p></div>"
        )

        if self.mode == "ses":
            client = self._ses_client()
            client.send_email(
                Source=self.settings.ses_from_email.strip(),
                Destination={"ToAddresses": [to_email]},
                Message={
                    "Subject": {"Data": subject, "Charset": "UTF-8"},
                    "Body": {
                        "Text": {"Data": text_body, "Charset": "UTF-8"},
                        "Html": {"Data": html_body, "Charset": "UTF-8"},
                    },
                },
            )
            return EmailDeliveryResult(mode="ses", dev_code=None)

        if self.mode == "smtp":
            self._send_via_smtp(
                to_email=to_email,
                subject=subject,
                text_body=text_body,
                html_body=html_body,
            )
            return EmailDeliveryResult(mode="smtp", dev_code=None)

        print(
            "\n"
            "==================== [BabyList Dev Email] ====================\n"
            f"To:      {to_email}\n"
            f"Purpose: {purpose}\n"
            f"Code:    {code} (expires in 10 minutes)\n"
            "==============================================================\n",
            flush=True,
        )
        return EmailDeliveryResult(mode="local", dev_code=code)


def get_email_service() -> EmailService:
    """FastAPI dependency returning an EmailService bound to current settings."""
    return EmailService(settings=get_settings())

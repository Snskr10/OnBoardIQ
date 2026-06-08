from datetime import datetime, timezone
from email.message import EmailMessage
import smtplib
from typing import Any, Dict, Optional
from uuid import uuid4

from onboardiq.db.database import get_notification_record, save_notification_record

try:
    from twilio.rest import Client as TwilioClient
except Exception:  # pragma: no cover - optional dependency
    TwilioClient = None  # type: ignore[assignment]


class NotificationService:
    def __init__(
        self,
        *,
        twilio_account_sid: str | None,
        twilio_auth_token: str | None,
        twilio_from_number: str | None,
        smtp_host: str,
        smtp_port: int,
        smtp_username: str,
        smtp_password: str,
        smtp_from_email: str,
        smtp_use_tls: bool,
    ) -> None:
        self._twilio_account_sid = twilio_account_sid
        self._twilio_auth_token = twilio_auth_token
        self._twilio_from_number = twilio_from_number
        self._smtp_host = smtp_host
        self._smtp_port = smtp_port
        self._smtp_username = smtp_username
        self._smtp_password = smtp_password
        self._smtp_from_email = smtp_from_email
        self._smtp_use_tls = smtp_use_tls
        self._templates = _DEFAULT_NOTIFICATION_TEMPLATES

    def send_sms(
        self,
        *,
        case_id: str,
        customer_id: str,
        recipient: str,
        body: str,
    ) -> Dict[str, Any]:
        notification_id = f"NTF-{uuid4().hex[:12].upper()}"
        created_at_utc = datetime.now(timezone.utc).isoformat()
        provider = "mock_sms"
        provider_message_id: Optional[str] = None
        status = "queued"

        if (
            TwilioClient
            and self._twilio_account_sid
            and self._twilio_auth_token
            and self._twilio_from_number
        ):
            client = TwilioClient(self._twilio_account_sid, self._twilio_auth_token)
            msg = client.messages.create(to=recipient, from_=self._twilio_from_number, body=body)
            provider = "twilio_sms"
            provider_message_id = msg.sid
            status = "sent"

        record = {
            "notification_id": notification_id,
            "case_id": case_id,
            "customer_id": customer_id,
            "channel": "sms",
            "recipient": recipient,
            "subject": None,
            "body": body,
            "status": status,
            "provider": provider,
            "provider_message_id": provider_message_id,
            "created_at_utc": created_at_utc,
        }
        save_notification_record(record)
        return record

    def send_email(
        self,
        *,
        case_id: str,
        customer_id: str,
        recipient: str,
        subject: str,
        body: str,
    ) -> Dict[str, Any]:
        notification_id = f"NTF-{uuid4().hex[:12].upper()}"
        created_at_utc = datetime.now(timezone.utc).isoformat()
        provider = "mock_email"
        provider_message_id: Optional[str] = None
        status = "queued"

        if self._smtp_host and self._smtp_from_email:
            message = EmailMessage()
            message["Subject"] = subject
            message["From"] = self._smtp_from_email
            message["To"] = recipient
            message.set_content(body)

            with smtplib.SMTP(self._smtp_host, self._smtp_port, timeout=30) as smtp:
                if self._smtp_use_tls:
                    smtp.starttls()
                if self._smtp_username:
                    smtp.login(self._smtp_username, self._smtp_password)
                smtp.send_message(message)
            provider = "smtp_email"
            status = "sent"

        record = {
            "notification_id": notification_id,
            "case_id": case_id,
            "customer_id": customer_id,
            "channel": "email",
            "recipient": recipient,
            "subject": subject,
            "body": body,
            "status": status,
            "provider": provider,
            "provider_message_id": provider_message_id,
            "created_at_utc": created_at_utc,
        }
        save_notification_record(record)
        return record

    def get_notification(self, notification_id: str) -> Dict[str, Any] | None:
        return get_notification_record(notification_id)

    def list_templates(self) -> Dict[str, Dict[str, list[str]]]:
        result: Dict[str, Dict[str, list[str]]] = {}
        for language, channels in self._templates.items():
            result[language] = {}
            for channel, templates in channels.items():
                result[language][channel] = sorted(list(templates.keys()))
        return result

    def render_template(
        self,
        *,
        channel: str,
        template_key: str,
        language: str,
        template_vars: Dict[str, str],
    ) -> Dict[str, str]:
        lang = (language or "en").strip().lower()
        if lang not in self._templates:
            raise ValueError(f"Unsupported language: {language}")

        channel_templates = self._templates[lang].get(channel)
        if not channel_templates:
            raise ValueError(f"Unsupported channel for templates: {channel}")

        selected = channel_templates.get(template_key)
        if not selected:
            raise ValueError(
                f"Unknown template '{template_key}' for channel '{channel}' and language '{lang}'."
            )

        rendered_subject = _safe_format(selected.get("subject", ""), template_vars).strip() or None
        rendered_body = _safe_format(selected.get("body", ""), template_vars).strip()
        if not rendered_body:
            raise ValueError("Rendered template body is empty.")

        return {
            "subject": rendered_subject or "",
            "body": rendered_body,
            "language": lang,
            "template_key": template_key,
        }


class _SafeFormatDict(dict):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def _safe_format(template: str, values: Dict[str, str]) -> str:
    normalized = {str(k): str(v) for k, v in (values or {}).items()}
    return template.format_map(_SafeFormatDict(normalized))


_DEFAULT_NOTIFICATION_TEMPLATES: Dict[str, Dict[str, Dict[str, Dict[str, str]]]] = {
    "en": {
        "sms": {
            "onboarding_reminder": {
                "body": (
                    "Hi {customer_name}, this is a reminder to complete your {product_type} onboarding. "
                    "{next_step} Need help? Reply to this message."
                )
            },
            "document_missing": {
                "body": (
                    "Hi {customer_name}, we noticed your onboarding is pending because of missing "
                    "document(s): {missing_documents}. Please upload them to continue."
                )
            },
        },
        "email": {
            "onboarding_reminder": {
                "subject": "Reminder: Complete your onboarding",
                "body": (
                    "Hello {customer_name},\n\n"
                    "This is a gentle reminder to complete your {product_type} onboarding.\n"
                    "{next_step}\n\n"
                    "If you need support, please reply to this email.\n\n"
                    "Regards,\nOnBoardIQ Support"
                ),
            },
            "document_missing": {
                "subject": "Action needed: Upload pending documents",
                "body": (
                    "Hello {customer_name},\n\n"
                    "Your onboarding is currently waiting for the following document(s):\n"
                    "{missing_documents}\n\n"
                    "Please upload these documents to continue.\n\n"
                    "Regards,\nOnBoardIQ Support"
                ),
            },
        },
    },
    "hi": {
        "sms": {
            "onboarding_reminder": {
                "body": (
                    "Namaste {customer_name}, aapke {product_type} onboarding ko complete karne ka reminder hai. "
                    "{next_step} Madad chahiye to is message ka reply karein."
                )
            },
            "document_missing": {
                "body": (
                    "Namaste {customer_name}, aapka onboarding abhi pending hai kyunki ye document missing hai: "
                    "{missing_documents}. Kripya upload karke process continue karein."
                )
            },
        },
        "email": {
            "onboarding_reminder": {
                "subject": "Reminder: Apna onboarding complete karein",
                "body": (
                    "Namaste {customer_name},\n\n"
                    "Yeh aapke {product_type} onboarding ko complete karne ka reminder hai.\n"
                    "{next_step}\n\n"
                    "Agar aapko madad chahiye, is email ka reply karein.\n\n"
                    "Dhanyavaad,\nOnBoardIQ Support"
                ),
            },
            "document_missing": {
                "subject": "Action required: Pending documents upload karein",
                "body": (
                    "Namaste {customer_name},\n\n"
                    "Aapka onboarding in documents ke bina complete nahi ho pa raha hai:\n"
                    "{missing_documents}\n\n"
                    "Kripya inhe upload karein taaki process continue ho sake.\n\n"
                    "Dhanyavaad,\nOnBoardIQ Support"
                ),
            },
        },
    },
}

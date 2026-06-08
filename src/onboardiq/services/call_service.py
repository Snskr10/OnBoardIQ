from datetime import datetime, timezone
import html
import os
from typing import Any, Dict
from uuid import uuid4

from onboardiq.db.database import (
    get_call_record,
    save_call_record,
    update_call_status_by_call_id,
    update_call_status_by_provider_sid,
)
from onboardiq.state.models import OnboardingState

try:
    from twilio.rest import Client as TwilioClient
except Exception:  # pragma: no cover - optional dependency
    TwilioClient = None  # type: ignore[assignment]


class CallService:
    """
    Outbound call service (provider-ready mock).
    Replace provider section with Twilio/other telephony integration later.
    """

    def __init__(self) -> None:
        self._twilio_account_sid = os.getenv("TWILIO_ACCOUNT_SID")
        self._twilio_auth_token = os.getenv("TWILIO_AUTH_TOKEN")
        self._twilio_from_number = os.getenv("TWILIO_FROM_NUMBER")
        self._twilio_status_callback_url = os.getenv("TWILIO_STATUS_CALLBACK_URL")

    def start_outbound_call(
        self,
        *,
        customer_id: str,
        case_id: str,
        phone_number: str,
        graph_app,
    ) -> Dict[str, Any]:
        initial_state = OnboardingState(
            case_id=case_id,
            customer_id=customer_id,
            customer_name="",
            product_type="",
            onboarding_stage="",
        )
        result = graph_app.invoke(initial_state)
        result_dict = result.model_dump() if hasattr(result, "model_dump") else result
        call_script = result_dict.get(
            "generated_message",
            "Hello. We are calling to help you complete onboarding.",
        )

        call_id = f"CALL-{uuid4().hex[:10].upper()}"
        payload = self._create_call_payload(
            call_id=call_id,
            phone_number=phone_number,
            customer_id=customer_id,
            case_id=case_id,
            call_script=call_script,
        )
        save_call_record(payload)
        return payload

    def get_call(self, call_id: str) -> Dict[str, Any] | None:
        return get_call_record(call_id)

    def update_call_status(
        self,
        *,
        status: str,
        call_id: str | None = None,
        provider_call_sid: str | None = None,
    ) -> bool:
        if provider_call_sid:
            updated = update_call_status_by_provider_sid(provider_call_sid, status)
            if updated:
                return True
        if call_id:
            return update_call_status_by_call_id(call_id, status)
        return False

    def _create_call_payload(
        self,
        *,
        call_id: str,
        phone_number: str,
        customer_id: str,
        case_id: str,
        call_script: str,
    ) -> Dict[str, Any]:
        created_at = datetime.now(timezone.utc).isoformat()

        if (
            TwilioClient
            and self._twilio_account_sid
            and self._twilio_auth_token
            and self._twilio_from_number
        ):
            client = TwilioClient(self._twilio_account_sid, self._twilio_auth_token)
            escaped = html.escape(call_script)
            twiml = f"<Response><Say voice='alice'>{escaped}</Say></Response>"
            twilio_call = client.calls.create(
                to=phone_number,
                from_=self._twilio_from_number,
                twiml=twiml,
                status_callback=self._twilio_status_callback_url,
                status_callback_event=["initiated", "ringing", "answered", "completed"],
                status_callback_method="POST",
            )
            return {
                "call_id": call_id,
                "status": "initiated",
                "phone_number": phone_number,
                "customer_id": customer_id,
                "case_id": case_id,
                "script_preview": call_script,
                "created_at_utc": created_at,
                "provider": "twilio",
                "provider_call_sid": twilio_call.sid,
            }

        return {
            "call_id": call_id,
            "status": "queued",
            "phone_number": phone_number,
            "customer_id": customer_id,
            "case_id": case_id,
            "script_preview": call_script,
            "created_at_utc": created_at,
            "provider": "mock_provider",
        }

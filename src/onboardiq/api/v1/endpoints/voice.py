from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from onboardiq.api.dependencies import (
    get_call_service,
    get_onboardiq_graph,
    get_settings,
    get_speech_service,
    get_voice_context_service,
)
from onboardiq.api.security import require_authenticated_user
from onboardiq.config.settings import Settings
from onboardiq.db.database import upsert_human_review_item
from onboardiq.services.event_stream_service import event_stream_service
from onboardiq.services.call_service import CallService
from onboardiq.services.speech_service import SpeechService
from onboardiq.services.voice_service import VoiceContextService

router = APIRouter(prefix="/voice", tags=["voice"])

try:
    from twilio.request_validator import RequestValidator
except Exception:  # pragma: no cover
    RequestValidator = None  # type: ignore[assignment]


class VoiceAssistRequest(BaseModel):
    session_id: str
    case_id: str
    customer_id: str
    transcript: str
    source: str = "mic_listener"
    preferred_language: str = "en"


class VoiceAssistResponse(BaseModel):
    should_store: bool
    issue_detected: bool
    intent: str
    keywords: List[str] = Field(default_factory=list)
    suggestion_text: Optional[str] = None
    next_action: Optional[str] = None
    confidence_score: Optional[float] = None
    policy_confidence: Optional[float] = None
    retrieved_policy_ids: List[str] = Field(default_factory=list)
    retrieved_policy: Optional[str] = None
    message_quality_score: Optional[float] = None
    event_log: List[str] = Field(default_factory=list)
    review_required: Optional[bool] = None
    review_reason: Optional[str] = None
    event_count_for_session: Optional[int] = None
    transcript: Optional[str] = None


class SessionEventsResponse(BaseModel):
    session_id: str
    total_events: int
    events: List[Dict[str, Any]] = Field(default_factory=list)


class OutboundCallRequest(BaseModel):
    case_id: str
    customer_id: str
    phone_number: str


class OutboundCallResponse(BaseModel):
    call_id: str
    status: str
    phone_number: str
    customer_id: str
    case_id: str
    script_preview: str
    created_at_utc: str
    provider: str
    provider_call_sid: Optional[str] = None


class CallStatusWebhookResponse(BaseModel):
    updated: bool
    status: str
    call_id: Optional[str] = None
    provider_call_sid: Optional[str] = None


@router.post("/assist", response_model=VoiceAssistResponse)
async def assist_from_voice(
    payload: VoiceAssistRequest,
    onboardiq_graph=Depends(get_onboardiq_graph),
    voice_service: VoiceContextService = Depends(get_voice_context_service),
    current_user: dict = Depends(require_authenticated_user),
):
    _ = current_user
    try:
        result = voice_service.process_voice_event(
            session_id=payload.session_id,
            customer_id=payload.customer_id,
            transcript=payload.transcript,
            graph_app=onboardiq_graph,
            case_id=payload.case_id,
            preferred_language=payload.preferred_language,
        )
        result["transcript"] = payload.transcript
        response = VoiceAssistResponse(**result)
        if response.review_required:
            upsert_human_review_item(
                case_id=payload.case_id,
                customer_id=payload.customer_id,
                draft_message=response.suggestion_text or "",
                review_reason=response.review_reason or "manual_review_required",
                confidence_score=response.policy_confidence
                if response.policy_confidence is not None
                else response.message_quality_score,
                policy_ids=response.retrieved_policy_ids,
            )
        await event_stream_service.publish(
            event_type="voice.assist.completed",
            payload={
                "session_id": payload.session_id,
                "case_id": payload.case_id,
                "customer_id": payload.customer_id,
                "intent": response.intent,
                "next_action": response.next_action,
                "review_required": response.review_required,
            },
        )
        return response
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Voice assist failed: {exc}")


@router.post("/assist/audio", response_model=VoiceAssistResponse)
async def assist_from_voice_audio(
    session_id: str = Form(...),
    case_id: str = Form(...),
    customer_id: str = Form(...),
    source: str = Form("mic_listener"),
    preferred_language: str = Form("en"),
    audio_file: UploadFile = File(...),
    onboardiq_graph=Depends(get_onboardiq_graph),
    voice_service: VoiceContextService = Depends(get_voice_context_service),
    speech_service: SpeechService = Depends(get_speech_service),
    current_user: dict = Depends(require_authenticated_user),
):
    _ = current_user
    try:
        audio_bytes = await audio_file.read()
        if not audio_bytes:
            raise HTTPException(status_code=400, detail="Uploaded audio is empty.")

        stt_result = speech_service.transcribe_audio(
            filename=audio_file.filename or "voice_input.wav",
            content=audio_bytes,
            content_type=audio_file.content_type,
        )
        transcript = stt_result["transcript"]

        result = voice_service.process_voice_event(
            session_id=session_id,
            customer_id=customer_id,
            transcript=transcript,
            graph_app=onboardiq_graph,
            case_id=case_id,
            preferred_language=preferred_language,
        )
        result["transcript"] = transcript
        response = VoiceAssistResponse(**result)
        if response.review_required:
            upsert_human_review_item(
                case_id=case_id,
                customer_id=customer_id,
                draft_message=response.suggestion_text or "",
                review_reason=response.review_reason or "manual_review_required",
                confidence_score=response.policy_confidence
                if response.policy_confidence is not None
                else response.message_quality_score,
                policy_ids=response.retrieved_policy_ids,
            )
        await event_stream_service.publish(
            event_type="voice.assist_audio.completed",
            payload={
                "session_id": session_id,
                "case_id": case_id,
                "customer_id": customer_id,
                "intent": response.intent,
                "next_action": response.next_action,
                "review_required": response.review_required,
            },
        )
        return response
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Voice audio assist failed: {exc}")


@router.get("/sessions/{session_id}/events", response_model=SessionEventsResponse)
def get_voice_session_events(
    session_id: str,
    limit: int = 50,
    offset: int = 0,
    voice_service: VoiceContextService = Depends(get_voice_context_service),
    current_user: dict = Depends(require_authenticated_user),
):
    _ = current_user
    events = voice_service.get_session_events(session_id)
    paged = events[offset : offset + max(0, min(limit, 200))]
    return SessionEventsResponse(
        session_id=session_id,
        total_events=len(events),
        events=paged,
    )


@router.post("/call/start", response_model=OutboundCallResponse)
async def start_outbound_call(
    payload: OutboundCallRequest,
    onboardiq_graph=Depends(get_onboardiq_graph),
    call_service: CallService = Depends(get_call_service),
    current_user: dict = Depends(require_authenticated_user),
):
    _ = current_user
    try:
        result = call_service.start_outbound_call(
            customer_id=payload.customer_id,
            case_id=payload.case_id,
            phone_number=payload.phone_number,
            graph_app=onboardiq_graph,
        )
        response = OutboundCallResponse(**result)
        await event_stream_service.publish(
            event_type="call.started",
            payload={
                "call_id": response.call_id,
                "case_id": response.case_id,
                "customer_id": response.customer_id,
                "status": response.status,
            },
        )
        return response
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Outbound call start failed: {exc}")


@router.get("/calls/{call_id}", response_model=OutboundCallResponse)
def get_outbound_call(
    call_id: str,
    call_service: CallService = Depends(get_call_service),
    current_user: dict = Depends(require_authenticated_user),
):
    _ = current_user
    call = call_service.get_call(call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Call not found.")
    return OutboundCallResponse(**call)


@router.post("/call/webhook", response_model=CallStatusWebhookResponse)
async def update_call_status_webhook(
    request: Request,
    CallSid: Optional[str] = Form(default=None),
    CallStatus: Optional[str] = Form(default=None),
    call_id: Optional[str] = Form(default=None),
    call_service: CallService = Depends(get_call_service),
    settings: Settings = Depends(get_settings),
):
    form_data = await request.form()
    form_dict = {key: str(value) for key, value in form_data.items()}
    _validate_twilio_webhook_signature_or_raise(
        request=request,
        settings=settings,
        form_values=form_dict,
    )
    normalized_status = (CallStatus or "unknown").strip().lower()
    updated = call_service.update_call_status(
        status=normalized_status,
        call_id=call_id,
        provider_call_sid=CallSid,
    )
    response = CallStatusWebhookResponse(
        updated=updated,
        status=normalized_status,
        call_id=call_id,
        provider_call_sid=CallSid,
    )
    await event_stream_service.publish(
        event_type="call.status_updated",
        payload={
            "updated": response.updated,
            "status": response.status,
            "call_id": response.call_id,
            "provider_call_sid": response.provider_call_sid,
        },
    )
    return response


def _validate_twilio_webhook_signature_or_raise(
    *,
    request: Request,
    settings: Settings,
    form_values: Dict[str, str],
) -> None:
    if not settings.twilio_validate_webhook_signature:
        return

    auth_token = getattr(request.app.state, "twilio_auth_token", None)
    if not auth_token:
        # Fall back to env/dependency-based settings when app state is not populated.
        import os

        auth_token = os.getenv("TWILIO_AUTH_TOKEN")
    if not auth_token:
        raise HTTPException(
            status_code=500,
            detail="TWILIO_AUTH_TOKEN missing while webhook signature validation is enabled.",
        )
    if not RequestValidator:
        raise HTTPException(
            status_code=500,
            detail="Twilio request validator unavailable. Install twilio package.",
        )

    signature = request.headers.get("x-twilio-signature")
    if not signature:
        raise HTTPException(status_code=403, detail="Missing Twilio signature header.")

    validator = RequestValidator(auth_token)
    # Twilio signs URL + form parameters.
    # form() is safe here because this endpoint is form-encoded.
    url = str(request.url)
    if not validator.validate(url, form_values, signature):
        raise HTTPException(status_code=403, detail="Invalid Twilio webhook signature.")

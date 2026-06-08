from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from onboardiq.api.dependencies import get_notification_service, get_onboardiq_graph
from onboardiq.api.security import require_authenticated_user
from onboardiq.services.event_stream_service import event_stream_service
from onboardiq.services.notification_service import NotificationService
from onboardiq.state.models import OnboardingState

router = APIRouter(prefix="/notifications", tags=["notifications"])


class SendNotificationRequest(BaseModel):
    case_id: str
    customer_id: str
    recipient: str
    channel: str = Field(pattern="^(sms|email)$")
    subject: Optional[str] = None
    body: Optional[str] = None
    language: str = "en"
    template_key: Optional[str] = None
    template_vars: Dict[str, str] = Field(default_factory=dict)
    customer_name: str = ""
    product_type: str = ""
    onboarding_stage: str = ""
    risk_level: str = "low"
    use_generated_recovery_message: bool = True


class NotificationResponse(BaseModel):
    notification_id: str
    case_id: Optional[str] = None
    customer_id: Optional[str] = None
    channel: str
    recipient: str
    subject: Optional[str] = None
    body: str
    status: str
    provider: str
    provider_message_id: Optional[str] = None
    created_at_utc: str


class NotificationTemplatesResponse(BaseModel):
    templates: Dict[str, Dict[str, list[str]]]


@router.get("/templates", response_model=NotificationTemplatesResponse)
def list_notification_templates(
    notification_service: NotificationService = Depends(get_notification_service),
    current_user: dict = Depends(require_authenticated_user),
):
    _ = current_user
    return NotificationTemplatesResponse(templates=notification_service.list_templates())


@router.post("/send", response_model=NotificationResponse)
async def send_notification(
    payload: SendNotificationRequest,
    notification_service: NotificationService = Depends(get_notification_service),
    onboardiq_graph=Depends(get_onboardiq_graph),
    current_user: dict = Depends(require_authenticated_user),
):
    _ = current_user
    default_template_vars = {
        "customer_name": payload.customer_name or "Customer",
        "product_type": payload.product_type or "product",
        "onboarding_stage": payload.onboarding_stage or "onboarding",
        "missing_documents": ", ".join(payload.template_vars.get("missing_documents", "").split(","))
        if payload.template_vars.get("missing_documents")
        else "required documents",
        "next_step": "Please complete the next pending step.",
    }
    merged_vars = {**default_template_vars, **payload.template_vars}
    body = (payload.body or "").strip()
    subject = (payload.subject or "").strip()

    if payload.template_key:
        try:
            rendered = notification_service.render_template(
                channel=payload.channel,
                template_key=payload.template_key,
                language=payload.language,
                template_vars=merged_vars,
            )
            body = rendered["body"]
            if payload.channel == "email":
                subject = rendered["subject"] or subject
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Template rendering failed: {exc}")

    if not body and payload.use_generated_recovery_message:
        generated = _generate_recovery_message(payload, onboardiq_graph)
        body = generated.strip()
    if not body:
        raise HTTPException(status_code=400, detail="Notification body cannot be empty.")

    try:
        if payload.channel == "sms":
            sent = notification_service.send_sms(
                case_id=payload.case_id,
                customer_id=payload.customer_id,
                recipient=payload.recipient,
                body=body,
            )
        else:
            subject = subject or "Onboarding support update"
            sent = notification_service.send_email(
                case_id=payload.case_id,
                customer_id=payload.customer_id,
                recipient=payload.recipient,
                subject=subject,
                body=body,
            )
        await event_stream_service.publish(
            event_type="notification.sent",
            payload={
                "notification_id": sent.get("notification_id"),
                "case_id": sent.get("case_id"),
                "customer_id": sent.get("customer_id"),
                "channel": sent.get("channel"),
                "recipient": sent.get("recipient"),
                "status": sent.get("status"),
            },
        )
        return NotificationResponse(**sent)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Notification send failed: {exc}")


@router.get("/{notification_id}", response_model=NotificationResponse)
def get_notification(
    notification_id: str,
    notification_service: NotificationService = Depends(get_notification_service),
    current_user: dict = Depends(require_authenticated_user),
):
    _ = current_user
    row = notification_service.get_notification(notification_id)
    if not row:
        raise HTTPException(status_code=404, detail="Notification not found.")
    return NotificationResponse(**row)


def _generate_recovery_message(payload: SendNotificationRequest, graph_app) -> str:
    normalized_risk = payload.risk_level.strip().lower()
    if normalized_risk not in {"low", "medium", "high"}:
        normalized_risk = "low"
    seed_state = OnboardingState(
        case_id=payload.case_id,
        customer_id=payload.customer_id,
        customer_name=payload.customer_name,
        product_type=payload.product_type,
        onboarding_stage=payload.onboarding_stage,
        risk_level=normalized_risk,
    )
    result = graph_app.invoke(seed_state)
    result_dict = result.model_dump() if hasattr(result, "model_dump") else result
    return str(
        result_dict.get("generated_message")
        or "We are here to help you complete your onboarding."
    )

import json
import os
from pathlib import Path
from typing import Optional

from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, SystemMessage
from dotenv import load_dotenv

from onboardiq.state.models import OnboardingState


DEFAULT_GROQ_MODEL = "llama-3.1-8b-instant"
PROJECT_ROOT = Path(__file__).resolve().parents[4]
ENV_FILE_PATH = Path(__file__).resolve().parents[2] / ".env"
SYSTEM_PROMPT_PATH = PROJECT_ROOT / "prompts" / "system" / "recovery_message_generator.prompt"
PAYLOAD_PROMPT_PATH = PROJECT_ROOT / "prompts" / "templates" / "recovery_message_payload.prompt"
load_dotenv(dotenv_path=ENV_FILE_PATH)


def _read_prompt(path: Path, fallback: str) -> str:
    try:
        content = path.read_text(encoding="utf-8").strip()
        return content or fallback
    except OSError:
        return fallback


def _build_llm_prompt(state: OnboardingState) -> str:
    template = _read_prompt(
        PAYLOAD_PROMPT_PATH,
        (
            "Create one customer recovery response.\n"
            "Customer name: {customer_name}\n"
            "Product type: {product_type}\n"
            "Drop reason: {drop_reason}\n"
            "Recovery type: {recovery_type}\n"
            "Next action: {next_action}\n"
            "Missing documents: {missing_documents}\n"
            "Risk level: {risk_level}\n"
            "Retrieved policy IDs: {policy_ids}\n"
            "Retrieved policy context: {policy_context}\n"
        ),
    )

    return template.format(
        customer_name=state.customer_name or "Customer",
        product_type=state.product_type or "Unknown",
        drop_reason=state.drop_reason or "Unknown",
        recovery_type=state.recovery_type or "Unknown",
        next_action=state.next_action or "Unknown",
        missing_documents=", ".join(state.missing_documents or []) or "None",
        risk_level=state.risk_level or "Unknown",
        policy_ids=", ".join(state.retrieved_policy_ids or []) or "None",
        policy_context=state.retrieved_policy or "None",
    )


def _extract_message_from_json(raw_text: str) -> Optional[dict]:
    decoder = json.JSONDecoder()
    for idx, char in enumerate(raw_text):
        if char != "{":
            continue
        try:
            parsed, _ = decoder.raw_decode(raw_text[idx:])
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict) and isinstance(parsed.get("message"), str):
            return parsed
    return None


def _template_fallback(state: OnboardingState) -> str:
    name = state.customer_name or "Customer"
    product = state.product_type or "application"
    next_action = (state.next_action or "").strip().lower()
    missing_docs = ", ".join(state.missing_documents or [])

    if next_action == "send_document_checklist_and_upload_link":
        doc_text = missing_docs if missing_docs else "the required documents"
        return (
            f"Hi {name}. Your {product} onboarding is paused because some documents are still missing. "
            f"Please upload {doc_text} using your application link. "
            "After you upload them, we will review your details and help you continue."
        )

    if next_action == "assign_relationship_manager_callback":
        return (
            f"Hi {name}. Your {product} onboarding needs a quick review from our support team. "
            "A relationship manager will call you and explain what is pending in simple steps. "
            "Please keep your phone available so we can help you finish quickly."
        )

    if next_action == "send_terms_explainer_and_support_contact":
        return (
            f"Hi {name}. Your {product} onboarding is paused at the agreement step. "
            "We will share a simple explanation of the terms and answer your questions. "
            "After that, you can continue your application with confidence."
        )

    if next_action == "send_progress_nudge_with_resume_link":
        return (
            f"Hi {name}. Your {product} onboarding is almost complete, but one step is pending. "
            "Please open your resume link and finish the remaining step. "
            "If anything is unclear, our support team is ready to help."
        )

    return (
        f"Hi {name}. Your {product} onboarding needs a manual check before we proceed. "
        "Our team is reviewing your case and will contact you with the next steps. "
        "Thank you for your patience."
    )


def generate_recovery_message(state: OnboardingState) -> OnboardingState:
    """
    Generate a personalized recovery message using an LLM.
    Falls back to a deterministic template if LLM call fails.
    """
    model_name = os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL)
    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        fallback_message = _template_fallback(state)
        return state.model_copy(
            update={
                "generated_message": fallback_message,
                "review_required": True,
                "review_reason": "missing_groq_api_key",
                "errors": [*state.errors, "generate_recovery_message_error:missing_groq_api_key"],
                "event_log": [
                    *state.event_log,
                    "generate_recovery_message_fallback:missing_groq_api_key",
                ],
            }
        )

    try:
        llm = ChatGroq(model=model_name, temperature=0.2, api_key=api_key)
        system_prompt = _read_prompt(
            SYSTEM_PROMPT_PATH,
            (
                "You are an onboarding recovery assistant for BFSI workflows. "
                "Return strict JSON with keys message, tone, risk_note."
            ),
        )
        user_prompt = _build_llm_prompt(state)
        response = llm.invoke(
            [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
        )
        parsed = _extract_message_from_json((response.content or "").strip())
        if not parsed:
            raise ValueError("Invalid JSON response from LLM")

        generated_message = parsed.get("message", "").strip()
        tone = str(parsed.get("tone", "")).strip()
        risk_note = str(parsed.get("risk_note", "")).strip()
        if not generated_message:
            raise ValueError("Empty LLM response")

        return state.model_copy(
            update={
                "generated_message": generated_message,
                "decision_rationale": (
                    f"{state.decision_rationale or ''} Tone={tone}. Risk note={risk_note}."
                ).strip(),
                "event_log": [
                    *state.event_log,
                    f"generate_recovery_message_success:llm_json:{model_name}",
                ],
            }
        )

    except Exception as error:
        fallback_message = _template_fallback(state)
        return state.model_copy(
            update={
                "generated_message": fallback_message,
                "review_required": True,
                "review_reason": "llm_message_generation_failed",
                "errors": [*state.errors, f"generate_recovery_message_error:{error}"],
                "event_log": [
                    *state.event_log,
                    "generate_recovery_message_fallback:template",
                ],
            }
        )

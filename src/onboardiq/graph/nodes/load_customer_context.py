import json
from pathlib import Path
from typing import Any, Dict, Optional

from onboardiq.db.database import get_onboarding_profile
from onboardiq.state.models import OnboardingState


CUSTOMERS_JSON_PATH = Path(__file__).resolve().parents[4] / "data" / "customers" / "customers.json"
REQUIRED_FIELDS = {
    "customer_id",
    "customer_name",
    "product_type",
    "onboarding_stage",
    "missing_documents",
    "risk_level",
}
ALLOWED_RISK_LEVELS = {"low", "medium", "high"}


def get_customer_by_id(customer_id: str) -> Optional[Dict[str, Any]]:
    """Get customer from DB first, fallback to JSON seed data."""
    if not customer_id:
        return None

    target_customer_id = customer_id.strip().upper()

    db_record = get_onboarding_profile(target_customer_id)
    if db_record:
        return {
            "customer_id": db_record.get("customer_id"),
            "customer_name": db_record.get("customer_name"),
            "product_type": db_record.get("product_type"),
            "onboarding_stage": db_record.get("onboarding_stage"),
            "missing_documents": db_record.get("missing_documents", []),
            "risk_level": db_record.get("risk_level"),
        }

    with CUSTOMERS_JSON_PATH.open("r", encoding="utf-8") as json_file:
        json_data = json.load(json_file)

    customer_list = json_data.get("customers", [])
    if not isinstance(customer_list, list):
        return None

    for customer_record in customer_list:
        if not isinstance(customer_record, dict):
            continue
        current_id = str(customer_record.get("customer_id", "")).strip().upper()
        if current_id == target_customer_id:
            return dict(customer_record)  # return copy to avoid accidental mutation

    return None


def load_customer_context(state: OnboardingState) -> OnboardingState:
    """
    LangGraph node:
    - load customer details from JSON
    - update state
    - handle failure cases safely
    """
    try:
        customer_record = get_customer_by_id(state.customer_id)
    except FileNotFoundError:
        return state.model_copy(
            update={
                "errors": [*state.errors, f"customers_file_not_found:{CUSTOMERS_JSON_PATH}"],
                "review_required": True,
                "review_reason": "customers_file_not_found",
                "event_log": [*state.event_log, "load_customer_context_failed:file_not_found"],
            }
        )
    except json.JSONDecodeError:
        return state.model_copy(
            update={
                "errors": [*state.errors, "customers_file_invalid_json"],
                "review_required": True,
                "review_reason": "customers_file_invalid_json",
                "event_log": [*state.event_log, "load_customer_context_failed:invalid_json"],
            }
        )
    except OSError as error:
        return state.model_copy(
            update={
                "errors": [*state.errors, f"customers_file_read_error:{error}"],
                "review_required": True,
                "review_reason": "customers_file_read_error",
                "event_log": [*state.event_log, "load_customer_context_failed:read_error"],
            }
        )

    if customer_record is None:
        return state.model_copy(
            update={
                "errors": [*state.errors, f"customer_not_found:{state.customer_id}"],
                "review_required": True,
                "review_reason": "customer_not_found",
                "event_log": [
                    *state.event_log,
                    f"load_customer_context_failed:customer_not_found:{state.customer_id}",
                ],
            }
        )

    missing_fields = REQUIRED_FIELDS - set(customer_record.keys())
    if missing_fields:
        return state.model_copy(
            update={
                "errors": [
                    *state.errors,
                    f"customer_record_missing_fields:{','.join(sorted(missing_fields))}",
                ],
                "review_required": True,
                "review_reason": "customer_record_invalid",
                "event_log": [*state.event_log, "load_customer_context_failed:invalid_record_shape"],
            }
        )

    normalized_risk_level = str(customer_record["risk_level"]).strip().lower()
    if normalized_risk_level not in ALLOWED_RISK_LEVELS:
        return state.model_copy(
            update={
                "errors": [*state.errors, f"invalid_risk_level:{customer_record['risk_level']}"],
                "review_required": True,
                "review_reason": "customer_record_invalid",
                "event_log": [*state.event_log, "load_customer_context_failed:invalid_risk_level"],
            }
        )

    merged_missing_documents: list[str] = []
    for doc in [*(state.missing_documents or []), *list(customer_record.get("missing_documents", []))]:
        normalized = str(doc).strip().lower()
        if normalized and normalized not in merged_missing_documents:
            merged_missing_documents.append(normalized)

    existing_stage = (state.onboarding_stage or "").strip()
    resolved_stage = (
        existing_stage if existing_stage else str(customer_record["onboarding_stage"]).strip()
    )
    # Preserve higher-priority voice hints for risk when provided.
    resolved_risk = (
        state.risk_level
        if state.risk_level in {"medium", "high"}
        else normalized_risk_level
    )

    return state.model_copy(
        update={
            "customer_name": str(customer_record["customer_name"]).strip(),
            "product_type": str(customer_record["product_type"]).strip(),
            "onboarding_stage": resolved_stage,
            "missing_documents": merged_missing_documents,
            "risk_level": resolved_risk,
            "event_log": [
                *state.event_log,
                f"load_customer_context_success:{state.customer_id}",
            ],
        }
    )
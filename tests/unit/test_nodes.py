import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SRC_PATH = Path(__file__).resolve().parents[2] / "src"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from onboardiq.graph.nodes.analyze_drop_reason import analyze_drop_reason
from onboardiq.graph.nodes.classify_recovery_type import classify_recovery_type
from onboardiq.graph.nodes.compliance_check import compliance_check
from onboardiq.graph.nodes.determine_next_best_action import determine_next_best_action
from onboardiq.graph.nodes.generate_recovery_message import generate_recovery_message
from onboardiq.graph.nodes.human_review_gate import human_review_gate
from onboardiq.graph.nodes.load_customer_context import load_customer_context
from onboardiq.state.models import OnboardingState


def make_state(**overrides):
    base = {
        "case_id": "CASE-NODE-1",
        "customer_id": "CUST0001",
        "customer_name": "",
        "product_type": "",
        "onboarding_stage": "",
    }
    base.update(overrides)
    return OnboardingState(**base)


class TestNodes(unittest.TestCase):
    def test_load_customer_context_success(self) -> None:
        state = make_state(customer_id="CUST0001")
        updated = load_customer_context(state)
        self.assertEqual(updated.customer_name, "Customer 001")
        self.assertEqual(updated.product_type, "savings_account")
        self.assertIn("load_customer_context_success:CUST0001", updated.event_log)

    def test_analyze_drop_reason_from_missing_docs(self) -> None:
        state = make_state(missing_documents=["id_proof"])
        updated = analyze_drop_reason(state)
        self.assertEqual(updated.drop_reason, "document_missing")
        self.assertAlmostEqual(updated.confidence_score or 0, 0.9)

    def test_classify_recovery_type_maps_reason(self) -> None:
        state = make_state(drop_reason="process_drop_off", risk_level="low")
        updated = classify_recovery_type(state)
        self.assertEqual(updated.recovery_type, "nudge_recovery")

    def test_determine_next_best_action_high_risk_override(self) -> None:
        state = make_state(recovery_type="nudge_recovery", risk_level="high")
        updated = determine_next_best_action(state)
        self.assertEqual(updated.next_action, "assign_relationship_manager_callback")

    def test_compliance_flags_banned_phrase(self) -> None:
        state = make_state(generated_message="You have guaranteed approval.")
        updated = compliance_check(state)
        self.assertTrue(updated.review_required)
        self.assertEqual(updated.review_reason, "prohibited_guarantee_claim")

    def test_human_review_gate_adds_audit_event(self) -> None:
        state = make_state(review_required=True, review_reason="policy_exception")
        updated = human_review_gate(state)
        self.assertTrue(updated.review_required)
        self.assertIn("human_review_gate_routed:policy_exception", updated.event_log)

    @patch.dict(os.environ, {}, clear=True)
    def test_generate_message_falls_back_without_api_key(self) -> None:
        state = make_state(
            customer_name="Test User",
            product_type="savings_account",
            next_action="send_progress_nudge_with_resume_link",
        )
        updated = generate_recovery_message(state)
        self.assertIsNotNone(updated.generated_message)
        self.assertTrue(updated.review_required)
        self.assertEqual(updated.review_reason, "missing_groq_api_key")


if __name__ == "__main__":
    unittest.main()

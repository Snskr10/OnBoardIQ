import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SRC_PATH = Path(__file__).resolve().parents[2] / "src"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from onboardiq.graph.builder import build_onboardiq_graph
from onboardiq.state.models import OnboardingState


def make_state(**overrides):
    base = {
        "case_id": "CASE-INT-1",
        "customer_id": "CUST0001",
        "customer_name": "",
        "product_type": "",
        "onboarding_stage": "",
    }
    base.update(overrides)
    return OnboardingState(**base)


def stub_safe_message(state: OnboardingState) -> OnboardingState:
    return state.model_copy(
        update={
            "generated_message": "Hi Customer. Please continue your onboarding from the resume link.",
            "event_log": [*state.event_log, "generate_recovery_message_success:stub_safe"],
        }
    )


def stub_flagged_message(state: OnboardingState) -> OnboardingState:
    return state.model_copy(
        update={
            "generated_message": "You are guaranteed approval. Continue now.",
            "event_log": [*state.event_log, "generate_recovery_message_success:stub_flagged"],
        }
    )


class TestWorkflowPhase1(unittest.TestCase):
    def test_happy_path_routes_to_end(self) -> None:
        with patch("onboardiq.graph.builder.generate_recovery_message", stub_safe_message):
            app = build_onboardiq_graph()
            final_state = app.invoke(make_state())
            self.assertFalse(final_state["review_required"])
            self.assertEqual(final_state["review_reason"], None)
            self.assertIn("compliance_check_passed", final_state["event_log"])

    def test_flagged_message_routes_to_human_review(self) -> None:
        with patch("onboardiq.graph.builder.generate_recovery_message", stub_flagged_message):
            app = build_onboardiq_graph()
            final_state = app.invoke(make_state())
            self.assertTrue(final_state["review_required"])
            self.assertEqual(final_state["review_reason"], "prohibited_guarantee_claim")
            self.assertTrue(
                any(evt.startswith("human_review_gate_routed:") for evt in final_state["event_log"])
            )


if __name__ == "__main__":
    unittest.main()

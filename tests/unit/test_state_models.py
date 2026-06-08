import sys
import unittest
from pathlib import Path

SRC_PATH = Path(__file__).resolve().parents[2] / "src"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from pydantic import ValidationError

from onboardiq.state.models import OnboardingState


class TestOnboardingState(unittest.TestCase):
    def test_minimal_state_defaults(self) -> None:
        state = OnboardingState(
            case_id="CASE-001",
            customer_id="CUST0001",
            customer_name="",
            product_type="",
            onboarding_stage="",
        )
        self.assertEqual(state.risk_level, "low")
        self.assertEqual(state.missing_documents, [])
        self.assertEqual(state.event_log, [])
        self.assertEqual(state.errors, [])
        self.assertFalse(state.review_required)

    def test_extra_fields_forbidden(self) -> None:
        with self.assertRaises(ValidationError):
            OnboardingState(
                case_id="CASE-001",
                customer_id="CUST0001",
                customer_name="",
                product_type="",
                onboarding_stage="",
                unknown_field="not_allowed",
            )


if __name__ == "__main__":
    unittest.main()

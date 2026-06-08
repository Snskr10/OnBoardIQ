import sys
import unittest
from pathlib import Path

SRC_PATH = Path(__file__).resolve().parents[2] / "src"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from onboardiq.graph.routers.review_router import review_router
from onboardiq.state.models import OnboardingState


def make_state(**overrides):
    base = {
        "case_id": "CASE-ROUTE-1",
        "customer_id": "CUST0001",
        "customer_name": "",
        "product_type": "",
        "onboarding_stage": "",
    }
    base.update(overrides)
    return OnboardingState(**base)


class TestReviewRouter(unittest.TestCase):
    def test_routes_to_human_review(self) -> None:
        state = make_state(review_required=True)
        self.assertEqual(review_router(state), "human_review")

    def test_routes_to_end(self) -> None:
        state = make_state(review_required=False)
        self.assertEqual(review_router(state), "end")


if __name__ == "__main__":
    unittest.main()

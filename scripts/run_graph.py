from pprint import pprint
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_PATH = PROJECT_ROOT / "src"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from onboardiq.graph.builder import build_onboardiq_graph
from onboardiq.state.models import OnboardingState


def main() -> None:
    app = build_onboardiq_graph()

    # Minimal initial input (rest gets filled by nodes)
    initial_state = OnboardingState(
        case_id="CASE-0001",
        customer_id="CUST0001",
        customer_name="",
        product_type="",
        onboarding_stage="",
    )

    final_state = app.invoke(initial_state)
    final_state_dict = (
        final_state.model_dump() if hasattr(final_state, "model_dump") else final_state
    )

    print("\n=== FINAL STATE ===")
    pprint(final_state_dict)

    print("\n=== GENERATED MESSAGE ===")
    print(final_state_dict.get("generated_message"))

    print("\n=== EVENT LOG ===")
    for event in final_state_dict.get("event_log", []):
        print(f"- {event}")


if __name__ == "__main__":
    main()
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_PATH = PROJECT_ROOT / "src"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from onboardiq.db.database import init_db, upsert_onboarding_profile

CUSTOMERS_JSON_PATH = PROJECT_ROOT / "data" / "customers" / "customers.json"


def seed_onboarding_profiles() -> int:
    payload = json.loads(CUSTOMERS_JSON_PATH.read_text(encoding="utf-8"))
    customers = payload.get("customers", [])
    count = 0
    for customer in customers:
        if not isinstance(customer, dict):
            continue
        customer_id = str(customer.get("customer_id", "")).strip().upper()
        if not customer_id:
            continue

        upsert_onboarding_profile(
            customer_id=customer_id,
            customer_name=str(customer.get("customer_name", "")).strip(),
            product_type=str(customer.get("product_type", "")).strip(),
            onboarding_stage=str(customer.get("onboarding_stage", "")).strip(),
            missing_documents=list(customer.get("missing_documents", [])),
            risk_level=str(customer.get("risk_level", "low")).strip().lower(),
        )
        count += 1
    return count


if __name__ == "__main__":
    init_db()
    seeded = seed_onboarding_profiles()
    print(f"Seeded onboarding profiles: {seeded}")

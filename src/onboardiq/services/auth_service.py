from typing import Any, Dict, Optional
from uuid import uuid4

from onboardiq.db.database import (
    close_user_session,
    create_or_update_user,
    create_user_session,
    get_user_sessions,
    verify_user_credentials,
)


class AuthService:
    """
    Minimal auth/session service for demo login tracking.
    """

    def register_user(
        self, *, email: str, password: str, customer_id: str | None = None
    ) -> Dict[str, Any]:
        user_id = f"USR-{uuid4().hex[:10].upper()}"
        return create_or_update_user(
            user_id=user_id,
            email=email,
            password=password,
            customer_id=customer_id,
        )

    def login_user(
        self,
        *,
        email: str,
        password: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        user = verify_user_credentials(email, password)
        if not user:
            return None

        session_id = f"SESS-{uuid4().hex[:12].upper()}"
        session = create_user_session(
            session_id=session_id,
            user_id=user["user_id"],
            ip_address=ip_address,
            user_agent=user_agent,
        )
        return {
            "user_id": user["user_id"],
            "email": user["email"],
            "customer_id": user.get("customer_id"),
            "session_id": session["session_id"],
            "login_at_utc": session["login_at_utc"],
        }

    def logout_user(self, *, session_id: str) -> None:
        close_user_session(session_id)

    def list_user_sessions(self, *, user_id: str):
        return get_user_sessions(user_id)

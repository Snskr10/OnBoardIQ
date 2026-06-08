import json
import os
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

from passlib.context import CryptContext

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "onboardiq.db"
_DB_INITIALIZED = False
_PWD_CONTEXT = CryptContext(schemes=["bcrypt"], deprecated="auto")


def get_db_path() -> Path:
    db_path = os.getenv("ONBOARDIQ_DB_PATH")
    return Path(db_path) if db_path else DEFAULT_DB_PATH


def _get_connection() -> sqlite3.Connection:
    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    global _DB_INITIALIZED
    with _get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS voice_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                customer_id TEXT NOT NULL,
                transcript TEXT NOT NULL,
                keywords_json TEXT NOT NULL,
                intent TEXT NOT NULL,
                confidence REAL NOT NULL,
                timestamp_utc TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS calls (
                call_id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                phone_number TEXT NOT NULL,
                customer_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                script_preview TEXT NOT NULL,
                created_at_utc TEXT NOT NULL,
                provider TEXT NOT NULL,
                provider_call_sid TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id TEXT PRIMARY KEY,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                customer_id TEXT,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS user_sessions (
                session_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                login_at_utc TEXT NOT NULL,
                logout_at_utc TEXT,
                ip_address TEXT,
                user_agent TEXT,
                FOREIGN KEY(user_id) REFERENCES users(user_id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS refresh_tokens (
                token_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                session_id TEXT NOT NULL,
                expires_at_utc TEXT NOT NULL,
                created_at_utc TEXT NOT NULL,
                revoked_at_utc TEXT,
                FOREIGN KEY(user_id) REFERENCES users(user_id),
                FOREIGN KEY(session_id) REFERENCES user_sessions(session_id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS onboarding_profiles (
                customer_id TEXT PRIMARY KEY,
                customer_name TEXT NOT NULL,
                product_type TEXT NOT NULL,
                onboarding_stage TEXT NOT NULL,
                missing_documents_json TEXT NOT NULL,
                risk_level TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS notifications (
                notification_id TEXT PRIMARY KEY,
                case_id TEXT,
                customer_id TEXT,
                channel TEXT NOT NULL,
                recipient TEXT NOT NULL,
                subject TEXT,
                body TEXT NOT NULL,
                status TEXT NOT NULL,
                provider TEXT NOT NULL,
                provider_message_id TEXT,
                created_at_utc TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS human_reviews (
                case_id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                status TEXT NOT NULL,
                draft_message TEXT NOT NULL,
                final_message TEXT,
                review_reason TEXT,
                confidence_score REAL,
                policy_ids_json TEXT NOT NULL,
                reviewer_note TEXT,
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL
            )
            """
        )
        conn.commit()
    _DB_INITIALIZED = True


def _ensure_db_initialized() -> None:
    if not _DB_INITIALIZED:
        init_db()


def save_voice_event(event: Dict[str, Any]) -> None:
    _ensure_db_initialized()
    with _get_connection() as conn:
        conn.execute(
            """
            INSERT INTO voice_events (
                session_id, customer_id, transcript, keywords_json, intent, confidence, timestamp_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event.get("session_id"),
                event.get("customer_id"),
                event.get("transcript", ""),
                json.dumps(event.get("keywords", [])),
                event.get("intent", "unknown"),
                float(event.get("confidence", 0.0)),
                event.get("timestamp_utc", ""),
            ),
        )
        conn.commit()


def get_voice_events(session_id: str) -> List[Dict[str, Any]]:
    _ensure_db_initialized()
    with _get_connection() as conn:
        rows = conn.execute(
            """
            SELECT session_id, customer_id, transcript, keywords_json, intent, confidence, timestamp_utc
            FROM voice_events
            WHERE session_id = ?
            ORDER BY id ASC
            """,
            (session_id,),
        ).fetchall()

    events: List[Dict[str, Any]] = []
    for row in rows:
        events.append(
            {
                "session_id": row["session_id"],
                "customer_id": row["customer_id"],
                "transcript": row["transcript"],
                "keywords": json.loads(row["keywords_json"] or "[]"),
                "intent": row["intent"],
                "confidence": row["confidence"],
                "timestamp_utc": row["timestamp_utc"],
            }
        )
    return events


def save_call_record(call_payload: Dict[str, Any]) -> None:
    _ensure_db_initialized()
    with _get_connection() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO calls (
                call_id, status, phone_number, customer_id, case_id, script_preview,
                created_at_utc, provider, provider_call_sid
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                call_payload.get("call_id"),
                call_payload.get("status"),
                call_payload.get("phone_number"),
                call_payload.get("customer_id"),
                call_payload.get("case_id"),
                call_payload.get("script_preview", ""),
                call_payload.get("created_at_utc", ""),
                call_payload.get("provider", "mock_provider"),
                call_payload.get("provider_call_sid"),
            ),
        )
        conn.commit()


def get_call_record(call_id: str) -> Optional[Dict[str, Any]]:
    _ensure_db_initialized()
    with _get_connection() as conn:
        row = conn.execute(
            """
            SELECT call_id, status, phone_number, customer_id, case_id, script_preview,
                   created_at_utc, provider, provider_call_sid
            FROM calls
            WHERE call_id = ?
            """,
            (call_id,),
        ).fetchone()

    if not row:
        return None
    return {
        "call_id": row["call_id"],
        "status": row["status"],
        "phone_number": row["phone_number"],
        "customer_id": row["customer_id"],
        "case_id": row["case_id"],
        "script_preview": row["script_preview"],
        "created_at_utc": row["created_at_utc"],
        "provider": row["provider"],
        "provider_call_sid": row["provider_call_sid"],
    }


def update_call_status_by_call_id(call_id: str, status: str) -> bool:
    _ensure_db_initialized()
    with _get_connection() as conn:
        cursor = conn.execute(
            "UPDATE calls SET status = ? WHERE call_id = ?",
            (status, call_id),
        )
        conn.commit()
        return cursor.rowcount > 0


def update_call_status_by_provider_sid(provider_call_sid: str, status: str) -> bool:
    _ensure_db_initialized()
    with _get_connection() as conn:
        cursor = conn.execute(
            "UPDATE calls SET status = ? WHERE provider_call_sid = ?",
            (status, provider_call_sid),
        )
        conn.commit()
        return cursor.rowcount > 0


def _hash_password(password: str) -> str:
    return _PWD_CONTEXT.hash(password)


def _verify_password(password: str, password_hash: str) -> bool:
    if password_hash.startswith("$2"):
        return _PWD_CONTEXT.verify(password, password_hash)

    # Backward compatibility for legacy SHA-256 hashes.
    import hashlib

    legacy = hashlib.sha256(password.encode("utf-8")).hexdigest()
    return legacy == password_hash


def create_or_update_user(
    *,
    user_id: str,
    email: str,
    password: str,
    customer_id: str | None = None,
) -> Dict[str, Any]:
    _ensure_db_initialized()
    password_hash = _hash_password(password)
    now = _utc_now()

    with _get_connection() as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, email, password_hash, customer_id, is_active, created_at_utc, updated_at_utc)
            VALUES (?, ?, ?, ?, 1, ?, ?)
            ON CONFLICT(email) DO UPDATE SET
                password_hash = excluded.password_hash,
                customer_id = excluded.customer_id,
                updated_at_utc = excluded.updated_at_utc
            """,
            (user_id, email.lower(), password_hash, customer_id, now, now),
        )
        conn.commit()

    return {"user_id": user_id, "email": email.lower(), "customer_id": customer_id}


def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    _ensure_db_initialized()
    with _get_connection() as conn:
        row = conn.execute(
            """
            SELECT user_id, email, password_hash, customer_id, is_active, created_at_utc, updated_at_utc
            FROM users
            WHERE email = ?
            """,
            (email.lower(),),
        ).fetchone()
    if not row:
        return None
    return dict(row)


def verify_user_credentials(email: str, password: str) -> Optional[Dict[str, Any]]:
    user = get_user_by_email(email)
    if not user:
        return None
    password_hash = str(user["password_hash"])
    if not _verify_password(password, password_hash):
        return None
    if int(user["is_active"]) != 1:
        return None

    # Upgrade legacy hashes to bcrypt on successful login.
    if not password_hash.startswith("$2"):
        upgraded_hash = _hash_password(password)
        with _get_connection() as conn:
            conn.execute(
                "UPDATE users SET password_hash = ?, updated_at_utc = ? WHERE user_id = ?",
                (upgraded_hash, _utc_now(), user["user_id"]),
            )
            conn.commit()
        user["password_hash"] = upgraded_hash

    return user


def create_user_session(
    *,
    session_id: str,
    user_id: str,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> Dict[str, Any]:
    _ensure_db_initialized()
    now = _utc_now()
    with _get_connection() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO user_sessions (session_id, user_id, login_at_utc, ip_address, user_agent)
            VALUES (?, ?, ?, ?, ?)
            """,
            (session_id, user_id, now, ip_address, user_agent),
        )
        conn.commit()
    return {"session_id": session_id, "user_id": user_id, "login_at_utc": now}


def close_user_session(session_id: str) -> None:
    _ensure_db_initialized()
    with _get_connection() as conn:
        conn.execute(
            "UPDATE user_sessions SET logout_at_utc = ? WHERE session_id = ?",
            (_utc_now(), session_id),
        )
        conn.commit()


def save_refresh_token(
    *,
    token_id: str,
    user_id: str,
    session_id: str,
    expires_at_utc: str,
) -> None:
    _ensure_db_initialized()
    with _get_connection() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO refresh_tokens (
                token_id, user_id, session_id, expires_at_utc, created_at_utc, revoked_at_utc
            ) VALUES (?, ?, ?, ?, ?, NULL)
            """,
            (token_id, user_id, session_id, expires_at_utc, _utc_now()),
        )
        conn.commit()


def get_refresh_token(token_id: str) -> Optional[Dict[str, Any]]:
    _ensure_db_initialized()
    with _get_connection() as conn:
        row = conn.execute(
            """
            SELECT token_id, user_id, session_id, expires_at_utc, created_at_utc, revoked_at_utc
            FROM refresh_tokens
            WHERE token_id = ?
            """,
            (token_id,),
        ).fetchone()
    if not row:
        return None
    return dict(row)


def revoke_refresh_token(token_id: str) -> None:
    _ensure_db_initialized()
    with _get_connection() as conn:
        conn.execute(
            "UPDATE refresh_tokens SET revoked_at_utc = ? WHERE token_id = ?",
            (_utc_now(), token_id),
        )
        conn.commit()


def revoke_refresh_tokens_for_session(session_id: str) -> None:
    _ensure_db_initialized()
    with _get_connection() as conn:
        conn.execute(
            """
            UPDATE refresh_tokens
            SET revoked_at_utc = ?
            WHERE session_id = ? AND revoked_at_utc IS NULL
            """,
            (_utc_now(), session_id),
        )
        conn.commit()


def get_user_sessions(user_id: str) -> List[Dict[str, Any]]:
    _ensure_db_initialized()
    with _get_connection() as conn:
        rows = conn.execute(
            """
            SELECT session_id, user_id, login_at_utc, logout_at_utc, ip_address, user_agent
            FROM user_sessions
            WHERE user_id = ?
            ORDER BY login_at_utc DESC
            """,
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def save_notification_record(record: Dict[str, Any]) -> None:
    _ensure_db_initialized()
    with _get_connection() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO notifications (
                notification_id, case_id, customer_id, channel, recipient, subject, body, status,
                provider, provider_message_id, created_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record.get("notification_id"),
                record.get("case_id"),
                record.get("customer_id"),
                record.get("channel"),
                record.get("recipient"),
                record.get("subject"),
                record.get("body"),
                record.get("status"),
                record.get("provider"),
                record.get("provider_message_id"),
                record.get("created_at_utc", _utc_now()),
            ),
        )
        conn.commit()


def get_notification_record(notification_id: str) -> Optional[Dict[str, Any]]:
    _ensure_db_initialized()
    with _get_connection() as conn:
        row = conn.execute(
            """
            SELECT notification_id, case_id, customer_id, channel, recipient, subject, body, status,
                   provider, provider_message_id, created_at_utc
            FROM notifications
            WHERE notification_id = ?
            """,
            (notification_id,),
        ).fetchone()
    return dict(row) if row else None


def upsert_human_review_item(
    *,
    case_id: str,
    customer_id: str,
    draft_message: str,
    review_reason: str | None,
    confidence_score: float | None,
    policy_ids: List[str],
) -> Dict[str, Any]:
    _ensure_db_initialized()
    now = _utc_now()
    with _get_connection() as conn:
        conn.execute(
            """
            INSERT INTO human_reviews (
                case_id, customer_id, status, draft_message, final_message, review_reason,
                confidence_score, policy_ids_json, reviewer_note, created_at_utc, updated_at_utc
            ) VALUES (?, ?, 'pending', ?, NULL, ?, ?, ?, NULL, ?, ?)
            ON CONFLICT(case_id) DO UPDATE SET
                customer_id = excluded.customer_id,
                status = 'pending',
                draft_message = excluded.draft_message,
                review_reason = excluded.review_reason,
                confidence_score = excluded.confidence_score,
                policy_ids_json = excluded.policy_ids_json,
                reviewer_note = NULL,
                updated_at_utc = excluded.updated_at_utc
            """,
            (
                case_id,
                customer_id,
                draft_message,
                review_reason,
                confidence_score,
                json.dumps(policy_ids or []),
                now,
                now,
            ),
        )
        conn.commit()
    return get_human_review_item(case_id) or {}


def get_human_review_item(case_id: str) -> Optional[Dict[str, Any]]:
    _ensure_db_initialized()
    with _get_connection() as conn:
        row = conn.execute(
            """
            SELECT case_id, customer_id, status, draft_message, final_message, review_reason,
                   confidence_score, policy_ids_json, reviewer_note, created_at_utc, updated_at_utc
            FROM human_reviews
            WHERE case_id = ?
            """,
            (case_id,),
        ).fetchone()
    if not row:
        return None
    payload = dict(row)
    payload["policy_ids"] = json.loads(payload.pop("policy_ids_json") or "[]")
    return payload


def update_human_review_decision(
    *,
    case_id: str,
    action: str,
    edited_message: str | None = None,
    reviewer_note: str | None = None,
) -> Optional[Dict[str, Any]]:
    _ensure_db_initialized()
    existing = get_human_review_item(case_id)
    if not existing:
        return None

    action_normalized = action.strip().lower()
    if action_normalized not in {"approve", "edit", "reject"}:
        raise ValueError(f"Unsupported review action: {action}")

    if action_normalized == "approve":
        final_message = existing.get("draft_message")
        status = "approved"
    elif action_normalized == "edit":
        final_message = (edited_message or "").strip() or existing.get("draft_message")
        status = "edited"
    else:
        final_message = None
        status = "rejected"

    with _get_connection() as conn:
        conn.execute(
            """
            UPDATE human_reviews
            SET status = ?, final_message = ?, reviewer_note = ?, updated_at_utc = ?
            WHERE case_id = ?
            """,
            (status, final_message, reviewer_note, _utc_now(), case_id),
        )
        conn.commit()
    return get_human_review_item(case_id)


def upsert_onboarding_profile(
    *,
    customer_id: str,
    customer_name: str,
    product_type: str,
    onboarding_stage: str,
    missing_documents: List[str],
    risk_level: str,
) -> None:
    _ensure_db_initialized()
    with _get_connection() as conn:
        conn.execute(
            """
            INSERT INTO onboarding_profiles (
                customer_id, customer_name, product_type, onboarding_stage,
                missing_documents_json, risk_level, updated_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(customer_id) DO UPDATE SET
                customer_name = excluded.customer_name,
                product_type = excluded.product_type,
                onboarding_stage = excluded.onboarding_stage,
                missing_documents_json = excluded.missing_documents_json,
                risk_level = excluded.risk_level,
                updated_at_utc = excluded.updated_at_utc
            """,
            (
                customer_id,
                customer_name,
                product_type,
                onboarding_stage,
                json.dumps(missing_documents),
                risk_level,
                _utc_now(),
            ),
        )
        conn.commit()


def get_onboarding_profile(customer_id: str) -> Optional[Dict[str, Any]]:
    _ensure_db_initialized()
    with _get_connection() as conn:
        row = conn.execute(
            """
            SELECT customer_id, customer_name, product_type, onboarding_stage,
                   missing_documents_json, risk_level, updated_at_utc
            FROM onboarding_profiles
            WHERE customer_id = ?
            """,
            (customer_id,),
        ).fetchone()
    if not row:
        return None
    return {
        "customer_id": row["customer_id"],
        "customer_name": row["customer_name"],
        "product_type": row["product_type"],
        "onboarding_stage": row["onboarding_stage"],
        "missing_documents": json.loads(row["missing_documents_json"] or "[]"),
        "risk_level": row["risk_level"],
        "updated_at_utc": row["updated_at_utc"],
    }


def _utc_now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()

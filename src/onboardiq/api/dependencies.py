import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from onboardiq.config.settings import Settings
from onboardiq.graph.builder import build_onboardiq_graph
from onboardiq.services.auth_service import AuthService
from onboardiq.services.call_service import CallService
from onboardiq.services.notification_service import NotificationService
from onboardiq.services.rate_limiter import RateLimiterService
from onboardiq.services.speech_service import SpeechService
from onboardiq.services.voice_service import VoiceContextService

ENV_FILE_PATH = Path(__file__).resolve().parents[1] / ".env"
load_dotenv(dotenv_path=ENV_FILE_PATH)

@lru_cache
def get_settings() -> Settings:
    return Settings(
        app_name=os.getenv("APP_NAME", "OnboardIQ"),
        app_version=os.getenv("APP_VERSION", "0.1.0"),
        app_v1_prefix=os.getenv("APP_V1_PREFIX", "/api/v1"),
        jwt_secret_key=os.getenv("JWT_SECRET_KEY", "change-this-in-production"),
        jwt_algorithm=os.getenv("JWT_ALGORITHM", "HS256"),
        jwt_access_token_exp_minutes=int(os.getenv("JWT_ACCESS_TOKEN_EXP_MINUTES", "60")),
        jwt_refresh_token_exp_days=int(os.getenv("JWT_REFRESH_TOKEN_EXP_DAYS", "14")),
        jwt_refresh_secret_key=os.getenv("JWT_REFRESH_SECRET_KEY", "change-this-refresh-secret"),
        login_max_attempts=int(os.getenv("LOGIN_MAX_ATTEMPTS", "5")),
        login_window_seconds=int(os.getenv("LOGIN_WINDOW_SECONDS", "300")),
        enforce_auth=os.getenv("ENFORCE_AUTH", "true").lower() == "true",
        redis_url=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
        redis_prefix=os.getenv("REDIS_PREFIX", "onboardiq"),
        twilio_validate_webhook_signature=os.getenv(
            "TWILIO_VALIDATE_WEBHOOK_SIGNATURE", "true"
        ).lower()
        == "true",
        smtp_host=os.getenv("SMTP_HOST", ""),
        smtp_port=int(os.getenv("SMTP_PORT", "587")),
        smtp_username=os.getenv("SMTP_USERNAME", ""),
        smtp_password=os.getenv("SMTP_PASSWORD", ""),
        smtp_from_email=os.getenv("SMTP_FROM_EMAIL", ""),
        smtp_use_tls=os.getenv("SMTP_USE_TLS", "true").lower() == "true",
    )

@lru_cache
def get_onboardiq_graph():
    return build_onboardiq_graph()


@lru_cache
def get_voice_context_service() -> VoiceContextService:
    return VoiceContextService()


@lru_cache
def get_call_service() -> CallService:
    return CallService()


@lru_cache
def get_speech_service() -> SpeechService:
    return SpeechService(groq_api_key=os.getenv("GROQ_API_KEY"))


@lru_cache
def get_auth_service() -> AuthService:
    return AuthService()


@lru_cache
def get_rate_limiter() -> RateLimiterService:
    settings = get_settings()
    return RateLimiterService(
        redis_url=settings.redis_url,
        key_prefix=settings.redis_prefix,
    )


@lru_cache
def get_notification_service() -> NotificationService:
    settings = get_settings()
    return NotificationService(
        twilio_account_sid=os.getenv("TWILIO_ACCOUNT_SID"),
        twilio_auth_token=os.getenv("TWILIO_AUTH_TOKEN"),
        twilio_from_number=os.getenv("TWILIO_FROM_NUMBER"),
        smtp_host=settings.smtp_host,
        smtp_port=settings.smtp_port,
        smtp_username=settings.smtp_username,
        smtp_password=settings.smtp_password,
        smtp_from_email=settings.smtp_from_email,
        smtp_use_tls=settings.smtp_use_tls,
    )
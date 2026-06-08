from pydantic import BaseModel


class Settings(BaseModel):
    app_name: str = "OnboardIQ"
    app_version: str = "0.1.0"
    app_v1_prefix: str = "/api/v1"
    jwt_secret_key: str = "change-this-in-production"
    jwt_algorithm: str = "HS256"
    jwt_access_token_exp_minutes: int = 60
    jwt_refresh_token_exp_days: int = 14
    jwt_refresh_secret_key: str = "change-this-refresh-secret"
    login_max_attempts: int = 5
    login_window_seconds: int = 300
    enforce_auth: bool = True
    redis_url: str = "redis://localhost:6379/0"
    redis_prefix: str = "onboardiq"
    twilio_validate_webhook_signature: bool = True
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_use_tls: bool = True
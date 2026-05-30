from pydantic_settings import BaseSettings
from typing import Optional, List

class Settings(BaseSettings):
    APP_NAME: str = "ReconcileAI"
    ENV: str = "development"
    DEBUG: bool = False

    # Database
    DATABASE_URL: str = "postgresql://reconcile:reconcile@db:5432/reconcileai"
    REDIS_URL: str = "redis://redis:6379/0"

    # Security
    SECRET_KEY: str = "change-me-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    ENCRYPTION_KEY: Optional[str] = None  # For AES-256 field encryption

    # Plaid
    PLAID_CLIENT_ID: str = ""
    PLAID_SECRET: str = ""
    PLAID_ENV: str = "sandbox"  # sandbox, development, production

    # QuickBooks
    QBO_CLIENT_ID: str = ""
    QBO_CLIENT_SECRET: str = ""
    QBO_REDIRECT_URI: str = "http://localhost:8000/api/v1/auth/qbo/callback"
    QBO_ENV: str = "sandbox"

    # Xero
    XERO_CLIENT_ID: str = ""
    XERO_CLIENT_SECRET: str = ""
    XERO_REDIRECT_URI: str = "http://localhost:8000/api/v1/auth/xero/callback"

    # AI Matching
    AUTO_APPROVE_THRESHOLD: float = 0.90
    SUGGEST_THRESHOLD: float = 0.60
    DATE_TOLERANCE_DAYS: int = 5
    AMOUNT_TOLERANCE_PCT: float = 0.05
    AMOUNT_TOLERANCE_ABSOLUTE: float = 1.00

    # OpenAI (for Level 4 entity extraction)
    OPENAI_API_KEY: Optional[str] = None

    # NVIDIA NIM API (primary AI provider)
    NVIDIA_API_KEY: str = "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"
    NVIDIA_BASE_URL: str = "https://integrate.api.nvidia.com/v1"
    NVIDIA_MODEL: str = "meta/llama-3.1-8b-instruct"

    # Mistral API (secondary / fallback AI provider)
    MISTRAL_API_KEY: str = "JiQb4q1CFsYGoStvlLrEPHrZ68NPfxoZ"
    MISTRAL_BASE_URL: str = "https://api.mistral.ai/v1"
    MISTRAL_MODEL: str = "mistral-small-latest"

    # AI model selection: "nvidia" | "mistral" | "openai" | "ollama"
    AI_PROVIDER: str = "nvidia"

    # Legacy Ollama (local, no cost) — kept for offline fallback
    OLLAMA_BASE_URL: str = "http://ollama:11434/v1"
    AI_MODEL_NAME: str = "llama3"

    # White Label
    DEFAULT_PRIMARY_COLOR: str = "#2563eb"
    DEFAULT_LOGO_URL: Optional[str] = None

    # CORS — comma-separated list of allowed frontend origins
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:5173"

    # Email (SMTP fallback)
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    EMAIL_FROM: str = "noreply@reconcileai.com"

    # Email (SendGrid — preferred)
    SENDGRID_API_KEY: str = ""

    # Slack
    SLACK_WEBHOOK_URL: str = ""

    class Config:
        env_file = ".env"

settings = Settings()

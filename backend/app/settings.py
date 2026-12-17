"""Backend tuning options. Business rules and access checks stay in code."""

from decimal import Decimal
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

CAPSTONE_DIR = Path(__file__).resolve().parents[2]
SAMPLE_DIR = CAPSTONE_DIR / "data" / "samples"


class Settings(BaseSettings):
    # Resolve from this file so starting the API from frontend/ works too.
    model_config = SettingsConfigDict(
        env_file=CAPSTONE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    top_k: int = Field(3, ge=1, le=100)
    threshold: float = Field(0.7, ge=0, le=1, allow_inf_nan=False)
    safety_threshold: float = Field(0.6, ge=0, le=1, allow_inf_nan=False)
    safety_margin: float = Field(0.15, ge=0, le=1, allow_inf_nan=False)
    rrf_k: int = Field(60, ge=1, le=1000)
    vector_timeout_seconds: float = Field(5, gt=0, le=30)

    pinecone_api_key: SecretStr = Field(default=SecretStr(""), validation_alias="PINECONE_API_KEY", repr=False)
    pinecone_index: str = Field("ridedesk-policy", pattern=r"^[a-z0-9][a-z0-9-]{0,44}$")
    pinecone_tickets_index: str = Field("ridedesk-tickets", pattern=r"^[a-z0-9][a-z0-9-]{0,44}$")

    # A hosted call needs a key, a model and an explicit spend allowance.
    openai_api_key: SecretStr = Field(default=SecretStr(""),
                                      validation_alias="OPENAI_API_KEY",
                                      repr=False)
    openai_model: str = Field("", pattern=r"^[a-zA-Z0-9._:/-]{0,100}$")
    # Optional independent budget for intent classification in chat.
    chat_session_budget_usd: Decimal = Field(Decimal("0"), ge=0, le=100)
    chat_max_usd_per_million_tokens: Decimal = Field(Decimal("0"), ge=0, le=10000)
    local_slm_model: str = Field("", pattern=r"^[a-zA-Z0-9._:/-]{0,100}$")
    openai_session_budget_usd: Decimal = Field(Decimal("0"), ge=0, le=100)
    openai_max_usd_per_million_tokens: Decimal = Field(Decimal("0"), ge=0, le=10000)
    generation_timeout_seconds: float = Field(4, gt=0, le=8)
    openai_timeout_seconds: float = Field(2, gt=0, le=4)
    incident_analysis_max_output_tokens: int = Field(160, ge=64, le=256)
    generation_max_output_tokens: int = Field(64, ge=16, le=256)

    @property
    def search_candidates(self) -> int:
        # Give each branch extra matches to consider before rank fusion.
        return self.top_k * 4


# Environment variables take precedence over the optional local file.
settings = Settings()


class PaymentSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=CAPSTONE_DIR / ".env", extra="ignore", hide_input_in_errors=True)

    token_key: SecretStr = Field(SecretStr(""), validation_alias="COPILOT_PAYMENT_TOKEN_KEY", repr=False)


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=CAPSTONE_DIR / ".env", env_file_encoding="utf-8",
                                      case_sensitive=True, env_ignore_empty=True, extra="ignore")

    database_path: Path = Field(Path(".runtime/copilot.sqlite3"), validation_alias="COPILOT_DB_PATH")


class SeedPasswords(BaseSettings):
    """The setup command reads credentials from the environment or the private local file."""

    model_config = SettingsConfigDict(
        env_file=CAPSTONE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
        hide_input_in_errors=True,
    )

    support: SecretStr = Field(default=SecretStr(""), alias="COPILOT_SUPPORT_PASSWORD", repr=False)
    admin: SecretStr = Field(default=SecretStr(""), alias="COPILOT_ADMIN_PASSWORD", repr=False)
    rider: SecretStr = Field(default=SecretStr(""), alias="COPILOT_RIDER_PASSWORD", repr=False)
    driver: SecretStr = Field(default=SecretStr(""), alias="COPILOT_DRIVER_PASSWORD", repr=False)

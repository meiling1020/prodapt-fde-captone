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
        env_prefix="RHC_",
        extra="ignore",
        hide_input_in_errors=True,
    )

    search_top_k: int = Field(5, ge=1, le=100)
    policy_top_k: int = Field(2, ge=1, le=100)
    rrf_k: int = Field(60, ge=1, le=1000)
    vector_timeout_seconds: float = Field(5, gt=0, le=30)

    pinecone_api_key: SecretStr = Field(default=SecretStr(""), validation_alias="PINECONE_API_KEY", repr=False)
    pinecone_index: str = Field("ridedesk-policy", pattern=r"^[a-z0-9][a-z0-9-]{0,44}$")

    # A hosted call needs a key, a model and an explicit spend allowance.
    openai_api_key: SecretStr = Field(default=SecretStr(""),
                                      validation_alias="OPENAI_API_KEY",
                                      repr=False)
    openai_model: str = Field("", pattern=r"^[a-zA-Z0-9._:/-]{0,100}$")
    local_slm_model: str = Field("", pattern=r"^[a-zA-Z0-9._:/-]{0,100}$")
    reply_local_slm_model: str = Field("", pattern=r"^[a-zA-Z0-9._:/-]{0,100}$")
    openai_session_budget_usd: Decimal = Field(Decimal("0"), ge=0, le=100)
    openai_max_usd_per_million_tokens: Decimal = Field(Decimal("0"), ge=0, le=10000)
    generation_timeout_seconds: float = Field(4, gt=0, le=8)
    openai_timeout_seconds: float = Field(2, gt=0, le=4)
    generation_max_output_tokens: int = Field(64, ge=16, le=256)

    @property
    def search_candidates(self) -> int:
        # Give each branch extra matches to consider before rank fusion.
        return self.search_top_k * 4


# Environment variables take precedence over the optional local file.
settings = Settings()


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

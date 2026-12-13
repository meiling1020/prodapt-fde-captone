"""Backend tuning options. Business rules and access checks stay in code."""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Resolve from this file so starting the API from frontend/ works too.
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        env_prefix="RHC_",
        extra="ignore",
        hide_input_in_errors=True,
    )

    search_top_k: int = Field(5, ge=1, le=100)
    policy_top_k: int = Field(2, ge=1, le=100)
    rrf_k: int = Field(60, ge=1, le=1000)
    vector_timeout_seconds: float = Field(5, gt=0, le=30)

    # Generation is optional. RHC-017 will use the selected provider models.
    openai_model: str = ""
    local_slm_model: str = ""

    @property
    def search_candidates(self) -> int:
        # Give each branch extra matches to consider before rank fusion.
        return self.search_top_k * 4


# Environment variables take precedence over the optional local file.
settings = Settings()

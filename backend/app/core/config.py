"""Settings. The only place that reads the environment."""

from decimal import Decimal
from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # openai, anthropic, google_genai, groq (LangChain), llamaindex:openai, or custom.
    model_provider: str = "openai"
    model_name: str = "gpt-6-luna"
    # Secrets: loaded from the environment only, masked in repr and logs, never given a value here.
    model_api_key: SecretStr = SecretStr("")
    # Each provider's own variable, so that it also works from backend/.env without Docker.
    openai_api_key: SecretStr = SecretStr("")
    anthropic_api_key: SecretStr = SecretStr("")
    google_api_key: SecretStr = SecretStr("")  # also used by the gemini PDF reader
    groq_api_key: SecretStr = SecretStr("")
    # Who reads a PDF: docling (on this machine) or gemini.
    ocr_provider: str = "docling"
    ocr_model_name: str = "gemini-3.5-flash-lite"
    # The first Docling run downloads its models, so this is longer than the model timeout.
    ocr_timeout_seconds: float = 180
    # Used with MODEL_PROVIDER=custom: your own model function, as "module:function".
    model_factory: str = ""
    model_timeout_seconds: float = 60
    # The largest difference the amount rules accept.
    amount_tolerance: Decimal = Decimal("0.01")


@lru_cache
def get_settings() -> Settings:
    return Settings()

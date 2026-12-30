from decimal import Decimal
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration comes from environment variables (see .env.example)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    test_database_url: str | None = None

    jwt_secret: str = Field(min_length=16)
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720
    cookie_secure: bool = False

    app_timezone: str = "Asia/Jerusalem"
    cors_origins: str = "http://localhost:5173"

    storage_dir: str = "/app/storage"
    menu_templates_dir: str = "/menu_templates"

    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-opus-5-5"

    default_vat_percent: Decimal = Decimal(18)  # when an invoice doesn't print the rate
    # Suggested menu price = cost before VAT x this, until enough wines have a cost and a price.
    default_markup: Decimal = Decimal(3)
    glasses_per_bottle: Decimal = Field(default=Decimal(5), gt=0)  # of 750 ml

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]

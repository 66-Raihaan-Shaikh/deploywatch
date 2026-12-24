from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "DeployWatch API"
    database_url: str = "postgresql+psycopg://deploywatch:deploywatch@localhost:5432/deploywatch"
    monitoring_enabled: bool = False
    monitoring_allowed_hosts: str = ""
    monitoring_scheduler_enabled: bool = False
    monitoring_scheduler_poll_seconds: int = Field(default=5, ge=1, le=60)
    monitoring_result_retention_days: int = Field(default=30, ge=1, le=3650)

    model_config = SettingsConfigDict(env_file=".env", env_prefix="", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()

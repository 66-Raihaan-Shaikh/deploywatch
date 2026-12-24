from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "DeployWatch API"
    database_url: str = "postgresql+psycopg://deploywatch:deploywatch@localhost:5432/deploywatch"
    monitoring_enabled: bool = False
    monitoring_allowed_hosts: str = ""

    model_config = SettingsConfigDict(env_file=".env", env_prefix="", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()

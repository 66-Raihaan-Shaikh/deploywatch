from functools import lru_cache

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "DeployWatch API"
    database_url: str = "postgresql+psycopg://deploywatch:deploywatch@localhost:5432/deploywatch"
    monitoring_enabled: bool = False
    monitoring_allowed_hosts: str = ""
    monitoring_scheduler_enabled: bool = False
    monitoring_scheduler_poll_seconds: int = Field(default=5, ge=1, le=60)
    monitoring_result_retention_days: int = Field(default=30, ge=1, le=3650)
    demo_mode: bool = False
    demo_seed: bool = False

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        if value.startswith("postgres://"):
            return "postgresql+psycopg://" + value[len("postgres://"):]
        if value.startswith("postgresql://"):
            return "postgresql+psycopg://" + value[len("postgresql://"):]
        return value

    @model_validator(mode="after")
    def validate_demo(self):
        if self.demo_mode and (self.monitoring_enabled or self.monitoring_scheduler_enabled or self.monitoring_allowed_hosts.strip()):
            raise ValueError("Demo mode requires monitoring, scheduling and the allowlist to be disabled")
        if self.demo_seed and not self.demo_mode:
            raise ValueError("Demo seeding requires demo mode")
        return self

    model_config = SettingsConfigDict(env_file=".env", env_prefix="", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()

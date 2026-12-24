import ipaddress
import re
from datetime import datetime, timezone
from enum import Enum
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Environment(str, Enum):
    production = "production"
    staging = "staging"
    development = "development"
    other = "other"


def validate_target(value: str) -> str:
    if value != value.strip() or any(ord(c) <= 32 or ord(c) == 127 or c == "\\" for c in value):
        raise ValueError("URL contains invalid characters")
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
        port = parsed.port
    except ValueError:
        raise ValueError("Invalid URL host or port") from None
    if parsed.scheme not in ("http", "https") or not parsed.netloc or not host or parsed.username is not None or parsed.password is not None:
        raise ValueError("URL must be HTTP or HTTPS without credentials")
    if port is not None and not 1 <= port <= 65535:
        raise ValueError("Invalid URL port")
    if "%" in host or host.endswith(".") or len(host) > 253:
        raise ValueError("Invalid or ambiguous URL host")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        if not re.fullmatch(r"[A-Za-z0-9.-]+", host) or not all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label) for label in host.split(".")):
            raise ValueError("Invalid URL host") from None
        if "." not in host or host.lower().endswith((".localhost", ".local", ".internal")) or all(c in "0123456789abcdefABCDEFxX." for c in host):
            raise ValueError("Local or ambiguous URL host is not allowed") from None
    else:
        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
            address = address.ipv4_mapped
        if not address.is_global or address.is_multicast or address.is_reserved:
            raise ValueError("Non-public IP addresses are not allowed")
    return value


class ServiceFields(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    target_url: str = Field(min_length=1, max_length=2048)
    environment: Environment = Environment.other
    check_interval_seconds: int = Field(default=60, ge=30, le=3600, strict=True)
    request_timeout_seconds: int = Field(default=10, ge=1, le=30, strict=True)
    expected_status_code: int = Field(default=200, ge=100, le=599, strict=True)
    is_active: bool = True

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("target_url")
    @classmethod
    def target_is_safe(cls, value: str) -> str:
        return validate_target(value)

    @model_validator(mode="after")
    def timeout_is_shorter(self):
        if self.request_timeout_seconds >= self.check_interval_seconds:
            raise ValueError("Request timeout must be less than check interval")
        return self


class ServiceCreate(ServiceFields):
    pass


class ServiceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    target_url: str | None = Field(default=None, min_length=1, max_length=2048)
    environment: Environment | None = None
    check_interval_seconds: int | None = Field(default=None, ge=30, le=3600, strict=True)
    request_timeout_seconds: int | None = Field(default=None, ge=1, le=30, strict=True)
    expected_status_code: int | None = Field(default=None, ge=100, le=599, strict=True)
    is_active: bool | None = None

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("target_url")
    @classmethod
    def target_is_safe(cls, value):
        return validate_target(value) if value is not None else value

    @model_validator(mode="after")
    def reject_nulls(self):
        for field in self.model_fields_set - {"description"}:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class ServiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str | None
    target_url: str
    environment: Environment
    check_interval_seconds: int
    request_timeout_seconds: int
    expected_status_code: int
    is_active: bool
    created_at: datetime
    updated_at: datetime
    monitoring_status: Literal["unknown", "up", "down", "paused"] = "unknown"
    latest_check_outcome: str | None = None
    latest_check_is_current: bool | None = None
    last_checked_at: datetime | None = None
    last_response_time_ms: float | None = None
    last_http_status_code: int | None = None
    last_error_category: str | None = None
    last_observed_at: datetime | None = None
    monitoring_is_stale: bool | None = None

    @field_validator("created_at", "updated_at", "last_checked_at", "last_observed_at")
    @classmethod
    def utc_timestamp(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


class ServiceList(BaseModel):
    items: list[ServiceResponse]
    total: int
    limit: int
    offset: int

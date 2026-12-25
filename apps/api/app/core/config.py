from pathlib import Path

from pydantic import HttpUrl, PositiveInt, PostgresDsn, RedisDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[4] / ".env",
        extra="ignore",
        env_ignore_empty=True,
        hide_input_in_errors=True,
    )
    database_url: PostgresDsn
    redis_url: RedisDsn
    web_origin: HttpUrl
    s3_endpoint_url: HttpUrl
    s3_region: str
    s3_bucket: str
    s3_access_key_id: SecretStr
    s3_secret_access_key: SecretStr
    max_upload_bytes: PositiveInt
    max_media_duration_seconds: PositiveInt
    max_frame_pixels: PositiveInt
    media_timeout_seconds: PositiveInt
    media_worker_concurrency: PositiveInt
    supabase_jwt_issuer: str | None = None
    supabase_jwks_url: HttpUrl | None = None
    supabase_jwt_audience: str = "authenticated"
    sarvam_api_key: SecretStr | None = None

    @model_validator(mode="after")
    def validate_urls(self):
        if self.database_url.scheme != "postgresql+psycopg":
            raise ValueError("Use postgresql+psycopg")
        if bool(self.supabase_jwt_issuer) != bool(self.supabase_jwks_url):
            raise ValueError("Configure both Supabase issuer and JWKS")
        if (
            self.supabase_jwks_url
            and str(self.supabase_jwks_url) != f"{self.supabase_jwt_issuer}/.well-known/jwks.json"
        ):
            raise ValueError("JWKS must match issuer")
        if self.supabase_jwks_url and self.supabase_jwks_url.scheme != "https":
            raise ValueError("Use HTTPS for Supabase")
        return self


settings = Settings()

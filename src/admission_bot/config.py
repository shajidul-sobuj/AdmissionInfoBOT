from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

QUIET_FROM, QUIET_UNTIL = 23, 7  # local hours in which only news that cannot wait goes out


class Settings(BaseSettings):
    """All configuration comes from environment variables (or a local .env file).

    Secrets are SecretStr so they never show up in logs or reprs.
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "sqlite:///./local.db"

    telegram_bot_token: SecretStr | None = None
    telegram_channel_id: str | None = None  # e.g. "@my_channel" or "-100123..."
    telegram_admin_user_id: int | None = None
    # Post footer: "🎓 <channel_name>" linking to the channel (t.me/<id> when the id is an @username).
    channel_name: str = "Admission Info Lagbe"
    channel_url: str | None = None
    # The students' website: the "details" button of a post opens the university's page there.
    public_site_url: str | None = "https://admission-info-bot.vercel.app"

    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-flash-latest"
    gemini_fallback_model: str | None = "gemini-flash-lite-latest"
    groq_api_key: SecretStr | None = None
    groq_model: str = "openai/gpt-oss-120b"

    supabase_url: str | None = None
    supabase_service_key: SecretStr | None = None
    storage_bucket: str = "documents"

    # Bearer secret for POST /run when the workers are hosted behind `admission-bot serve`.
    run_secret: SecretStr | None = None

    posts_per_hour: int = Field(default=8, ge=1)
    posts_per_day: int = Field(default=8, ge=1)  # results and the daily calendar posts always go
    approval_realert_hours: int = Field(default=2, ge=1)
    approval_expire_days: int = Field(default=7, ge=1)

    llm_max_calls_per_run: int = Field(default=15, ge=0)
    # Old notices found when a source was added never become posts; keep most of the daily quota for new ones.
    llm_baseline_calls_per_run: int = Field(default=5, ge=0)
    auto_post_min_confidence: float = Field(default=0.8, ge=0, le=1)
    max_items_per_source: int = Field(default=30, ge=1)
    digest_hour: int = Field(default=20, ge=0, le=23)
    source_fail_alert_threshold: int = 3
    # Free-plan limits used by the health agent to show how full storage and the database are.
    storage_limit_mb: int = Field(default=1024, ge=1)
    db_limit_mb: int = Field(default=500, ge=1)
    timezone: str = "Asia/Dhaka"
    http_timeout_seconds: float = 25.0
    max_download_bytes: int = Field(default=20_000_000, ge=1)

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def channel_link(self) -> str | None:
        if self.channel_url:
            return self.channel_url
        cid = (self.telegram_channel_id or "").strip()
        return f"https://t.me/{cid[1:]}" if cid.startswith("@") and len(cid) > 1 else None

    @property
    def telegram_enabled(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_channel_id and self.telegram_admin_user_id)


@lru_cache
def get_settings() -> Settings:
    return Settings()

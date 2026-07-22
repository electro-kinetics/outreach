"""Configuration management for the outreach system."""

from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # AI Configuration
    anthropic_api_key: str = Field(default="")

    # Gojiberry Connector
    gojiberry_api_key: str = Field(default="")
    gojiberry_api_url: str = Field(default="https://api.gojiberry.ai")
    gojiberry_act_as_user_id: Optional[str] = Field(default=None)

    # Email Configuration
    smtp_host: str = Field(default="smtp.gmail.com")
    smtp_port: int = Field(default=587)
    smtp_username: str = Field(default="")
    smtp_password: str = Field(default="")
    smtp_from_name: str = Field(default="")
    smtp_from_email: str = Field(default="")
    smtp_use_tls: bool = Field(default=True)

    # Outreach Settings
    daily_send_limit: int = Field(default=50)
    batch_size: int = Field(default=10)
    delay_between_emails_sec: int = Field(default=30)
    delay_between_batches_sec: int = Field(default=300)

    # Company Info
    company_name: str = Field(default="")
    company_description: str = Field(default="")
    your_name: str = Field(default="")
    your_title: str = Field(default="")
    calendar_link: Optional[str] = Field(default=None)
    signup_link: Optional[str] = Field(default=None)

    # Paths
    data_dir: Path = Field(default=Path("data"))
    logs_dir: Path = Field(default=Path("logs"))
    db_path: Path = Field(default=Path("data/outreach.db"))

    def get_sender_signature(self) -> str:
        """Generate email signature."""
        parts = [self.your_name]
        if self.your_title:
            parts.append(self.your_title)
        if self.company_name:
            parts.append(self.company_name)
        return "\n".join(parts)


# Global settings instance
settings = Settings()

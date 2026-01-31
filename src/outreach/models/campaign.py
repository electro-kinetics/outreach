"""Campaign model for multi-step outreach sequences."""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class StepTrigger(str, Enum):
    """What triggers the next step in a campaign."""

    TIME_DELAY = "time_delay"  # Wait X days after previous step
    NO_REPLY = "no_reply"  # If they haven't replied
    REPLY = "reply"  # When they reply
    OPENED = "opened"  # When they open the email
    CLICKED = "clicked"  # When they click a link


class CampaignStep(BaseModel):
    """A single step in a campaign sequence."""

    step_number: int
    name: str
    description: Optional[str] = None

    # Timing
    trigger: StepTrigger = StepTrigger.TIME_DELAY
    delay_days: int = 3  # Days to wait before this step

    # Message configuration
    subject_template: str
    body_template: str  # Jinja2 template
    use_ai_personalization: bool = True

    # Conditions
    skip_if_replied: bool = True
    skip_if_converted: bool = True

    # A/B testing
    variants: list[dict] = Field(default_factory=list)


class Campaign(BaseModel):
    """A multi-step outreach campaign."""

    id: str = Field(default_factory=lambda: datetime.now().strftime("%Y%m%d%H%M%S%f"))
    name: str
    description: Optional[str] = None

    # Target audience
    target_industries: list[str] = Field(default_factory=list)
    target_titles: list[str] = Field(default_factory=list)
    target_company_sizes: list[str] = Field(default_factory=list)

    # Campaign sequence
    steps: list[CampaignStep] = Field(default_factory=list)

    # Settings
    is_active: bool = True
    daily_limit: int = 50
    respect_timezone: bool = True
    send_window_start: int = 9  # 9 AM
    send_window_end: int = 17  # 5 PM

    # AI configuration
    tone: str = "professional"  # professional, casual, friendly
    value_proposition: str = ""
    key_benefits: list[str] = Field(default_factory=list)
    common_objections: dict[str, str] = Field(default_factory=dict)

    # Stats
    contacts_enrolled: int = 0
    emails_sent: int = 0
    replies_received: int = 0
    conversions: int = 0

    # Metadata
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    @property
    def reply_rate(self) -> float:
        """Calculate reply rate percentage."""
        if self.emails_sent == 0:
            return 0.0
        return (self.replies_received / self.emails_sent) * 100

    @property
    def conversion_rate(self) -> float:
        """Calculate conversion rate percentage."""
        if self.emails_sent == 0:
            return 0.0
        return (self.conversions / self.emails_sent) * 100

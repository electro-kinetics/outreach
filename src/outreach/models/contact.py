"""Contact model for managing outreach targets."""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, EmailStr, Field


class ContactStatus(str, Enum):
    """Status of a contact in the outreach pipeline."""

    NEW = "new"  # Just imported, not contacted yet
    QUEUED = "queued"  # Ready for outreach
    CONTACTED = "contacted"  # Initial message sent
    REPLIED = "replied"  # Contact responded
    INTERESTED = "interested"  # Shows interest, needs follow-up
    CONVERTED = "converted"  # Signed up / became client
    NOT_INTERESTED = "not_interested"  # Declined
    BOUNCED = "bounced"  # Email bounced
    UNSUBSCRIBED = "unsubscribed"  # Opted out


class Contact(BaseModel):
    """Represents a contact for outreach."""

    id: str = Field(default_factory=lambda: datetime.now().strftime("%Y%m%d%H%M%S%f"))
    email: EmailStr
    first_name: str
    last_name: str
    title: Optional[str] = None
    company_id: Optional[str] = None
    company_name: Optional[str] = None
    linkedin_url: Optional[str] = None
    phone: Optional[str] = None

    # Personalization data
    industry: Optional[str] = None
    company_size: Optional[str] = None
    location: Optional[str] = None
    pain_points: Optional[list[str]] = None
    interests: Optional[list[str]] = None
    notes: Optional[str] = None

    # Outreach tracking
    status: ContactStatus = ContactStatus.NEW
    last_contacted: Optional[datetime] = None
    next_followup: Optional[datetime] = None
    messages_sent: int = 0
    messages_received: int = 0
    campaign_id: Optional[str] = None
    current_step: int = 0

    # Metadata
    source: Optional[str] = None  # Where the contact came from
    tags: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    @property
    def full_name(self) -> str:
        """Return full name of contact."""
        return f"{self.first_name} {self.last_name}"

    def can_contact(self) -> bool:
        """Check if contact can be reached out to."""
        return self.status in [
            ContactStatus.NEW,
            ContactStatus.QUEUED,
            ContactStatus.CONTACTED,
            ContactStatus.REPLIED,
            ContactStatus.INTERESTED,
        ]

    def needs_followup(self) -> bool:
        """Check if contact needs a follow-up."""
        if self.next_followup and datetime.now() >= self.next_followup:
            return True
        return self.status in [ContactStatus.INTERESTED, ContactStatus.REPLIED]

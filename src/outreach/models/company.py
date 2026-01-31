"""Company model for B2B outreach targeting."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, HttpUrl


class Company(BaseModel):
    """Represents a target company for outreach."""

    id: str = Field(default_factory=lambda: datetime.now().strftime("%Y%m%d%H%M%S%f"))
    name: str
    domain: Optional[str] = None
    website: Optional[HttpUrl] = None
    linkedin_url: Optional[str] = None

    # Company details
    industry: Optional[str] = None
    size: Optional[str] = None  # e.g., "1-10", "11-50", "51-200", etc.
    employee_count: Optional[int] = None
    revenue: Optional[str] = None
    founded_year: Optional[int] = None
    location: Optional[str] = None
    headquarters: Optional[str] = None

    # Business intelligence
    description: Optional[str] = None
    technologies: list[str] = Field(default_factory=list)
    pain_points: list[str] = Field(default_factory=list)
    recent_news: list[str] = Field(default_factory=list)
    competitors: list[str] = Field(default_factory=list)

    # Outreach context
    why_target: Optional[str] = None  # Why this company is a good fit
    value_proposition: Optional[str] = None  # Custom value prop for this company
    decision_makers: list[str] = Field(default_factory=list)  # Contact IDs

    # Metadata
    tags: list[str] = Field(default_factory=list)
    notes: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    def get_personalization_context(self) -> dict:
        """Get context for AI personalization."""
        return {
            "company_name": self.name,
            "industry": self.industry,
            "size": self.size,
            "description": self.description,
            "technologies": self.technologies,
            "pain_points": self.pain_points,
            "recent_news": self.recent_news,
            "why_target": self.why_target,
            "value_proposition": self.value_proposition,
        }

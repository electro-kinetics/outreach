"""Conversation and message models for tracking outreach threads."""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class MessageType(str, Enum):
    """Type of message in a conversation."""

    OUTBOUND = "outbound"  # We sent it
    INBOUND = "inbound"  # They replied
    SYSTEM = "system"  # System notes (bounces, etc.)


class Message(BaseModel):
    """A single message in a conversation."""

    id: str = Field(default_factory=lambda: datetime.now().strftime("%Y%m%d%H%M%S%f"))
    conversation_id: str
    message_type: MessageType
    subject: Optional[str] = None
    body: str
    html_body: Optional[str] = None

    # Email metadata
    from_email: Optional[str] = None
    to_email: Optional[str] = None
    cc: list[str] = Field(default_factory=list)
    message_id: Optional[str] = None  # Email Message-ID header
    in_reply_to: Optional[str] = None  # Threading

    # AI analysis (for inbound messages)
    sentiment: Optional[str] = None  # positive, negative, neutral
    intent: Optional[str] = None  # interested, not_interested, question, objection
    key_points: list[str] = Field(default_factory=list)
    suggested_response: Optional[str] = None

    # Tracking
    sent_at: Optional[datetime] = None
    received_at: Optional[datetime] = None
    opened_at: Optional[datetime] = None
    clicked_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.now)


class Conversation(BaseModel):
    """A conversation thread with a contact."""

    id: str = Field(default_factory=lambda: datetime.now().strftime("%Y%m%d%H%M%S%f"))
    contact_id: str
    contact_email: str
    campaign_id: Optional[str] = None

    # Thread info
    subject: str
    messages: list[Message] = Field(default_factory=list)

    # Status
    is_active: bool = True
    last_message_type: Optional[MessageType] = None
    last_message_at: Optional[datetime] = None
    awaiting_reply: bool = False

    # AI context
    conversation_summary: Optional[str] = None
    next_action: Optional[str] = None
    priority: int = 0  # Higher = more important

    # Metadata
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    def add_message(self, message: Message) -> None:
        """Add a message to the conversation."""
        message.conversation_id = self.id
        self.messages.append(message)
        self.last_message_type = message.message_type
        self.last_message_at = message.sent_at or message.received_at or datetime.now()
        self.awaiting_reply = message.message_type == MessageType.OUTBOUND
        self.updated_at = datetime.now()

    def get_thread_context(self) -> str:
        """Get conversation history for AI context."""
        context_parts = []
        for msg in self.messages[-5:]:  # Last 5 messages for context
            direction = "You" if msg.message_type == MessageType.OUTBOUND else "Them"
            context_parts.append(f"{direction}: {msg.body}")
        return "\n\n".join(context_parts)

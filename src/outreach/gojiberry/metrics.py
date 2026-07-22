"""Pure metric helpers over a contact's ``campaignStatus``.

Gojiberry drives campaign membership through lists, and records per-step
progress on each contact in ``campaignStatus`` — an array of records shaped like
``{"type": "message", "state": "answered"}``. These helpers turn that raw array
into the booleans the dashboard aggregates.

Definitions follow the Gojiberry connector docs:

- A contact **replied** when any ``campaignStatus`` entry has a ``type`` in
  {message, voiceMessage, email} and ``state == "answered"``.
- A contact **accepted a connection** when an invitation/connection step reached
  the ``accepted`` (or ``answered``) state.

``campaignStatus`` may legitimately be ``None`` (leads sourced but not yet
started), so every helper tolerates missing/empty input.
"""

from __future__ import annotations

from typing import Any, Optional

REPLY_TYPES = frozenset({"message", "voiceMessage", "email"})
REPLY_STATES = frozenset({"answered"})

CONNECTION_TYPES = frozenset({"invitation", "connection"})
ACCEPTED_STATES = frozenset({"accepted", "answered"})

# States that indicate an outreach step actually went out.
SENT_STATES = frozenset({"sent", "delivered", "answered", "accepted", "opened"})


def _entries(campaign_status: Any) -> list[dict]:
    if not campaign_status:
        return []
    if isinstance(campaign_status, list):
        return [e for e in campaign_status if isinstance(e, dict)]
    return []


def _matches(entry: dict, types: frozenset, states: frozenset) -> bool:
    return entry.get("type") in types and entry.get("state") in states


def has_reply(campaign_status: Any) -> bool:
    """True if the contact answered a message/email/voice step."""
    return any(_matches(e, REPLY_TYPES, REPLY_STATES) for e in _entries(campaign_status))


def has_accepted_connection(campaign_status: Any) -> bool:
    """True if the contact accepted a connection invitation."""
    return any(
        _matches(e, CONNECTION_TYPES, ACCEPTED_STATES)
        for e in _entries(campaign_status)
    )


def was_invited(campaign_status: Any) -> bool:
    """True if a connection invitation was sent (regardless of acceptance)."""
    return any(
        e.get("type") in CONNECTION_TYPES and e.get("state") in (SENT_STATES | ACCEPTED_STATES)
        for e in _entries(campaign_status)
    )


def was_contacted(campaign_status: Any) -> bool:
    """True if any outreach message/email step was actually sent."""
    return any(
        e.get("type") in REPLY_TYPES and e.get("state") in SENT_STATES
        for e in _entries(campaign_status)
    )


def rate(numerator: int, denominator: int) -> float:
    """Percentage, guarded against divide-by-zero."""
    if denominator <= 0:
        return 0.0
    return round(100.0 * numerator / denominator, 1)


def is_started(contact: dict) -> bool:
    """Whether the contact has actually entered the campaign sequence."""
    if contact.get("hasStartedCampaign"):
        return True
    return bool(_entries(contact.get("campaignStatus")))


def contact_intent(contact: dict) -> Optional[str]:
    return contact.get("intent_type") or None

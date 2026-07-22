"""Inbox triage assistant.

Surfaces the unibox threads that need a human — interested and/or unread — ranks
them, and drafts a reply for each. Reply drafting is pluggable: the default is a
dependency-free template drafter, but any callable ``(thread, messages) -> str``
can be supplied (e.g. an LLM-backed drafter).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable, Optional

from outreach.gojiberry.client import GojiberryClient

logger = logging.getLogger(__name__)

# A drafter takes the thread dict and its (optional) messages, returns reply text.
ReplyDrafter = Callable[[dict, list[dict]], str]


@dataclass
class TriageItem:
    """One thread surfaced for attention, with a priority score and draft."""

    thread_id: int
    attendee: str
    seat_id: Optional[int]
    last_message: str
    last_message_date: Optional[str]
    interested: Optional[bool]
    seen: bool
    priority: int = 0
    reasons: list[str] = field(default_factory=list)
    draft_reply: Optional[str] = None
    contact_id: Optional[int] = None

    def to_dict(self) -> dict:
        return {
            "thread_id": self.thread_id,
            "attendee": self.attendee,
            "seat_id": self.seat_id,
            "last_message": self.last_message,
            "last_message_date": self.last_message_date,
            "interested": self.interested,
            "seen": self.seen,
            "priority": self.priority,
            "reasons": self.reasons,
            "draft_reply": self.draft_reply,
            "contact_id": self.contact_id,
        }


def _first_name(full_name: str) -> str:
    return (full_name or "there").strip().split(" ")[0] or "there"


def template_reply_drafter(thread: dict, messages: list[dict]) -> str:
    """A safe, deterministic default draft.

    Prefers Gojiberry's own ``aiGeneratedReply`` when present; otherwise produces
    a short, friendly acknowledgement the user can edit before sending.
    """
    existing = thread.get("aiGeneratedReply")
    if existing:
        return existing.strip()

    name = _first_name(thread.get("attendeeFullName", ""))
    if thread.get("interested"):
        return (
            f"Hi {name}, thanks for the reply — glad this is relevant! "
            "Would you be open to a quick 15-minute call this week to walk through it? "
            "Happy to work around your schedule."
        )
    return (
        f"Hi {name}, thanks for getting back to me. "
        "Let me know if it'd be helpful to share a bit more or find time to chat — "
        "no pressure either way."
    )


class InboxTriage:
    """Surface interested/unread threads and draft replies for them."""

    def __init__(
        self,
        client: GojiberryClient,
        reply_drafter: Optional[ReplyDrafter] = None,
    ):
        self.client = client
        self.reply_drafter = reply_drafter or template_reply_drafter

    def _score(self, thread: dict) -> tuple[int, list[str]]:
        priority = 0
        reasons: list[str] = []
        if thread.get("interested") is True:
            priority += 100
            reasons.append("marked interested")
        if not thread.get("seen", True):
            priority += 40
            reasons.append("unread")
        if thread.get("interested") is None and not thread.get("seen", True):
            reasons.append("needs review")
        # Nudge threads Gojiberry already drafted a reply for slightly higher.
        if thread.get("aiGeneratedReply"):
            priority += 5
        return priority, reasons

    def _collect(
        self,
        *,
        interested: Optional[bool],
        seen: Optional[bool],
        seat_id: Optional[int],
        limit: int,
    ) -> list[dict]:
        threads: list[dict] = []
        page = 1
        page_size = min(100, max(1, limit))
        while len(threads) < limit:
            payload = self.client.list_unibox_threads(
                seat_id=seat_id,
                interested=interested,
                seen=seen,
                page=page,
                limit=page_size,
                order="DESC",
            )
            batch = payload.get("data", []) or []
            if not batch:
                break
            threads.extend(batch)
            total_pages = payload.get("totalPages")
            if total_pages is not None and page >= total_pages:
                break
            page += 1
        return threads[:limit]

    def surface(
        self,
        *,
        seat_id: Optional[int] = None,
        limit: int = 25,
        include_unread: bool = True,
        include_interested: bool = True,
    ) -> list[TriageItem]:
        """Return prioritised threads. Interested and unread are merged/de-duped."""
        collected: dict[int, dict] = {}

        if include_interested:
            for t in self._collect(
                interested=True, seen=None, seat_id=seat_id, limit=limit
            ):
                collected[t["id"]] = t
        if include_unread:
            for t in self._collect(
                interested=None, seen=False, seat_id=seat_id, limit=limit
            ):
                collected.setdefault(t["id"], t)

        items: list[TriageItem] = []
        for thread in collected.values():
            priority, reasons = self._score(thread)
            items.append(
                TriageItem(
                    thread_id=thread["id"],
                    attendee=thread.get("attendeeFullName", "Unknown"),
                    seat_id=thread.get("seatId"),
                    last_message=(thread.get("lastMessage") or "").strip(),
                    last_message_date=thread.get("lastMessageDate"),
                    interested=thread.get("interested"),
                    seen=bool(thread.get("seen", True)),
                    priority=priority,
                    reasons=reasons,
                    contact_id=thread.get("contactId"),
                )
            )

        items.sort(
            key=lambda i: (i.priority, i.last_message_date or ""), reverse=True
        )
        return items[:limit]

    def draft_replies(
        self, items: list[TriageItem], *, fetch_messages: bool = False
    ) -> list[TriageItem]:
        """Populate ``draft_reply`` on each item (in place, and returned)."""
        for item in items:
            messages: list[dict] = []
            if fetch_messages:
                try:
                    payload = self.client.get_unibox_thread_messages(item.thread_id)
                    messages = payload.get("data", []) or []
                except Exception as exc:
                    logger.warning("Could not fetch messages for %s: %s", item.thread_id, exc)
            thread_view = {
                "id": item.thread_id,
                "attendeeFullName": item.attendee,
                "interested": item.interested,
                "lastMessage": item.last_message,
                "aiGeneratedReply": None,
            }
            try:
                item.draft_reply = self.reply_drafter(thread_view, messages)
            except Exception as exc:
                logger.warning("Reply drafting failed for %s: %s", item.thread_id, exc)
                item.draft_reply = None
        return items

    def send_reply(self, thread_id: int, message: str) -> dict:
        """Send a reply after human confirmation (LinkedIn unibox)."""
        return self.client.send_unibox_linkedin_message(str(thread_id), message)

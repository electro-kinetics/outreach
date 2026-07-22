"""In-memory fake implementing the GojiberryClient protocol for tests."""

from __future__ import annotations

from typing import Any, Optional


class FakeGojiberryClient:
    """A minimal, deterministic stand-in for the Gojiberry API.

    Data is stored in plain dicts keyed the same way the real API returns them,
    so the feature modules exercise the exact shapes seen in production.
    """

    def __init__(
        self,
        *,
        campaigns: Optional[list[dict]] = None,
        lists: Optional[list[dict]] = None,
        contacts_by_list: Optional[dict[int, list[dict]]] = None,
        threads: Optional[list[dict]] = None,
    ):
        self.campaigns = campaigns or []
        self.lists = lists or []
        self.contacts_by_list = contacts_by_list or {}
        self.threads = threads or []

        # Call recorders for assertions.
        self.created_lists: list[dict] = []
        self.added: list[tuple[int, list[int]]] = []
        self.enriched: list[int] = []
        self.created_contacts: list[dict] = []
        self.sent_messages: list[tuple[str, str]] = []
        self._next_id = 900000

    # -- campaigns & lists ------------------------------------------------
    def list_campaigns(self, active_only: bool = False) -> list[dict]:
        if active_only:
            return [c for c in self.campaigns if c.get("active")]
        return list(self.campaigns)

    def get_campaign(self, campaign_id: int) -> dict:
        return next(c for c in self.campaigns if c["id"] == campaign_id)

    def list_lists(self) -> list[dict]:
        return list(self.lists)

    def create_list(self, name: str, campaign_id: Optional[int] = None) -> dict:
        self._next_id += 1
        lst = {"id": self._next_id, "name": name, "campaignId": campaign_id, "contactCount": 0}
        self.lists.append(lst)
        self.created_lists.append(lst)
        self.contacts_by_list.setdefault(lst["id"], [])
        return lst

    def add_contacts_to_list(self, list_id: int, contact_ids: list[int]) -> dict:
        self.added.append((list_id, list(contact_ids)))
        return {"listId": list_id, "added": len(contact_ids)}

    # -- contacts ---------------------------------------------------------
    def list_contacts(
        self,
        *,
        list_id: Optional[int] = None,
        page: int = 1,
        limit: int = 100,
        **filters: Any,
    ) -> dict:
        contacts = self.contacts_by_list.get(list_id, []) if list_id is not None else []
        start = (page - 1) * limit
        chunk = contacts[start : start + limit]
        total = len(contacts)
        total_pages = max(1, (total + limit - 1) // limit)
        return {
            "contacts": chunk,
            "total": total,
            "page": page,
            "limit": limit,
            "totalPages": total_pages,
        }

    def create_contact(self, **fields: Any) -> dict:
        self._next_id += 1
        contact = {"id": self._next_id, **fields}
        self.created_contacts.append(contact)
        return contact

    def enrich_contact_email(self, contact_id: int) -> dict:
        self.enriched.append(contact_id)
        # Simulate: odd IDs get an email, even IDs fail enrichment.
        if contact_id % 2 == 1:
            return {"email": f"person{contact_id}@example.com"}
        return {}

    # -- unibox -----------------------------------------------------------
    def list_unibox_threads(
        self,
        *,
        seat_id: Optional[int] = None,
        interested: Optional[bool] = None,
        seen: Optional[bool] = None,
        page: int = 1,
        limit: int = 20,
        order: str = "DESC",
    ) -> dict:
        data = list(self.threads)
        if seat_id is not None:
            data = [t for t in data if t.get("seatId") == seat_id]
        if interested is not None:
            data = [t for t in data if t.get("interested") is interested]
        if seen is not None:
            data = [t for t in data if bool(t.get("seen")) is seen]
        start = (page - 1) * limit
        chunk = data[start : start + limit]
        total_pages = max(1, (len(data) + limit - 1) // limit)
        return {"data": chunk, "total": len(data), "page": page, "totalPages": total_pages}

    def get_unibox_thread_messages(
        self, thread_id: int, *, page: int = 1, limit: int = 50, order: str = "ASC"
    ) -> dict:
        return {"data": [], "total": 0, "page": page, "totalPages": 1}

    def send_unibox_linkedin_message(self, chat_id: str, message: str) -> dict:
        self.sent_messages.append((chat_id, message))
        return {"chatId": chat_id, "sent": True}

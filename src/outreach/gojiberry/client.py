"""Thin client for the Gojiberry REST API.

The method surface mirrors the Gojiberry connector tools (campaigns, lists,
contacts, unibox, enrichment) so the feature modules can be written against a
small, well-typed :class:`GojiberryClient` protocol and unit-tested with an
in-memory fake.

Only the HTTP transport lives here; all endpoint paths are collected in one
place (:data:`_ENDPOINTS`) so they are trivial to adjust if a workspace runs on
a different Gojiberry host or API version.
"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Iterator, Optional, Protocol, runtime_checkable

logger = logging.getLogger(__name__)

# Endpoint paths, relative to the configured base URL. Kept together so they are
# easy to review/adjust in one spot.
_ENDPOINTS = {
    "campaigns": "/campaigns",
    "campaign": "/campaigns/{id}",
    "lists": "/lists",
    "list": "/lists/{id}",
    "list_contacts": "/lists/{id}/contacts",
    "contacts": "/contacts",
    "contact": "/contacts/{id}",
    "enrich_contact": "/contacts/{id}/enrich-email",
    "add_to_list": "/lists/{id}/contacts",
    "unibox_threads": "/unibox/threads",
    "unibox_thread_messages": "/unibox/threads/{id}/messages",
    "unibox_send": "/unibox/threads/{id}/messages",
}


class GojiberryAPIError(RuntimeError):
    """Raised when the Gojiberry API returns a non-2xx response."""

    def __init__(self, message: str, status: Optional[int] = None, body: str = ""):
        super().__init__(message)
        self.status = status
        self.body = body


@runtime_checkable
class GojiberryClient(Protocol):
    """The subset of Gojiberry operations the feature modules rely on.

    Every method returns plain ``dict`` / ``list`` structures that match the
    shapes returned by the Gojiberry connector.
    """

    # -- campaigns & lists ------------------------------------------------
    def list_campaigns(self, active_only: bool = False) -> list[dict]: ...

    def get_campaign(self, campaign_id: int) -> dict: ...

    def list_lists(self) -> list[dict]: ...

    def create_list(self, name: str, campaign_id: Optional[int] = None) -> dict: ...

    def add_contacts_to_list(self, list_id: int, contact_ids: list[int]) -> dict: ...

    # -- contacts ---------------------------------------------------------
    def list_contacts(
        self,
        *,
        list_id: Optional[int] = None,
        page: int = 1,
        limit: int = 100,
        **filters: Any,
    ) -> dict: ...

    def create_contact(self, **fields: Any) -> dict: ...

    def enrich_contact_email(self, contact_id: int) -> dict: ...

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
    ) -> dict: ...

    def get_unibox_thread_messages(
        self, thread_id: int, *, page: int = 1, limit: int = 50, order: str = "ASC"
    ) -> dict: ...

    def send_unibox_linkedin_message(self, chat_id: str, message: str) -> dict: ...


def iter_list_contacts(
    client: GojiberryClient, list_id: int, *, page_size: int = 100, **filters: Any
) -> Iterator[dict]:
    """Yield every contact in a list, transparently following pagination."""
    page = 1
    while True:
        payload = client.list_contacts(
            list_id=list_id, page=page, limit=page_size, **filters
        )
        contacts = payload.get("contacts", []) or []
        for contact in contacts:
            yield contact
        total_pages = payload.get("totalPages")
        if total_pages is not None:
            if page >= total_pages:
                break
        elif len(contacts) < page_size:
            break
        page += 1


class GojiberryHTTPClient:
    """Synchronous HTTP client for the Gojiberry REST API (stdlib only)."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.gojiberry.ai",
        *,
        act_as_user_id: Optional[str] = None,
        timeout: int = 30,
    ):
        if not api_key:
            raise ValueError("A Gojiberry API key is required")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.act_as_user_id = act_as_user_id
        self.timeout = timeout

    # -- transport --------------------------------------------------------
    def _request(
        self,
        method: str,
        endpoint_key: str,
        *,
        path_params: Optional[dict] = None,
        query: Optional[dict] = None,
        body: Optional[dict] = None,
    ) -> Any:
        path = _ENDPOINTS[endpoint_key]
        if path_params:
            path = path.format(**path_params)

        # Drop query params that are None so we only send what is set.
        clean_query = {k: v for k, v in (query or {}).items() if v is not None}
        if self.act_as_user_id and "actAsUserId" not in clean_query:
            clean_query["actAsUserId"] = self.act_as_user_id
        # Normalise booleans to lowercase strings for the querystring.
        for key, value in list(clean_query.items()):
            if isinstance(value, bool):
                clean_query[key] = "true" if value else "false"

        url = self.base_url + path
        if clean_query:
            url += "?" + urllib.parse.urlencode(clean_query, doseq=True)

        data = None
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
        }
        if body is not None:
            payload = {k: v for k, v in body.items() if v is not None}
            if self.act_as_user_id and "actAsUserId" not in payload:
                payload["actAsUserId"] = self.act_as_user_id
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:  # pragma: no cover - network path
            detail = exc.read().decode("utf-8", "replace") if exc.fp else ""
            raise GojiberryAPIError(
                f"Gojiberry API {method} {path} failed: {exc.code} {exc.reason}",
                status=exc.code,
                body=detail,
            ) from exc
        except urllib.error.URLError as exc:  # pragma: no cover - network path
            raise GojiberryAPIError(
                f"Could not reach Gojiberry API at {url}: {exc.reason}"
            ) from exc

        if not raw:
            return None
        return json.loads(raw)

    # -- campaigns & lists ------------------------------------------------
    def list_campaigns(self, active_only: bool = False) -> list[dict]:
        query = {"activeOnly": active_only} if active_only else None
        result = self._request("GET", "campaigns", query=query)
        return _as_list(result)

    def get_campaign(self, campaign_id: int) -> dict:
        return self._request("GET", "campaign", path_params={"id": campaign_id})

    def list_lists(self) -> list[dict]:
        return _as_list(self._request("GET", "lists"))

    def create_list(self, name: str, campaign_id: Optional[int] = None) -> dict:
        return self._request(
            "POST", "lists", body={"name": name, "campaignId": campaign_id}
        )

    def add_contacts_to_list(self, list_id: int, contact_ids: list[int]) -> dict:
        return self._request(
            "POST",
            "add_to_list",
            path_params={"id": list_id},
            body={"contactIds": contact_ids},
        )

    # -- contacts ---------------------------------------------------------
    def list_contacts(
        self,
        *,
        list_id: Optional[int] = None,
        page: int = 1,
        limit: int = 100,
        **filters: Any,
    ) -> dict:
        query = {"listId": list_id, "page": page, "limit": limit, **filters}
        return self._request("GET", "contacts", query=query)

    def create_contact(self, **fields: Any) -> dict:
        return self._request("POST", "contacts", body=fields)

    def enrich_contact_email(self, contact_id: int) -> dict:
        return self._request(
            "POST", "enrich_contact", path_params={"id": contact_id}
        )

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
        query = {
            "seatId": seat_id,
            "interested": interested,
            "seen": seen,
            "page": page,
            "limit": limit,
            "order": order,
        }
        return self._request("GET", "unibox_threads", query=query)

    def get_unibox_thread_messages(
        self, thread_id: int, *, page: int = 1, limit: int = 50, order: str = "ASC"
    ) -> dict:
        return self._request(
            "GET",
            "unibox_thread_messages",
            path_params={"id": thread_id},
            query={"page": page, "limit": limit, "order": order},
        )

    def send_unibox_linkedin_message(self, chat_id: str, message: str) -> dict:
        return self._request(
            "POST",
            "unibox_send",
            path_params={"id": chat_id},
            body={"message": message},
        )


def _as_list(result: Any) -> list[dict]:
    """Normalise a response that may be a bare list or ``{"data": [...]}``."""
    if result is None:
        return []
    if isinstance(result, list):
        return result
    if isinstance(result, dict):
        for key in ("data", "campaigns", "lists", "items"):
            if isinstance(result.get(key), list):
                return result[key]
    return []


def build_client(settings: Any) -> GojiberryHTTPClient:
    """Construct an HTTP client from the application ``settings`` object."""
    return GojiberryHTTPClient(
        api_key=settings.gojiberry_api_key,
        base_url=settings.gojiberry_api_url,
        act_as_user_id=settings.gojiberry_act_as_user_id,
    )

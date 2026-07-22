"""Automated enrollment pipeline.

Turns raw leads into campaign members in three stages:

1. **Source**  — resolve the contacts to enroll (existing contact IDs, an
   existing source list, or brand-new contacts created from dicts).
2. **Enrich**  — for contacts missing a verified email, call the Gojiberry email
   enrichment (skipping bounced / already-enriched contacts to save credits).
3. **Add**     — put the contacts on a list linked to the target campaign. In
   Gojiberry, list membership *is* campaign enrollment, so this enrolls them.

The pipeline only ever talks to the :class:`GojiberryClient` protocol, so it runs
identically against the live API and the in-memory test fake.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Iterable, Optional

from outreach.gojiberry.client import GojiberryClient, iter_list_contacts

logger = logging.getLogger(__name__)


@dataclass
class EnrollmentResult:
    """Outcome of an enrollment run."""

    target_list_id: Optional[int] = None
    campaign_id: Optional[int] = None
    sourced: int = 0
    enriched: int = 0
    enrich_failed: int = 0
    skipped_no_email: int = 0
    added: int = 0
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "target_list_id": self.target_list_id,
            "campaign_id": self.campaign_id,
            "sourced": self.sourced,
            "enriched": self.enriched,
            "enrich_failed": self.enrich_failed,
            "skipped_no_email": self.skipped_no_email,
            "added": self.added,
            "errors": self.errors,
        }


def _has_email(contact: dict) -> bool:
    return bool(contact.get("email") or contact.get("email_2") or contact.get("secondEmail"))


class EnrollmentPipeline:
    """Source → enrich → add-to-campaign-list, as one orchestrated run."""

    def __init__(self, client: GojiberryClient):
        self.client = client

    # -- target list resolution ------------------------------------------
    def ensure_target_list(
        self,
        *,
        list_id: Optional[int] = None,
        campaign_id: Optional[int] = None,
        list_name: Optional[str] = None,
    ) -> int:
        """Return a list ID to enroll into, creating a campaign-linked list if needed."""
        if list_id is not None:
            return list_id
        if campaign_id is None:
            raise ValueError("Provide either list_id or campaign_id to enroll into")
        name = list_name or f"Enrollment · campaign {campaign_id}"
        created = self.client.create_list(name=name, campaign_id=campaign_id)
        new_id = created.get("id")
        if new_id is None:
            raise RuntimeError("create_list did not return an id")
        return new_id

    # -- sourcing ---------------------------------------------------------
    def _source_from_list(self, source_list_id: int, limit: Optional[int]) -> list[dict]:
        out: list[dict] = []
        for contact in iter_list_contacts(self.client, source_list_id):
            out.append(contact)
            if limit and len(out) >= limit:
                break
        return out

    def _source_new(self, new_contacts: Iterable[dict], result: EnrollmentResult) -> list[dict]:
        created: list[dict] = []
        for data in new_contacts:
            try:
                contact = self.client.create_contact(**data)
                created.append(contact)
            except Exception as exc:
                result.errors.append(f"create_contact failed for {data.get('firstName')}: {exc}")
        return created

    def _source_by_ids(self, contacts: list[dict]) -> list[dict]:
        return list(contacts)

    # -- enrichment -------------------------------------------------------
    def enrich(self, contacts: list[dict], result: EnrollmentResult) -> list[dict]:
        enriched: list[dict] = []
        for contact in contacts:
            if contact.get("bounced") or contact.get("unsubscribed"):
                continue
            if _has_email(contact):
                enriched.append(contact)
                continue
            cid = contact.get("id")
            if cid is None:
                result.skipped_no_email += 1
                continue
            try:
                updated = self.client.enrich_contact_email(cid) or {}
            except Exception as exc:
                result.enrich_failed += 1
                result.errors.append(f"enrich failed for contact {cid}: {exc}")
                continue
            # The enrich endpoint may return the updated contact, or just an email.
            merged = {**contact, **updated} if isinstance(updated, dict) else contact
            if _has_email(merged) or updated.get("email"):
                if updated.get("email"):
                    merged["email"] = updated["email"]
                result.enriched += 1
                enriched.append(merged)
            else:
                result.skipped_no_email += 1
        return enriched

    # -- orchestration ----------------------------------------------------
    def run(
        self,
        *,
        campaign_id: Optional[int] = None,
        target_list_id: Optional[int] = None,
        list_name: Optional[str] = None,
        source_contacts: Optional[list[dict]] = None,
        source_list_id: Optional[int] = None,
        new_contacts: Optional[Iterable[dict]] = None,
        enrich: bool = True,
        require_email: bool = True,
        limit: Optional[int] = None,
    ) -> EnrollmentResult:
        """Run the full pipeline.

        Exactly one source must be supplied: ``source_contacts`` (already-fetched
        contact dicts), ``source_list_id`` (pull from an existing list), or
        ``new_contacts`` (dicts to create first).
        """
        result = EnrollmentResult(campaign_id=campaign_id)

        sources = [
            source_contacts is not None,
            source_list_id is not None,
            new_contacts is not None,
        ]
        if sum(sources) != 1:
            raise ValueError(
                "Provide exactly one of source_contacts, source_list_id, or new_contacts"
            )

        # 1. Source
        if source_list_id is not None:
            contacts = self._source_from_list(source_list_id, limit)
        elif new_contacts is not None:
            contacts = self._source_new(new_contacts, result)
        else:
            contacts = self._source_by_ids(source_contacts or [])
        if limit:
            contacts = contacts[:limit]
        result.sourced = len(contacts)

        if not contacts:
            return result

        # 2. Enrich
        contacts = self.enrich(contacts, result) if enrich else contacts

        # 3. Add to the campaign-linked list
        result.target_list_id = self.ensure_target_list(
            list_id=target_list_id, campaign_id=campaign_id, list_name=list_name
        )

        contact_ids = [
            c["id"]
            for c in contacts
            if c.get("id") is not None and (not require_email or _has_email(c))
        ]
        if not contact_ids:
            return result

        self.client.add_contacts_to_list(result.target_list_id, contact_ids)
        result.added = len(contact_ids)
        return result

"""Campaign performance dashboard.

Computes reply rates and connection-acceptance rates per campaign and rolls them
up per LinkedIn seat, following the Gojiberry model where a campaign's contacts
are the members of its linked list.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional

from outreach.gojiberry import metrics
from outreach.gojiberry.client import GojiberryClient, iter_list_contacts

logger = logging.getLogger(__name__)


@dataclass
class CampaignMetrics:
    """Aggregated performance for a single campaign."""

    campaign_id: int
    name: str
    seat_id: Optional[int] = None
    active: bool = False
    goal: Optional[str] = None
    list_id: Optional[int] = None

    total_contacts: int = 0
    started: int = 0
    invited: int = 0
    accepted: int = 0
    contacted: int = 0
    replied: int = 0

    @property
    def acceptance_rate(self) -> float:
        """Accepted connections / invitations sent."""
        return metrics.rate(self.accepted, self.invited)

    @property
    def reply_rate(self) -> float:
        """Replies / total contacts in the campaign list (per Gojiberry docs)."""
        return metrics.rate(self.replied, self.total_contacts)

    @property
    def reply_rate_of_contacted(self) -> float:
        """Replies / contacts actually messaged — a fairer engagement rate."""
        return metrics.rate(self.replied, self.contacted)

    def to_dict(self) -> dict:
        return {
            "campaign_id": self.campaign_id,
            "name": self.name,
            "seat_id": self.seat_id,
            "active": self.active,
            "goal": self.goal,
            "list_id": self.list_id,
            "total_contacts": self.total_contacts,
            "started": self.started,
            "invited": self.invited,
            "accepted": self.accepted,
            "contacted": self.contacted,
            "replied": self.replied,
            "acceptance_rate": self.acceptance_rate,
            "reply_rate": self.reply_rate,
            "reply_rate_of_contacted": self.reply_rate_of_contacted,
        }


@dataclass
class SeatMetrics:
    """Performance rolled up across all campaigns on one LinkedIn seat."""

    seat_id: Optional[int]
    campaigns: int = 0
    total_contacts: int = 0
    invited: int = 0
    accepted: int = 0
    contacted: int = 0
    replied: int = 0

    @property
    def acceptance_rate(self) -> float:
        return metrics.rate(self.accepted, self.invited)

    @property
    def reply_rate(self) -> float:
        return metrics.rate(self.replied, self.total_contacts)

    def to_dict(self) -> dict:
        return {
            "seat_id": self.seat_id,
            "campaigns": self.campaigns,
            "total_contacts": self.total_contacts,
            "invited": self.invited,
            "accepted": self.accepted,
            "contacted": self.contacted,
            "replied": self.replied,
            "acceptance_rate": self.acceptance_rate,
            "reply_rate": self.reply_rate,
        }


@dataclass
class DashboardReport:
    """The full dashboard: per-campaign rows plus per-seat rollups."""

    campaigns: list[CampaignMetrics] = field(default_factory=list)
    seats: list[SeatMetrics] = field(default_factory=list)

    @property
    def totals(self) -> SeatMetrics:
        agg = SeatMetrics(seat_id=None)
        for c in self.campaigns:
            agg.campaigns += 1
            agg.total_contacts += c.total_contacts
            agg.invited += c.invited
            agg.accepted += c.accepted
            agg.contacted += c.contacted
            agg.replied += c.replied
        return agg

    def to_dict(self) -> dict:
        return {
            "campaigns": [c.to_dict() for c in self.campaigns],
            "seats": [s.to_dict() for s in self.seats],
            "totals": self.totals.to_dict(),
        }


class CampaignDashboard:
    """Builds a :class:`DashboardReport` from live Gojiberry data."""

    def __init__(self, client: GojiberryClient):
        self.client = client

    def _list_id_for_campaign(self, campaign: dict, lists_by_campaign: dict) -> Optional[int]:
        # Prefer an explicit listId on the campaign; fall back to the lists index.
        if campaign.get("listId") is not None:
            return campaign["listId"]
        linked = lists_by_campaign.get(campaign["id"])
        if linked:
            # If several lists point at the campaign, use the most populated one.
            return max(linked, key=lambda entry: entry.get("contactCount", 0))["id"]
        return None

    def compute_campaign(
        self, campaign: dict, list_id: Optional[int]
    ) -> CampaignMetrics:
        cm = CampaignMetrics(
            campaign_id=campaign["id"],
            name=campaign.get("name", f"Campaign {campaign['id']}"),
            seat_id=campaign.get("linkedinSeatId"),
            active=bool(campaign.get("active")),
            goal=campaign.get("goal"),
            list_id=list_id,
        )
        if list_id is None:
            return cm

        for contact in iter_list_contacts(self.client, list_id):
            cm.total_contacts += 1
            status = contact.get("campaignStatus")
            if metrics.is_started(contact):
                cm.started += 1
            if metrics.was_invited(status):
                cm.invited += 1
            if metrics.has_accepted_connection(status):
                cm.accepted += 1
            if metrics.was_contacted(status):
                cm.contacted += 1
            if metrics.has_reply(status):
                cm.replied += 1
        return cm

    def build(self, *, active_only: bool = False) -> DashboardReport:
        campaigns = self.client.list_campaigns(active_only=active_only)
        all_lists = self.client.list_lists()

        lists_by_campaign: dict = {}
        for lst in all_lists:
            cid = lst.get("campaignId")
            if cid is not None:
                lists_by_campaign.setdefault(cid, []).append(lst)

        report = DashboardReport()
        for campaign in campaigns:
            list_id = self._list_id_for_campaign(campaign, lists_by_campaign)
            try:
                cm = self.compute_campaign(campaign, list_id)
            except Exception as exc:  # keep one bad campaign from sinking the report
                logger.warning("Failed to compute campaign %s: %s", campaign.get("id"), exc)
                continue
            report.campaigns.append(cm)

        report.seats = self._rollup_seats(report.campaigns)
        return report

    @staticmethod
    def _rollup_seats(campaigns: list[CampaignMetrics]) -> list[SeatMetrics]:
        by_seat: dict = {}
        for c in campaigns:
            seat = by_seat.setdefault(c.seat_id, SeatMetrics(seat_id=c.seat_id))
            seat.campaigns += 1
            seat.total_contacts += c.total_contacts
            seat.invited += c.invited
            seat.accepted += c.accepted
            seat.contacted += c.contacted
            seat.replied += c.replied
        return sorted(by_seat.values(), key=lambda s: (s.seat_id is None, s.seat_id or 0))

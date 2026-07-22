"""Gojiberry connector integration.

This package wires the outreach system to Gojiberry (LinkedIn + email outreach).
It provides three building blocks on top of a thin API client:

- ``dashboard``  — campaign performance metrics (reply / acceptance rates per
  campaign and per LinkedIn seat).
- ``enrollment`` — an automated pipeline: source leads → enrich emails → add to
  a campaign-linked list (which is how Gojiberry enrolls contacts in a campaign).
- ``triage``     — an inbox assistant that surfaces interested / unread unibox
  threads and drafts replies.

The feature modules depend only on the :class:`GojiberryClient` protocol, so they
can run against the live REST API (:class:`GojiberryHTTPClient`) or an in-memory
fake in tests.
"""

from outreach.gojiberry.client import (
    GojiberryAPIError,
    GojiberryClient,
    GojiberryHTTPClient,
    build_client,
)
from outreach.gojiberry.dashboard import (
    CampaignDashboard,
    CampaignMetrics,
    DashboardReport,
    SeatMetrics,
)
from outreach.gojiberry.enrollment import EnrollmentPipeline, EnrollmentResult
from outreach.gojiberry.triage import InboxTriage, TriageItem, template_reply_drafter

__all__ = [
    "GojiberryAPIError",
    "GojiberryClient",
    "GojiberryHTTPClient",
    "build_client",
    "CampaignDashboard",
    "CampaignMetrics",
    "SeatMetrics",
    "DashboardReport",
    "EnrollmentPipeline",
    "EnrollmentResult",
    "InboxTriage",
    "TriageItem",
    "template_reply_drafter",
]

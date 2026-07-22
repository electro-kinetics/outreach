"""Tests for the campaign performance dashboard."""

from outreach.gojiberry.dashboard import CampaignDashboard
from tests.fake_goji import FakeGojiberryClient


def _contact(cid, status):
    return {"id": cid, "campaignStatus": status, "hasStartedCampaign": bool(status)}


def _step(type_, state):
    return {"type": type_, "state": state}


def _build_client():
    campaigns = [
        {"id": 100, "name": "Alpha", "linkedinSeatId": 7, "active": True, "goal": "demos"},
        {"id": 200, "name": "Beta", "linkedinSeatId": 7, "active": False, "goal": "conversations"},
        {"id": 300, "name": "Gamma (no list)", "linkedinSeatId": 9, "active": True},
    ]
    lists = [
        {"id": 1, "campaignId": 100, "contactCount": 4},
        {"id": 2, "campaignId": 200, "contactCount": 2},
    ]
    contacts_by_list = {
        1: [
            _contact(1, [_step("invitation", "accepted"), _step("message", "answered")]),
            _contact(2, [_step("invitation", "accepted"), _step("message", "delivered")]),
            _contact(3, [_step("invitation", "sent")]),
            _contact(4, None),  # sourced but not started
        ],
        2: [
            _contact(5, [_step("invitation", "accepted"), _step("email", "answered")]),
            _contact(6, [_step("invitation", "sent")]),
        ],
    }
    return FakeGojiberryClient(
        campaigns=campaigns, lists=lists, contacts_by_list=contacts_by_list
    )


def test_campaign_metrics():
    report = CampaignDashboard(_build_client()).build()
    alpha = next(c for c in report.campaigns if c.campaign_id == 100)

    assert alpha.total_contacts == 4
    assert alpha.invited == 3  # contacts 1,2,3 have invitations
    assert alpha.accepted == 2  # contacts 1,2 accepted
    assert alpha.replied == 1  # only contact 1 answered
    assert alpha.acceptance_rate == 66.7  # 2/3
    assert alpha.reply_rate == 25.0  # 1/4
    assert alpha.reply_rate_of_contacted == 50.0  # 1 reply / 2 contacted


def test_campaign_without_list_is_empty():
    report = CampaignDashboard(_build_client()).build()
    gamma = next(c for c in report.campaigns if c.campaign_id == 300)
    assert gamma.total_contacts == 0
    assert gamma.reply_rate == 0.0


def test_seat_rollup():
    report = CampaignDashboard(_build_client()).build()
    seat7 = next(s for s in report.seats if s.seat_id == 7)

    # Alpha + Beta both on seat 7.
    assert seat7.campaigns == 2
    assert seat7.total_contacts == 6
    assert seat7.invited == 5  # alpha: 1,2,3 (3) + beta: 5,6 (2)
    assert seat7.accepted == 3  # 1,2 (alpha) + 5 (beta)
    assert seat7.replied == 2  # contact 1 + contact 5


def test_active_only_filter():
    report = CampaignDashboard(_build_client()).build(active_only=True)
    ids = {c.campaign_id for c in report.campaigns}
    assert ids == {100, 300}


def test_totals():
    report = CampaignDashboard(_build_client()).build()
    totals = report.totals
    assert totals.total_contacts == 6
    assert totals.replied == 2

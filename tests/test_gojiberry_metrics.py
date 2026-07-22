"""Tests for the pure campaignStatus metric helpers."""

from outreach.gojiberry import metrics


def test_null_campaign_status_is_safe():
    assert metrics.has_reply(None) is False
    assert metrics.has_accepted_connection(None) is False
    assert metrics.was_invited(None) is False
    assert metrics.was_contacted(None) is False


def test_reply_detection():
    status = [
        {"type": "invitation", "state": "accepted"},
        {"type": "message", "state": "answered"},
    ]
    assert metrics.has_reply(status) is True
    # A view/answered combination is not a reply.
    assert metrics.has_reply([{"type": "view", "state": "answered"}]) is False


def test_email_and_voice_replies_count():
    assert metrics.has_reply([{"type": "email", "state": "answered"}]) is True
    assert metrics.has_reply([{"type": "voiceMessage", "state": "answered"}]) is True


def test_acceptance_detection():
    assert metrics.has_accepted_connection(
        [{"type": "invitation", "state": "accepted"}]
    ) is True
    assert metrics.has_accepted_connection(
        [{"type": "invitation", "state": "sent"}]
    ) is False


def test_invited_and_contacted():
    status = [
        {"type": "invitation", "state": "sent"},
        {"type": "message", "state": "delivered"},
    ]
    assert metrics.was_invited(status) is True
    assert metrics.was_contacted(status) is True
    # Reply not present.
    assert metrics.has_reply(status) is False


def test_rate_guards_zero():
    assert metrics.rate(0, 0) == 0.0
    assert metrics.rate(3, 10) == 30.0
    assert metrics.rate(1, 3) == 33.3


def test_is_started():
    assert metrics.is_started({"hasStartedCampaign": True}) is True
    assert metrics.is_started({"campaignStatus": [{"type": "invitation", "state": "sent"}]}) is True
    assert metrics.is_started({"hasStartedCampaign": False, "campaignStatus": None}) is False

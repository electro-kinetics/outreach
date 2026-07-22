"""Tests for the enrollment pipeline."""

import pytest

from outreach.gojiberry.enrollment import EnrollmentPipeline
from tests.fake_goji import FakeGojiberryClient


def test_enroll_from_list_creates_campaign_linked_list_and_enriches():
    source = [
        {"id": 1, "email": "a@corp.com"},          # already has email
        {"id": 3, "email": None},                    # odd id → enrich succeeds
        {"id": 4, "email": None},                    # even id → enrich fails, no email
        {"id": 5, "email": None, "bounced": True},   # skipped (bounced)
    ]
    client = FakeGojiberryClient(contacts_by_list={50: source})
    pipeline = EnrollmentPipeline(client)

    result = pipeline.run(campaign_id=999, source_list_id=50)

    # A new list linked to campaign 999 was created.
    assert len(client.created_lists) == 1
    assert client.created_lists[0]["campaignId"] == 999
    assert result.target_list_id == client.created_lists[0]["id"]

    assert result.sourced == 4
    assert result.enriched == 1        # contact 3
    assert 3 in client.enriched and 4 in client.enriched
    # Bounced contact is never enriched.
    assert 5 not in client.enriched

    # Contacts 1 (had email) and 3 (enriched) get added; 4 and 5 excluded.
    assert client.added
    added_list_id, added_ids = client.added[0]
    assert added_list_id == result.target_list_id
    assert sorted(added_ids) == [1, 3]
    assert result.added == 2


def test_enroll_into_existing_list_skips_creation():
    client = FakeGojiberryClient(contacts_by_list={50: [{"id": 1, "email": "a@corp.com"}]})
    pipeline = EnrollmentPipeline(client)

    result = pipeline.run(target_list_id=77, source_list_id=50)

    assert not client.created_lists
    assert result.target_list_id == 77
    assert client.added[0][0] == 77


def test_new_contacts_are_created_then_enrolled():
    client = FakeGojiberryClient()
    pipeline = EnrollmentPipeline(client)

    result = pipeline.run(
        campaign_id=1,
        new_contacts=[
            {"firstName": "Ada", "lastName": "L", "profileUrl": "u1", "email": "ada@x.com"},
        ],
    )
    assert len(client.created_contacts) == 1
    assert result.added == 1


def test_requires_exactly_one_source():
    client = FakeGojiberryClient()
    pipeline = EnrollmentPipeline(client)
    with pytest.raises(ValueError):
        pipeline.run(campaign_id=1)  # no source
    with pytest.raises(ValueError):
        pipeline.run(campaign_id=1, source_list_id=1, source_contacts=[])  # two sources


def test_limit_is_respected():
    source = [{"id": i, "email": f"{i}@x.com"} for i in range(1, 11)]
    client = FakeGojiberryClient(contacts_by_list={50: source})
    result = EnrollmentPipeline(client).run(campaign_id=1, source_list_id=50, limit=3)
    assert result.sourced == 3
    assert result.added == 3

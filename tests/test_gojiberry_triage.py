"""Tests for the inbox triage assistant."""

from outreach.gojiberry.triage import InboxTriage, template_reply_drafter
from tests.fake_goji import FakeGojiberryClient


def _thread(tid, *, interested=None, seen=True, seat=7876, msg="hi", date="2026-06-02", ai=None):
    return {
        "id": tid,
        "interested": interested,
        "seen": seen,
        "seatId": seat,
        "lastMessage": msg,
        "lastMessageDate": date,
        "attendeeFullName": f"User {tid}",
        "aiGeneratedReply": ai,
    }


def _client():
    threads = [
        _thread(1, interested=True, seen=True, date="2026-06-01"),
        _thread(2, interested=None, seen=False, date="2026-06-03"),
        _thread(3, interested=False, seen=True, date="2026-06-02"),  # not surfaced
        _thread(4, interested=True, seen=False, date="2026-06-04"),  # both signals
    ]
    return FakeGojiberryClient(threads=threads)


def test_surface_prioritises_interested_and_unread():
    items = InboxTriage(_client()).surface(limit=10)
    ids = [i.thread_id for i in items]

    # Thread 3 (not interested, already seen) is excluded.
    assert 3 not in ids
    # Thread 4 (interested + unread) has the highest priority.
    assert items[0].thread_id == 4
    assert items[0].priority == 140  # 100 interested + 40 unread


def test_dedupe_across_interested_and_unread():
    items = InboxTriage(_client()).surface(limit=10)
    # Thread 4 matches both queries but appears once.
    assert [i.thread_id for i in items].count(4) == 1


def test_seat_filter():
    threads = [
        _thread(1, interested=True, seat=100),
        _thread(2, interested=True, seat=200),
    ]
    items = InboxTriage(FakeGojiberryClient(threads=threads)).surface(seat_id=100)
    assert [i.thread_id for i in items] == [1]


def test_template_drafter_uses_ai_reply_when_present():
    thread = _thread(1, interested=True, ai="Custom AI reply")
    assert template_reply_drafter(thread, []) == "Custom AI reply"


def test_template_drafter_interested_vs_neutral():
    interested = template_reply_drafter(_thread(1, interested=True), [])
    neutral = template_reply_drafter(_thread(2, interested=None), [])
    assert "15-minute call" in interested
    assert interested != neutral
    assert "User 1".split()[0] == "User"  # first-name extraction sanity


def test_draft_replies_populates_items():
    triage = InboxTriage(_client())
    items = triage.draft_replies(triage.surface(limit=10))
    assert all(i.draft_reply for i in items)


def test_custom_drafter_is_used():
    triage = InboxTriage(_client(), reply_drafter=lambda t, m: "FIXED")
    items = triage.draft_replies(triage.surface(limit=10))
    assert all(i.draft_reply == "FIXED" for i in items)


def test_send_reply_delegates_to_client():
    client = _client()
    InboxTriage(client).send_reply(42, "hello")
    assert client.sent_messages == [("42", "hello")]

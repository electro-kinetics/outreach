# Gojiberry connector

Integration between the outreach system and [Gojiberry](https://gojiberry.ai)
(LinkedIn + email outreach). It adds three capabilities on top of a thin API
client, all under the `outreach goji` command group.

## Setup

Add your credentials to `.env` (see `.env.example`):

```
GOJIBERRY_API_KEY=...            # required
GOJIBERRY_API_URL=https://api.gojiberry.ai   # only change for non-default hosts
GOJIBERRY_ACT_AS_USER_ID=        # optional, org owners acting on behalf of a member
```

## Data model

Gojiberry drives **campaign membership through lists**: a campaign has a linked
list, and the contacts on that list are the campaign's members. Per-step progress
is recorded on each contact in `campaignStatus`, an array of
`{"type": ..., "state": ...}` records (it is `null` until a contact starts a
sequence). The metric definitions live in `outreach/gojiberry/metrics.py`:

- **Reply** — a `campaignStatus` entry with `type` in `{message, voiceMessage,
  email}` and `state == "answered"`.
- **Acceptance** — an invitation/connection step reaching `state` in
  `{accepted, answered}`.

## 1. Campaign performance dashboard

Reply and connection-acceptance rates per campaign, rolled up per LinkedIn seat.

```
outreach goji dashboard [--active-only] [--json report.json]
```

- Per-campaign: contacts, invited, accepted, **acceptance %**, replies,
  **reply %**.
- Per-seat rollup and grand totals.

Programmatic use:

```python
from outreach.config import settings
from outreach.gojiberry import CampaignDashboard, build_client

report = CampaignDashboard(build_client(settings)).build()
print(report.to_dict())
```

## 2. Automated enrollment pipeline

Source leads → enrich missing emails → add to a campaign-linked list (which
enrolls them). Bounced/unsubscribed contacts are never enriched; enrichment only
spends a credit when it returns an email.

```
outreach goji enroll --from-list 23806 --campaign 26999 [--limit 100] [--no-enrich]
```

`--campaign` creates (or reuses) a list linked to that campaign; `--list` targets
an existing list directly. The pipeline can also create brand-new contacts first
(`EnrollmentPipeline.run(new_contacts=[...])`).

## 3. Inbox triage assistant

Surfaces the unibox threads that need attention — **interested** and/or
**unread** — ranks them, and drafts a reply for each.

```
outreach goji triage [--seat 7876] [--limit 15] [--no-drafts]
```

Reply drafting is pluggable. The default is dependency-free (it prefers
Gojiberry's own `aiGeneratedReply`, otherwise a short editable acknowledgement);
pass any `(thread, messages) -> str` callable to back it with an LLM:

```python
from outreach.gojiberry import InboxTriage, build_client

triage = InboxTriage(build_client(settings), reply_drafter=my_llm_drafter)
items = triage.draft_replies(triage.surface(limit=20))
# Sending always requires an explicit call after human review:
# triage.send_reply(items[0].thread_id, items[0].draft_reply)
```

Replies are **never sent automatically** — `send_reply` is a separate, explicit
step.

## Architecture

The feature modules depend only on the `GojiberryClient` protocol
(`outreach/gojiberry/client.py`), so they run identically against the live REST
API (`GojiberryHTTPClient`) and the in-memory fake used in `tests/`. Metric logic
is pure and fully unit-tested.
```
outreach/gojiberry/
  client.py      # GojiberryClient protocol + HTTP implementation
  metrics.py     # pure campaignStatus helpers (reply/acceptance)
  dashboard.py   # CampaignDashboard → DashboardReport
  enrollment.py  # EnrollmentPipeline (source → enrich → add)
  triage.py      # InboxTriage (surface + draft)
```

"""Campaign runner for executing multi-step outreach sequences."""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional

from outreach.config import settings
from outreach.models import (
    Campaign,
    Contact,
    ContactStatus,
    Conversation,
    Message,
    MessageType,
)
from outreach.services.ai_engine import AIEngine
from outreach.services.database import Database
from outreach.services.email_sender import EmailSender

logger = logging.getLogger(__name__)


class CampaignRunner:
    """Runs outreach campaigns and manages daily sending."""

    def __init__(
        self,
        db: Database,
        email_sender: Optional[EmailSender] = None,
        ai_engine: Optional[AIEngine] = None,
    ):
        """Initialize campaign runner."""
        self.db = db
        self.email = email_sender or EmailSender()
        self.ai = ai_engine or AIEngine()

    async def run_daily_outreach(
        self,
        campaign_id: Optional[str] = None,
        dry_run: bool = False,
    ) -> dict:
        """Run daily outreach for a campaign or all active campaigns.

        Returns dict with stats on what was sent.
        """
        stats = {
            "emails_sent": 0,
            "emails_failed": 0,
            "followups_sent": 0,
            "contacts_processed": 0,
            "errors": [],
        }

        # Get campaigns to run
        if campaign_id:
            campaign = self.db.get_campaign(campaign_id)
            campaigns = [campaign] if campaign else []
        else:
            campaigns = self.db.get_active_campaigns()

        if not campaigns:
            logger.info("No active campaigns to run")
            return stats

        for campaign in campaigns:
            campaign_stats = await self._run_campaign(campaign, dry_run)
            stats["emails_sent"] += campaign_stats["emails_sent"]
            stats["emails_failed"] += campaign_stats["emails_failed"]
            stats["followups_sent"] += campaign_stats["followups_sent"]
            stats["contacts_processed"] += campaign_stats["contacts_processed"]
            stats["errors"].extend(campaign_stats["errors"])

        return stats

    async def _run_campaign(self, campaign: Campaign, dry_run: bool = False) -> dict:
        """Run a single campaign."""
        stats = {
            "emails_sent": 0,
            "emails_failed": 0,
            "followups_sent": 0,
            "contacts_processed": 0,
            "errors": [],
        }

        logger.info(f"Running campaign: {campaign.name}")

        # Check send window
        if campaign.respect_timezone:
            current_hour = datetime.now().hour
            if not (campaign.send_window_start <= current_hour < campaign.send_window_end):
                logger.info(
                    f"Outside send window ({campaign.send_window_start}-{campaign.send_window_end})"
                )
                return stats

        # Get daily limit remaining
        daily_sent = self._get_today_send_count()
        remaining = min(campaign.daily_limit, settings.daily_send_limit) - daily_sent

        if remaining <= 0:
            logger.info("Daily send limit reached")
            return stats

        # Process new contacts first
        new_contacts = self._get_contacts_for_campaign(campaign, limit=remaining // 2)

        for contact in new_contacts:
            if stats["emails_sent"] >= remaining:
                break

            result = await self._send_initial_outreach(contact, campaign, dry_run)
            stats["contacts_processed"] += 1

            if result["success"]:
                stats["emails_sent"] += 1
            else:
                stats["emails_failed"] += 1
                stats["errors"].append(result.get("error", "Unknown error"))

            # Delay between emails
            if not dry_run:
                await asyncio.sleep(settings.delay_between_emails_sec)

        # Process follow-ups
        remaining -= stats["emails_sent"]
        if remaining > 0:
            followup_contacts = self._get_contacts_for_followup(campaign, limit=remaining)

            for contact in followup_contacts:
                if stats["followups_sent"] >= remaining:
                    break

                result = await self._send_followup(contact, campaign, dry_run)
                stats["contacts_processed"] += 1

                if result["success"]:
                    stats["followups_sent"] += 1
                else:
                    stats["emails_failed"] += 1
                    stats["errors"].append(result.get("error", "Unknown error"))

                if not dry_run:
                    await asyncio.sleep(settings.delay_between_emails_sec)

        # Update campaign stats
        if not dry_run:
            campaign.emails_sent += stats["emails_sent"] + stats["followups_sent"]
            self.db.save_campaign(campaign)

        return stats

    async def _send_initial_outreach(
        self,
        contact: Contact,
        campaign: Campaign,
        dry_run: bool = False,
    ) -> dict:
        """Send initial outreach email to a contact."""
        try:
            # Get company if available
            company = None
            if contact.company_id:
                company = self.db.get_company(contact.company_id)

            # Generate personalized message
            campaign_context = {
                "value_proposition": campaign.value_proposition,
                "key_benefits": campaign.key_benefits,
                "tone": campaign.tone,
            }

            email_content = self.ai.generate_initial_outreach(
                contact=contact,
                company=company,
                campaign_context=campaign_context,
            )

            if dry_run:
                logger.info(f"[DRY RUN] Would send to {contact.email}: {email_content['subject']}")
                return {"success": True, "dry_run": True}

            # Create conversation
            conversation = Conversation(
                contact_id=contact.id,
                contact_email=contact.email,
                campaign_id=campaign.id,
                subject=email_content["subject"],
            )

            # Send email
            success, message = self.email.send_outreach_email(
                contact=contact,
                subject=email_content["subject"],
                body=email_content["body"],
                conversation=conversation,
            )

            if success and message:
                # Update records
                conversation.add_message(message)
                self.db.save_conversation(conversation)
                self.db.save_message(message)

                contact.status = ContactStatus.CONTACTED
                contact.last_contacted = datetime.now()
                contact.messages_sent += 1
                contact.campaign_id = campaign.id
                contact.current_step = 1
                contact.next_followup = datetime.now() + timedelta(
                    days=campaign.steps[0].delay_days if campaign.steps else 3
                )
                self.db.save_contact(contact)

                self.db.record_daily_stat("emails_sent")

                logger.info(f"Sent initial outreach to {contact.email}")
                return {"success": True}

            return {"success": False, "error": "Failed to send email"}

        except Exception as e:
            logger.error(f"Error sending to {contact.email}: {e}")
            return {"success": False, "error": str(e)}

    async def _send_followup(
        self,
        contact: Contact,
        campaign: Campaign,
        dry_run: bool = False,
    ) -> dict:
        """Send follow-up email to a contact."""
        try:
            # Find existing conversation
            conversations = self._find_conversations(contact.id)
            conversation = conversations[0] if conversations else None

            if not conversation:
                logger.warning(f"No conversation found for follow-up to {contact.email}")
                return {"success": False, "error": "No conversation found"}

            # Check if they replied (skip follow-up if so)
            if conversation.last_message_type == MessageType.INBOUND:
                logger.info(f"Skipping follow-up to {contact.email} - they replied")
                return {"success": True, "skipped": True}

            # Get company
            company = None
            if contact.company_id:
                company = self.db.get_company(contact.company_id)

            # Generate follow-up
            followup_number = contact.messages_sent
            email_content = self.ai.generate_followup(
                contact=contact,
                conversation=conversation,
                followup_number=followup_number,
                company=company,
            )

            if dry_run:
                logger.info(
                    f"[DRY RUN] Would send follow-up #{followup_number} to {contact.email}"
                )
                return {"success": True, "dry_run": True}

            # Send email
            success, message = self.email.send_outreach_email(
                contact=contact,
                subject=email_content["subject"],
                body=email_content["body"],
                conversation=conversation,
            )

            if success and message:
                conversation.add_message(message)
                self.db.save_conversation(conversation)
                self.db.save_message(message)

                contact.last_contacted = datetime.now()
                contact.messages_sent += 1
                contact.current_step += 1

                # Set next follow-up based on campaign steps
                if contact.current_step < len(campaign.steps):
                    next_step = campaign.steps[contact.current_step]
                    contact.next_followup = datetime.now() + timedelta(days=next_step.delay_days)
                else:
                    # No more steps
                    contact.next_followup = None

                self.db.save_contact(contact)
                self.db.record_daily_stat("emails_sent")

                logger.info(f"Sent follow-up #{followup_number} to {contact.email}")
                return {"success": True}

            return {"success": False, "error": "Failed to send follow-up"}

        except Exception as e:
            logger.error(f"Error sending follow-up to {contact.email}: {e}")
            return {"success": False, "error": str(e)}

    def _get_contacts_for_campaign(self, campaign: Campaign, limit: int) -> list[Contact]:
        """Get contacts eligible for initial outreach in this campaign."""
        all_contacts = self.db.get_contacts_for_outreach(limit=limit * 2)

        eligible = []
        for contact in all_contacts:
            # Check if contact matches campaign criteria
            if self._contact_matches_campaign(contact, campaign):
                eligible.append(contact)
                if len(eligible) >= limit:
                    break

        return eligible

    def _get_contacts_for_followup(self, campaign: Campaign, limit: int) -> list[Contact]:
        """Get contacts that need follow-up in this campaign."""
        followup_contacts = self.db.get_contacts_needing_followup()

        eligible = []
        for contact in followup_contacts:
            if contact.campaign_id == campaign.id:
                # Check if we haven't exceeded max follow-ups
                max_steps = len(campaign.steps) if campaign.steps else 3
                if contact.current_step < max_steps:
                    eligible.append(contact)
                    if len(eligible) >= limit:
                        break

        return eligible

    def _contact_matches_campaign(self, contact: Contact, campaign: Campaign) -> bool:
        """Check if a contact matches campaign targeting criteria."""
        # If no targeting, accept all
        if not campaign.target_industries and not campaign.target_titles:
            return True

        # Check industry
        if campaign.target_industries:
            if not contact.industry:
                return False
            if contact.industry.lower() not in [i.lower() for i in campaign.target_industries]:
                return False

        # Check title
        if campaign.target_titles:
            if not contact.title:
                return False
            title_lower = contact.title.lower()
            if not any(t.lower() in title_lower for t in campaign.target_titles):
                return False

        return True

    def _find_conversations(self, contact_id: str) -> list[Conversation]:
        """Find conversations for a contact."""
        cursor = self.db.conn.cursor()
        cursor.execute(
            "SELECT id FROM conversations WHERE contact_id = ? ORDER BY updated_at DESC",
            (contact_id,),
        )
        conversations = []
        for row in cursor.fetchall():
            conv = self.db.get_conversation(row["id"])
            if conv:
                conversations.append(conv)
        return conversations

    def _get_today_send_count(self) -> int:
        """Get number of emails sent today."""
        stats = self.db.get_daily_stats(days=1)
        if stats:
            return stats[0].get("emails_sent", 0)
        return 0

    def enroll_contacts(
        self,
        contact_ids: list[str],
        campaign_id: str,
    ) -> int:
        """Enroll contacts in a campaign."""
        campaign = self.db.get_campaign(campaign_id)
        if not campaign:
            return 0

        enrolled = 0
        for contact_id in contact_ids:
            contact = self.db.get_contact(contact_id)
            if contact and contact.status in [ContactStatus.NEW, ContactStatus.QUEUED]:
                contact.campaign_id = campaign_id
                contact.status = ContactStatus.QUEUED
                self.db.save_contact(contact)
                enrolled += 1

        campaign.contacts_enrolled += enrolled
        self.db.save_campaign(campaign)

        return enrolled

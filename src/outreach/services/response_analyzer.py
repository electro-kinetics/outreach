"""Response analyzer for handling inbound replies."""

import logging
from datetime import datetime, timedelta
from typing import Optional

from outreach.config import settings
from outreach.models import Contact, ContactStatus, Conversation, Message, MessageType
from outreach.services.ai_engine import AIEngine
from outreach.services.database import Database

logger = logging.getLogger(__name__)


class ResponseAnalyzer:
    """Analyzes incoming responses and determines next actions."""

    def __init__(self, db: Database, ai_engine: Optional[AIEngine] = None):
        """Initialize response analyzer."""
        self.db = db
        self.ai = ai_engine or AIEngine()

    def process_reply(
        self,
        from_email: str,
        subject: str,
        body: str,
        received_at: Optional[datetime] = None,
    ) -> dict:
        """Process an incoming reply email.

        Returns dict with analysis and recommended actions.
        """
        received_at = received_at or datetime.now()

        # Find the contact
        contact = self.db.get_contact_by_email(from_email)
        if not contact:
            logger.warning(f"Received reply from unknown contact: {from_email}")
            return {
                "success": False,
                "error": "Unknown contact",
                "email": from_email,
            }

        # Find or create conversation
        conversations = self._find_conversations_for_contact(contact.id)
        conversation = self._match_conversation(conversations, subject)

        if not conversation:
            # Create new conversation for this reply
            conversation = Conversation(
                contact_id=contact.id,
                contact_email=from_email,
                subject=subject,
                campaign_id=contact.campaign_id,
            )

        # Create message record
        message = Message(
            conversation_id=conversation.id,
            message_type=MessageType.INBOUND,
            subject=subject,
            body=body,
            from_email=from_email,
            to_email=settings.smtp_from_email,
            received_at=received_at,
        )

        # Analyze the reply with AI
        thread_context = conversation.get_thread_context()
        analysis = self.ai.analyze_reply(body, thread_context)

        # Update message with analysis
        message.sentiment = analysis["sentiment"]
        message.intent = analysis["intent"]
        message.key_points = analysis["key_points"]

        # Add message to conversation
        conversation.add_message(message)
        conversation.conversation_summary = self._generate_summary(conversation, analysis)
        conversation.next_action = analysis["suggested_action"]
        conversation.priority = analysis["priority"]

        # Update contact status based on intent
        self._update_contact_status(contact, analysis)

        # Generate suggested response if appropriate
        suggested_response = None
        if analysis["intent"] in ["interested", "question"]:
            response_data = self.ai.generate_response_to_reply(
                contact=contact,
                conversation=conversation,
                reply_content=body,
            )
            suggested_response = response_data
            message.suggested_response = response_data["body"]

        # Save everything
        self.db.save_message(message)
        self.db.save_conversation(conversation)
        self.db.save_contact(contact)
        self.db.record_daily_stat("replies_received")

        # Update campaign stats if applicable
        if contact.campaign_id:
            campaign = self.db.get_campaign(contact.campaign_id)
            if campaign:
                campaign.replies_received += 1
                self.db.save_campaign(campaign)

        return {
            "success": True,
            "contact": contact,
            "conversation": conversation,
            "message": message,
            "analysis": analysis,
            "suggested_response": suggested_response,
            "priority": analysis["priority"],
        }

    def get_pending_responses(self) -> list[dict]:
        """Get conversations that need a response from us.

        Returns list of dicts with conversation, contact, and suggested response.
        """
        pending = []

        # Get conversations where they replied and we haven't responded
        conversations = self.db.get_conversations_awaiting_reply()

        for conv in conversations:
            if conv.last_message_type == MessageType.INBOUND:
                contact = self.db.get_contact(conv.contact_id)
                if contact:
                    pending.append({
                        "conversation": conv,
                        "contact": contact,
                        "last_message": conv.messages[-1] if conv.messages else None,
                        "priority": conv.priority,
                        "next_action": conv.next_action,
                    })

        # Sort by priority (highest first)
        pending.sort(key=lambda x: x["priority"], reverse=True)

        return pending

    def generate_response(
        self,
        conversation_id: str,
    ) -> Optional[dict]:
        """Generate a response for a specific conversation.

        Returns dict with subject and body, or None if not applicable.
        """
        conversation = self.db.get_conversation(conversation_id)
        if not conversation:
            return None

        contact = self.db.get_contact(conversation.contact_id)
        if not contact:
            return None

        # Get the last inbound message
        last_inbound = None
        for msg in reversed(conversation.messages):
            if msg.message_type == MessageType.INBOUND:
                last_inbound = msg
                break

        if not last_inbound:
            return None

        # Generate response
        response_data = self.ai.generate_response_to_reply(
            contact=contact,
            conversation=conversation,
            reply_content=last_inbound.body,
        )

        return response_data

    def mark_as_converted(self, contact_id: str) -> bool:
        """Mark a contact as converted (signed up)."""
        contact = self.db.get_contact(contact_id)
        if not contact:
            return False

        contact.status = ContactStatus.CONVERTED
        self.db.save_contact(contact)
        self.db.record_daily_stat("conversions")

        # Update campaign stats
        if contact.campaign_id:
            campaign = self.db.get_campaign(contact.campaign_id)
            if campaign:
                campaign.conversions += 1
                self.db.save_campaign(campaign)

        return True

    def mark_as_not_interested(self, contact_id: str) -> bool:
        """Mark a contact as not interested."""
        contact = self.db.get_contact(contact_id)
        if not contact:
            return False

        contact.status = ContactStatus.NOT_INTERESTED
        self.db.save_contact(contact)
        return True

    def _find_conversations_for_contact(self, contact_id: str) -> list[Conversation]:
        """Find all conversations for a contact."""
        # This would ideally be a database query
        # For now, we'll get all and filter
        cursor = self.db.conn.cursor()
        cursor.execute(
            "SELECT id FROM conversations WHERE contact_id = ?",
            (contact_id,),
        )
        conversations = []
        for row in cursor.fetchall():
            conv = self.db.get_conversation(row["id"])
            if conv:
                conversations.append(conv)
        return conversations

    def _match_conversation(
        self,
        conversations: list[Conversation],
        subject: str,
    ) -> Optional[Conversation]:
        """Try to match a reply to an existing conversation by subject."""
        # Clean up subject (remove Re:, Fwd:, etc.)
        clean_subject = subject.lower()
        for prefix in ["re:", "fwd:", "fw:"]:
            clean_subject = clean_subject.replace(prefix, "").strip()

        for conv in conversations:
            conv_subject = conv.subject.lower()
            for prefix in ["re:", "fwd:", "fw:"]:
                conv_subject = conv_subject.replace(prefix, "").strip()

            if conv_subject == clean_subject:
                return conv

        # Return most recent if no match
        if conversations:
            return max(conversations, key=lambda c: c.updated_at)

        return None

    def _update_contact_status(self, contact: Contact, analysis: dict) -> None:
        """Update contact status based on reply analysis."""
        intent = analysis["intent"]
        priority = analysis["priority"]

        if intent == "interested" or priority >= 4:
            contact.status = ContactStatus.INTERESTED
            # Set follow-up for today/tomorrow
            contact.next_followup = datetime.now() + timedelta(hours=4)
        elif intent == "question":
            contact.status = ContactStatus.REPLIED
            contact.next_followup = datetime.now() + timedelta(hours=2)
        elif intent == "not_interested":
            contact.status = ContactStatus.NOT_INTERESTED
            contact.next_followup = None
        elif intent == "unsubscribe":
            contact.status = ContactStatus.UNSUBSCRIBED
            contact.next_followup = None
        else:
            contact.status = ContactStatus.REPLIED
            contact.next_followup = datetime.now() + timedelta(days=1)

        contact.messages_received += 1

    def _generate_summary(self, conversation: Conversation, analysis: dict) -> str:
        """Generate a brief summary of the conversation state."""
        intent = analysis["intent"]
        key_points = ", ".join(analysis["key_points"][:2]) if analysis["key_points"] else ""

        if intent == "interested":
            return f"Hot lead - showing interest. {key_points}"
        elif intent == "question":
            return f"Has questions: {key_points}"
        elif intent == "objection":
            return f"Has concerns: {key_points}"
        elif intent == "not_interested":
            return "Not interested at this time"
        else:
            return f"Replied: {key_points}"

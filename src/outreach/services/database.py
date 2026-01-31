"""SQLite database service for persistent storage."""

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

from outreach.models import (
    Campaign,
    CampaignStep,
    Company,
    Contact,
    ContactStatus,
    Conversation,
    Message,
)


class Database:
    """SQLite database for storing outreach data."""

    def __init__(self, db_path: Path):
        """Initialize database connection."""
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_tables()

    def _init_tables(self) -> None:
        """Create database tables if they don't exist."""
        cursor = self.conn.cursor()

        # Contacts table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS contacts (
                id TEXT PRIMARY KEY,
                email TEXT UNIQUE NOT NULL,
                first_name TEXT NOT NULL,
                last_name TEXT NOT NULL,
                title TEXT,
                company_id TEXT,
                company_name TEXT,
                linkedin_url TEXT,
                phone TEXT,
                industry TEXT,
                company_size TEXT,
                location TEXT,
                pain_points TEXT,
                interests TEXT,
                notes TEXT,
                status TEXT DEFAULT 'new',
                last_contacted TEXT,
                next_followup TEXT,
                messages_sent INTEGER DEFAULT 0,
                messages_received INTEGER DEFAULT 0,
                campaign_id TEXT,
                current_step INTEGER DEFAULT 0,
                source TEXT,
                tags TEXT,
                created_at TEXT,
                updated_at TEXT
            )
        """)

        # Companies table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS companies (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                domain TEXT,
                website TEXT,
                linkedin_url TEXT,
                industry TEXT,
                size TEXT,
                employee_count INTEGER,
                revenue TEXT,
                founded_year INTEGER,
                location TEXT,
                headquarters TEXT,
                description TEXT,
                technologies TEXT,
                pain_points TEXT,
                recent_news TEXT,
                competitors TEXT,
                why_target TEXT,
                value_proposition TEXT,
                decision_makers TEXT,
                tags TEXT,
                notes TEXT,
                created_at TEXT,
                updated_at TEXT
            )
        """)

        # Conversations table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                contact_id TEXT NOT NULL,
                contact_email TEXT NOT NULL,
                campaign_id TEXT,
                subject TEXT NOT NULL,
                is_active INTEGER DEFAULT 1,
                last_message_type TEXT,
                last_message_at TEXT,
                awaiting_reply INTEGER DEFAULT 0,
                conversation_summary TEXT,
                next_action TEXT,
                priority INTEGER DEFAULT 0,
                created_at TEXT,
                updated_at TEXT,
                FOREIGN KEY (contact_id) REFERENCES contacts(id)
            )
        """)

        # Messages table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                message_type TEXT NOT NULL,
                subject TEXT,
                body TEXT NOT NULL,
                html_body TEXT,
                from_email TEXT,
                to_email TEXT,
                cc TEXT,
                message_id TEXT,
                in_reply_to TEXT,
                sentiment TEXT,
                intent TEXT,
                key_points TEXT,
                suggested_response TEXT,
                sent_at TEXT,
                received_at TEXT,
                opened_at TEXT,
                clicked_at TEXT,
                created_at TEXT,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id)
            )
        """)

        # Campaigns table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS campaigns (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT,
                target_industries TEXT,
                target_titles TEXT,
                target_company_sizes TEXT,
                steps TEXT,
                is_active INTEGER DEFAULT 1,
                daily_limit INTEGER DEFAULT 50,
                respect_timezone INTEGER DEFAULT 1,
                send_window_start INTEGER DEFAULT 9,
                send_window_end INTEGER DEFAULT 17,
                tone TEXT DEFAULT 'professional',
                value_proposition TEXT,
                key_benefits TEXT,
                common_objections TEXT,
                contacts_enrolled INTEGER DEFAULT 0,
                emails_sent INTEGER DEFAULT 0,
                replies_received INTEGER DEFAULT 0,
                conversions INTEGER DEFAULT 0,
                created_at TEXT,
                updated_at TEXT
            )
        """)

        # Daily stats table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS daily_stats (
                date TEXT PRIMARY KEY,
                emails_sent INTEGER DEFAULT 0,
                replies_received INTEGER DEFAULT 0,
                conversions INTEGER DEFAULT 0,
                bounces INTEGER DEFAULT 0
            )
        """)

        self.conn.commit()

    def _serialize_list(self, items: list) -> str:
        """Serialize a list to JSON string."""
        return json.dumps(items) if items else "[]"

    def _deserialize_list(self, data: Optional[str]) -> list:
        """Deserialize JSON string to list."""
        if not data:
            return []
        return json.loads(data)

    def _serialize_dict(self, items: dict) -> str:
        """Serialize a dict to JSON string."""
        return json.dumps(items) if items else "{}"

    def _deserialize_dict(self, data: Optional[str]) -> dict:
        """Deserialize JSON string to dict."""
        if not data:
            return {}
        return json.loads(data)

    # Contact operations
    def save_contact(self, contact: Contact) -> None:
        """Save or update a contact."""
        contact.updated_at = datetime.now()
        cursor = self.conn.cursor()
        cursor.execute(
            """
            INSERT OR REPLACE INTO contacts (
                id, email, first_name, last_name, title, company_id, company_name,
                linkedin_url, phone, industry, company_size, location, pain_points,
                interests, notes, status, last_contacted, next_followup, messages_sent,
                messages_received, campaign_id, current_step, source, tags, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                contact.id,
                contact.email,
                contact.first_name,
                contact.last_name,
                contact.title,
                contact.company_id,
                contact.company_name,
                contact.linkedin_url,
                contact.phone,
                contact.industry,
                contact.company_size,
                contact.location,
                self._serialize_list(contact.pain_points) if contact.pain_points else None,
                self._serialize_list(contact.interests) if contact.interests else None,
                contact.notes,
                contact.status.value,
                contact.last_contacted.isoformat() if contact.last_contacted else None,
                contact.next_followup.isoformat() if contact.next_followup else None,
                contact.messages_sent,
                contact.messages_received,
                contact.campaign_id,
                contact.current_step,
                contact.source,
                self._serialize_list(contact.tags),
                contact.created_at.isoformat(),
                contact.updated_at.isoformat(),
            ),
        )
        self.conn.commit()

    def get_contact(self, contact_id: str) -> Optional[Contact]:
        """Get a contact by ID."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM contacts WHERE id = ?", (contact_id,))
        row = cursor.fetchone()
        if row:
            return self._row_to_contact(row)
        return None

    def get_contact_by_email(self, email: str) -> Optional[Contact]:
        """Get a contact by email."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM contacts WHERE email = ?", (email,))
        row = cursor.fetchone()
        if row:
            return self._row_to_contact(row)
        return None

    def get_contacts_for_outreach(self, limit: int = 50) -> list[Contact]:
        """Get contacts ready for outreach."""
        cursor = self.conn.cursor()
        cursor.execute(
            """
            SELECT * FROM contacts
            WHERE status IN ('new', 'queued')
            ORDER BY created_at ASC
            LIMIT ?
        """,
            (limit,),
        )
        return [self._row_to_contact(row) for row in cursor.fetchall()]

    def get_contacts_needing_followup(self) -> list[Contact]:
        """Get contacts that need follow-up."""
        cursor = self.conn.cursor()
        now = datetime.now().isoformat()
        cursor.execute(
            """
            SELECT * FROM contacts
            WHERE status IN ('contacted', 'replied', 'interested')
            AND (next_followup IS NULL OR next_followup <= ?)
            ORDER BY next_followup ASC
        """,
            (now,),
        )
        return [self._row_to_contact(row) for row in cursor.fetchall()]

    def get_all_contacts(self) -> list[Contact]:
        """Get all contacts."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM contacts ORDER BY created_at DESC")
        return [self._row_to_contact(row) for row in cursor.fetchall()]

    def _row_to_contact(self, row: sqlite3.Row) -> Contact:
        """Convert database row to Contact model."""
        return Contact(
            id=row["id"],
            email=row["email"],
            first_name=row["first_name"],
            last_name=row["last_name"],
            title=row["title"],
            company_id=row["company_id"],
            company_name=row["company_name"],
            linkedin_url=row["linkedin_url"],
            phone=row["phone"],
            industry=row["industry"],
            company_size=row["company_size"],
            location=row["location"],
            pain_points=self._deserialize_list(row["pain_points"]),
            interests=self._deserialize_list(row["interests"]),
            notes=row["notes"],
            status=ContactStatus(row["status"]),
            last_contacted=datetime.fromisoformat(row["last_contacted"])
            if row["last_contacted"]
            else None,
            next_followup=datetime.fromisoformat(row["next_followup"])
            if row["next_followup"]
            else None,
            messages_sent=row["messages_sent"],
            messages_received=row["messages_received"],
            campaign_id=row["campaign_id"],
            current_step=row["current_step"],
            source=row["source"],
            tags=self._deserialize_list(row["tags"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    # Company operations
    def save_company(self, company: Company) -> None:
        """Save or update a company."""
        company.updated_at = datetime.now()
        cursor = self.conn.cursor()
        cursor.execute(
            """
            INSERT OR REPLACE INTO companies (
                id, name, domain, website, linkedin_url, industry, size, employee_count,
                revenue, founded_year, location, headquarters, description, technologies,
                pain_points, recent_news, competitors, why_target, value_proposition,
                decision_makers, tags, notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                company.id,
                company.name,
                company.domain,
                str(company.website) if company.website else None,
                company.linkedin_url,
                company.industry,
                company.size,
                company.employee_count,
                company.revenue,
                company.founded_year,
                company.location,
                company.headquarters,
                company.description,
                self._serialize_list(company.technologies),
                self._serialize_list(company.pain_points),
                self._serialize_list(company.recent_news),
                self._serialize_list(company.competitors),
                company.why_target,
                company.value_proposition,
                self._serialize_list(company.decision_makers),
                self._serialize_list(company.tags),
                company.notes,
                company.created_at.isoformat(),
                company.updated_at.isoformat(),
            ),
        )
        self.conn.commit()

    def get_company(self, company_id: str) -> Optional[Company]:
        """Get a company by ID."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM companies WHERE id = ?", (company_id,))
        row = cursor.fetchone()
        if row:
            return self._row_to_company(row)
        return None

    def get_all_companies(self) -> list[Company]:
        """Get all companies."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM companies ORDER BY name ASC")
        return [self._row_to_company(row) for row in cursor.fetchall()]

    def _row_to_company(self, row: sqlite3.Row) -> Company:
        """Convert database row to Company model."""
        return Company(
            id=row["id"],
            name=row["name"],
            domain=row["domain"],
            website=row["website"],
            linkedin_url=row["linkedin_url"],
            industry=row["industry"],
            size=row["size"],
            employee_count=row["employee_count"],
            revenue=row["revenue"],
            founded_year=row["founded_year"],
            location=row["location"],
            headquarters=row["headquarters"],
            description=row["description"],
            technologies=self._deserialize_list(row["technologies"]),
            pain_points=self._deserialize_list(row["pain_points"]),
            recent_news=self._deserialize_list(row["recent_news"]),
            competitors=self._deserialize_list(row["competitors"]),
            why_target=row["why_target"],
            value_proposition=row["value_proposition"],
            decision_makers=self._deserialize_list(row["decision_makers"]),
            tags=self._deserialize_list(row["tags"]),
            notes=row["notes"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    # Conversation operations
    def save_conversation(self, conversation: Conversation) -> None:
        """Save or update a conversation."""
        conversation.updated_at = datetime.now()
        cursor = self.conn.cursor()
        cursor.execute(
            """
            INSERT OR REPLACE INTO conversations (
                id, contact_id, contact_email, campaign_id, subject, is_active,
                last_message_type, last_message_at, awaiting_reply, conversation_summary,
                next_action, priority, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                conversation.id,
                conversation.contact_id,
                conversation.contact_email,
                conversation.campaign_id,
                conversation.subject,
                1 if conversation.is_active else 0,
                conversation.last_message_type.value if conversation.last_message_type else None,
                conversation.last_message_at.isoformat() if conversation.last_message_at else None,
                1 if conversation.awaiting_reply else 0,
                conversation.conversation_summary,
                conversation.next_action,
                conversation.priority,
                conversation.created_at.isoformat(),
                conversation.updated_at.isoformat(),
            ),
        )
        self.conn.commit()

    def save_message(self, message: Message) -> None:
        """Save a message."""
        cursor = self.conn.cursor()
        cursor.execute(
            """
            INSERT OR REPLACE INTO messages (
                id, conversation_id, message_type, subject, body, html_body, from_email,
                to_email, cc, message_id, in_reply_to, sentiment, intent, key_points,
                suggested_response, sent_at, received_at, opened_at, clicked_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                message.id,
                message.conversation_id,
                message.message_type.value,
                message.subject,
                message.body,
                message.html_body,
                message.from_email,
                message.to_email,
                self._serialize_list(message.cc),
                message.message_id,
                message.in_reply_to,
                message.sentiment,
                message.intent,
                self._serialize_list(message.key_points),
                message.suggested_response,
                message.sent_at.isoformat() if message.sent_at else None,
                message.received_at.isoformat() if message.received_at else None,
                message.opened_at.isoformat() if message.opened_at else None,
                message.clicked_at.isoformat() if message.clicked_at else None,
                message.created_at.isoformat(),
            ),
        )
        self.conn.commit()

    def get_conversation(self, conversation_id: str) -> Optional[Conversation]:
        """Get a conversation by ID."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,))
        row = cursor.fetchone()
        if row:
            conv = self._row_to_conversation(row)
            # Load messages
            cursor.execute(
                "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC",
                (conversation_id,),
            )
            conv.messages = [self._row_to_message(msg_row) for msg_row in cursor.fetchall()]
            return conv
        return None

    def get_conversations_awaiting_reply(self) -> list[Conversation]:
        """Get conversations waiting for replies."""
        cursor = self.conn.cursor()
        cursor.execute(
            """
            SELECT * FROM conversations
            WHERE awaiting_reply = 1 AND is_active = 1
            ORDER BY last_message_at DESC
        """
        )
        conversations = []
        for row in cursor.fetchall():
            conv = self._row_to_conversation(row)
            cursor.execute(
                "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC",
                (conv.id,),
            )
            conv.messages = [self._row_to_message(msg_row) for msg_row in cursor.fetchall()]
            conversations.append(conv)
        return conversations

    def _row_to_conversation(self, row: sqlite3.Row) -> Conversation:
        """Convert database row to Conversation model."""
        from outreach.models.conversation import MessageType

        return Conversation(
            id=row["id"],
            contact_id=row["contact_id"],
            contact_email=row["contact_email"],
            campaign_id=row["campaign_id"],
            subject=row["subject"],
            is_active=bool(row["is_active"]),
            last_message_type=MessageType(row["last_message_type"])
            if row["last_message_type"]
            else None,
            last_message_at=datetime.fromisoformat(row["last_message_at"])
            if row["last_message_at"]
            else None,
            awaiting_reply=bool(row["awaiting_reply"]),
            conversation_summary=row["conversation_summary"],
            next_action=row["next_action"],
            priority=row["priority"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def _row_to_message(self, row: sqlite3.Row) -> Message:
        """Convert database row to Message model."""
        from outreach.models.conversation import MessageType

        return Message(
            id=row["id"],
            conversation_id=row["conversation_id"],
            message_type=MessageType(row["message_type"]),
            subject=row["subject"],
            body=row["body"],
            html_body=row["html_body"],
            from_email=row["from_email"],
            to_email=row["to_email"],
            cc=self._deserialize_list(row["cc"]),
            message_id=row["message_id"],
            in_reply_to=row["in_reply_to"],
            sentiment=row["sentiment"],
            intent=row["intent"],
            key_points=self._deserialize_list(row["key_points"]),
            suggested_response=row["suggested_response"],
            sent_at=datetime.fromisoformat(row["sent_at"]) if row["sent_at"] else None,
            received_at=datetime.fromisoformat(row["received_at"]) if row["received_at"] else None,
            opened_at=datetime.fromisoformat(row["opened_at"]) if row["opened_at"] else None,
            clicked_at=datetime.fromisoformat(row["clicked_at"]) if row["clicked_at"] else None,
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    # Campaign operations
    def save_campaign(self, campaign: Campaign) -> None:
        """Save or update a campaign."""
        campaign.updated_at = datetime.now()
        cursor = self.conn.cursor()
        # Serialize steps
        steps_data = [step.model_dump() for step in campaign.steps]
        cursor.execute(
            """
            INSERT OR REPLACE INTO campaigns (
                id, name, description, target_industries, target_titles, target_company_sizes,
                steps, is_active, daily_limit, respect_timezone, send_window_start, send_window_end,
                tone, value_proposition, key_benefits, common_objections, contacts_enrolled,
                emails_sent, replies_received, conversions, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                campaign.id,
                campaign.name,
                campaign.description,
                self._serialize_list(campaign.target_industries),
                self._serialize_list(campaign.target_titles),
                self._serialize_list(campaign.target_company_sizes),
                json.dumps(steps_data),
                1 if campaign.is_active else 0,
                campaign.daily_limit,
                1 if campaign.respect_timezone else 0,
                campaign.send_window_start,
                campaign.send_window_end,
                campaign.tone,
                campaign.value_proposition,
                self._serialize_list(campaign.key_benefits),
                self._serialize_dict(campaign.common_objections),
                campaign.contacts_enrolled,
                campaign.emails_sent,
                campaign.replies_received,
                campaign.conversions,
                campaign.created_at.isoformat(),
                campaign.updated_at.isoformat(),
            ),
        )
        self.conn.commit()

    def get_campaign(self, campaign_id: str) -> Optional[Campaign]:
        """Get a campaign by ID."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM campaigns WHERE id = ?", (campaign_id,))
        row = cursor.fetchone()
        if row:
            return self._row_to_campaign(row)
        return None

    def get_active_campaigns(self) -> list[Campaign]:
        """Get all active campaigns."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM campaigns WHERE is_active = 1 ORDER BY created_at DESC")
        return [self._row_to_campaign(row) for row in cursor.fetchall()]

    def _row_to_campaign(self, row: sqlite3.Row) -> Campaign:
        """Convert database row to Campaign model."""
        steps_data = json.loads(row["steps"]) if row["steps"] else []
        steps = [CampaignStep(**step) for step in steps_data]
        return Campaign(
            id=row["id"],
            name=row["name"],
            description=row["description"],
            target_industries=self._deserialize_list(row["target_industries"]),
            target_titles=self._deserialize_list(row["target_titles"]),
            target_company_sizes=self._deserialize_list(row["target_company_sizes"]),
            steps=steps,
            is_active=bool(row["is_active"]),
            daily_limit=row["daily_limit"],
            respect_timezone=bool(row["respect_timezone"]),
            send_window_start=row["send_window_start"],
            send_window_end=row["send_window_end"],
            tone=row["tone"],
            value_proposition=row["value_proposition"],
            key_benefits=self._deserialize_list(row["key_benefits"]),
            common_objections=self._deserialize_dict(row["common_objections"]),
            contacts_enrolled=row["contacts_enrolled"],
            emails_sent=row["emails_sent"],
            replies_received=row["replies_received"],
            conversions=row["conversions"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    # Stats
    def record_daily_stat(self, stat_type: str, increment: int = 1) -> None:
        """Record a daily statistic."""
        today = datetime.now().strftime("%Y-%m-%d")
        cursor = self.conn.cursor()
        cursor.execute(
            """
            INSERT INTO daily_stats (date, {stat}) VALUES (?, ?)
            ON CONFLICT(date) DO UPDATE SET {stat} = {stat} + ?
        """.format(stat=stat_type),
            (today, increment, increment),
        )
        self.conn.commit()

    def get_daily_stats(self, days: int = 30) -> list[dict]:
        """Get daily stats for the last N days."""
        cursor = self.conn.cursor()
        cursor.execute(
            """
            SELECT * FROM daily_stats
            ORDER BY date DESC
            LIMIT ?
        """,
            (days,),
        )
        return [dict(row) for row in cursor.fetchall()]

    def close(self) -> None:
        """Close database connection."""
        self.conn.close()

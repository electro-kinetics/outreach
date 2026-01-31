"""Email sending service using SMTP."""

import asyncio
import logging
import smtplib
import ssl
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional
import uuid

from outreach.config import settings
from outreach.models import Contact, Conversation, Message, MessageType

logger = logging.getLogger(__name__)


class EmailSender:
    """Service for sending emails via SMTP."""

    def __init__(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ):
        """Initialize email sender with SMTP credentials."""
        self.host = host or settings.smtp_host
        self.port = port or settings.smtp_port
        self.username = username or settings.smtp_username
        self.password = password or settings.smtp_password
        self.from_name = settings.smtp_from_name
        self.from_email = settings.smtp_from_email
        self.use_tls = settings.smtp_use_tls

    def send_email(
        self,
        to_email: str,
        subject: str,
        body: str,
        html_body: Optional[str] = None,
        cc: Optional[list[str]] = None,
        reply_to: Optional[str] = None,
        in_reply_to: Optional[str] = None,
        references: Optional[str] = None,
    ) -> dict:
        """Send an email and return result with message ID.

        Returns dict with 'success', 'message_id', 'error' keys.
        """
        try:
            msg = self._create_message(
                to_email=to_email,
                subject=subject,
                body=body,
                html_body=html_body,
                cc=cc,
                reply_to=reply_to,
                in_reply_to=in_reply_to,
                references=references,
            )

            # Generate message ID
            message_id = f"<{uuid.uuid4()}@{self.from_email.split('@')[1]}>"
            msg["Message-ID"] = message_id

            # Send via SMTP
            self._send_smtp(msg, to_email, cc)

            logger.info(f"Email sent successfully to {to_email}")
            return {
                "success": True,
                "message_id": message_id,
                "error": None,
            }

        except smtplib.SMTPRecipientsRefused as e:
            logger.error(f"Recipient refused: {to_email} - {e}")
            return {
                "success": False,
                "message_id": None,
                "error": f"Recipient refused: {e}",
                "bounce": True,
            }
        except smtplib.SMTPException as e:
            logger.error(f"SMTP error sending to {to_email}: {e}")
            return {
                "success": False,
                "message_id": None,
                "error": f"SMTP error: {e}",
            }
        except Exception as e:
            logger.error(f"Error sending email to {to_email}: {e}")
            return {
                "success": False,
                "message_id": None,
                "error": str(e),
            }

    def send_outreach_email(
        self,
        contact: Contact,
        subject: str,
        body: str,
        conversation: Optional[Conversation] = None,
    ) -> tuple[bool, Optional[Message]]:
        """Send an outreach email to a contact and create a Message record.

        Returns (success, message) tuple.
        """
        # Check for existing thread
        in_reply_to = None
        references = None
        if conversation and conversation.messages:
            last_msg = conversation.messages[-1]
            if last_msg.message_id:
                in_reply_to = last_msg.message_id
                references = last_msg.message_id

        result = self.send_email(
            to_email=contact.email,
            subject=subject,
            body=body,
            in_reply_to=in_reply_to,
            references=references,
        )

        if result["success"]:
            message = Message(
                conversation_id=conversation.id if conversation else "",
                message_type=MessageType.OUTBOUND,
                subject=subject,
                body=body,
                from_email=self.from_email,
                to_email=contact.email,
                message_id=result["message_id"],
                in_reply_to=in_reply_to,
                sent_at=datetime.now(),
            )
            return True, message

        return False, None

    async def send_batch(
        self,
        emails: list[dict],
        delay_seconds: int = 30,
    ) -> list[dict]:
        """Send a batch of emails with delay between each.

        Each email dict should have: to_email, subject, body, contact (optional)
        Returns list of results.
        """
        results = []

        for i, email in enumerate(emails):
            result = self.send_email(
                to_email=email["to_email"],
                subject=email["subject"],
                body=email["body"],
                html_body=email.get("html_body"),
            )
            result["contact_id"] = email.get("contact_id")
            results.append(result)

            # Delay between emails (except after last one)
            if i < len(emails) - 1:
                await asyncio.sleep(delay_seconds)

        return results

    def test_connection(self) -> tuple[bool, str]:
        """Test SMTP connection.

        Returns (success, message) tuple.
        """
        try:
            if self.use_tls:
                context = ssl.create_default_context()
                with smtplib.SMTP(self.host, self.port) as server:
                    server.starttls(context=context)
                    server.login(self.username, self.password)
            else:
                with smtplib.SMTP_SSL(self.host, self.port) as server:
                    server.login(self.username, self.password)

            return True, "Connection successful"
        except Exception as e:
            return False, str(e)

    def _create_message(
        self,
        to_email: str,
        subject: str,
        body: str,
        html_body: Optional[str] = None,
        cc: Optional[list[str]] = None,
        reply_to: Optional[str] = None,
        in_reply_to: Optional[str] = None,
        references: Optional[str] = None,
    ) -> MIMEMultipart:
        """Create email message."""
        msg = MIMEMultipart("alternative")

        # Headers
        msg["Subject"] = subject
        msg["From"] = f"{self.from_name} <{self.from_email}>"
        msg["To"] = to_email

        if cc:
            msg["Cc"] = ", ".join(cc)

        if reply_to:
            msg["Reply-To"] = reply_to

        # Threading headers
        if in_reply_to:
            msg["In-Reply-To"] = in_reply_to
        if references:
            msg["References"] = references

        # Body
        msg.attach(MIMEText(body, "plain"))

        if html_body:
            msg.attach(MIMEText(html_body, "html"))

        return msg

    def _send_smtp(
        self,
        msg: MIMEMultipart,
        to_email: str,
        cc: Optional[list[str]] = None,
    ) -> None:
        """Send message via SMTP."""
        recipients = [to_email]
        if cc:
            recipients.extend(cc)

        if self.use_tls:
            context = ssl.create_default_context()
            with smtplib.SMTP(self.host, self.port) as server:
                server.starttls(context=context)
                server.login(self.username, self.password)
                server.sendmail(self.from_email, recipients, msg.as_string())
        else:
            context = ssl.create_default_context()
            with smtplib.SMTP_SSL(self.host, self.port, context=context) as server:
                server.login(self.username, self.password)
                server.sendmail(self.from_email, recipients, msg.as_string())

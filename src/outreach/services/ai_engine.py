"""AI-powered message generation engine using Claude."""

from typing import Optional

import anthropic

from outreach.config import settings
from outreach.models import Company, Contact, Conversation


class AIEngine:
    """AI engine for generating personalized outreach messages."""

    def __init__(self, api_key: Optional[str] = None):
        """Initialize the AI engine."""
        self.api_key = api_key or settings.anthropic_api_key
        self.client = anthropic.Anthropic(api_key=self.api_key)
        self.model = "claude-sonnet-4-20250514"

    def generate_initial_outreach(
        self,
        contact: Contact,
        company: Optional[Company] = None,
        campaign_context: Optional[dict] = None,
    ) -> dict[str, str]:
        """Generate a personalized initial outreach message.

        Returns dict with 'subject' and 'body' keys.
        """
        context = self._build_context(contact, company, campaign_context)

        prompt = f"""You are an expert sales copywriter creating a personalized cold outreach email.

CONTEXT ABOUT THE SENDER:
- Name: {settings.your_name}
- Title: {settings.your_title}
- Company: {settings.company_name}
- What we do: {settings.company_description}
{f"- Sign up link: {settings.signup_link}" if settings.signup_link else ""}

CONTEXT ABOUT THE RECIPIENT:
{context}

CAMPAIGN CONTEXT:
{campaign_context.get('value_proposition', 'Help businesses grow through our services') if campaign_context else 'Help businesses grow through our services'}
Key benefits: {campaign_context.get('key_benefits', []) if campaign_context else []}
Tone: {campaign_context.get('tone', 'professional') if campaign_context else 'professional'}

INSTRUCTIONS:
1. Write a SHORT, personalized cold email (max 100 words for body)
2. Reference something specific about their company/role if possible
3. Focus on value and outcomes, not features
4. NO generic "Hey {{{{first_name}}}}" - make it feel genuinely personal
5. Include a soft CTA - they can sign up to learn more, NOT a meeting request
6. Be conversational, not salesy
7. Subject line should be intriguing but not clickbait (max 50 chars)

OUTPUT FORMAT (use exactly this format):
SUBJECT: [Your subject line here]
BODY:
[Your email body here]

Best,
{settings.your_name}"""

        response = self.client.messages.create(
            model=self.model,
            max_tokens=500,
            messages=[{"role": "user", "content": prompt}],
        )

        return self._parse_email_response(response.content[0].text)

    def generate_followup(
        self,
        contact: Contact,
        conversation: Conversation,
        followup_number: int = 1,
        company: Optional[Company] = None,
    ) -> dict[str, str]:
        """Generate a follow-up message based on conversation history.

        Returns dict with 'subject' and 'body' keys.
        """
        thread_context = conversation.get_thread_context()
        contact_context = self._build_context(contact, company)

        prompt = f"""You are an expert sales copywriter creating a follow-up email.

CONTEXT ABOUT THE SENDER:
- Name: {settings.your_name}
- Company: {settings.company_name}
{f"- Sign up link: {settings.signup_link}" if settings.signup_link else ""}

CONTACT INFO:
{contact_context}

PREVIOUS CONVERSATION:
{thread_context}

This is follow-up #{followup_number}.

INSTRUCTIONS:
1. Reference the previous email naturally
2. Provide additional value or a new angle
3. Keep it SHORT (max 75 words)
4. Don't be pushy or guilt-trippy
5. For follow-up #1: Add new value/insight
6. For follow-up #2: Try a different angle or share a quick win story
7. For follow-up #3+: Keep it very brief, one last touch
8. Soft CTA - invite them to sign up if interested

OUTPUT FORMAT:
SUBJECT: [Re: original subject or new engaging subject]
BODY:
[Your follow-up body here]

Best,
{settings.your_name}"""

        response = self.client.messages.create(
            model=self.model,
            max_tokens=400,
            messages=[{"role": "user", "content": prompt}],
        )

        return self._parse_email_response(response.content[0].text)

    def generate_response_to_reply(
        self,
        contact: Contact,
        conversation: Conversation,
        reply_content: str,
        company: Optional[Company] = None,
    ) -> dict[str, str]:
        """Generate a response to a reply from the contact.

        Returns dict with 'subject', 'body', and 'analysis' keys.
        """
        thread_context = conversation.get_thread_context()
        contact_context = self._build_context(contact, company)

        prompt = f"""You are an expert sales professional responding to a prospect's reply.

CONTEXT ABOUT THE SENDER:
- Name: {settings.your_name}
- Company: {settings.company_name}
- What we do: {settings.company_description}
{f"- Sign up link: {settings.signup_link}" if settings.signup_link else ""}

CONTACT INFO:
{contact_context}

CONVERSATION HISTORY:
{thread_context}

THEIR LATEST REPLY:
{reply_content}

INSTRUCTIONS:
1. First, analyze their reply for intent (interested, question, objection, not_interested)
2. Respond appropriately:
   - If interested: Guide them to sign up, offer to help with setup
   - If question: Answer clearly and concisely, then guide to next step
   - If objection: Address it honestly, don't be pushy
   - If not interested: Thank them gracefully, leave door open
3. Keep response SHORT (max 100 words)
4. Be helpful and conversational, not salesy
5. Remember: they sign up themselves, you do the work for them

OUTPUT FORMAT:
ANALYSIS:
Intent: [interested/question/objection/not_interested]
Key points: [what they're asking/concerned about]
Recommended action: [what to do next]

SUBJECT: Re: [original subject]
BODY:
[Your response here]

Best,
{settings.your_name}"""

        response = self.client.messages.create(
            model=self.model,
            max_tokens=600,
            messages=[{"role": "user", "content": prompt}],
        )

        return self._parse_response_with_analysis(response.content[0].text)

    def analyze_reply(self, reply_content: str, conversation_context: str = "") -> dict:
        """Analyze an incoming reply for sentiment and intent.

        Returns dict with 'sentiment', 'intent', 'key_points', 'priority'.
        """
        prompt = f"""Analyze this email reply from a sales prospect.

CONVERSATION CONTEXT:
{conversation_context}

THEIR REPLY:
{reply_content}

Analyze and respond in this exact format:
SENTIMENT: [positive/negative/neutral]
INTENT: [interested/question/objection/not_interested/auto_reply/unsubscribe]
KEY_POINTS: [bullet points of what they're saying/asking]
PRIORITY: [1-5, where 5 is hot lead, 1 is cold/unsubscribe]
SUGGESTED_ACTION: [what should we do next]"""

        response = self.client.messages.create(
            model=self.model,
            max_tokens=300,
            messages=[{"role": "user", "content": prompt}],
        )

        return self._parse_analysis(response.content[0].text)

    def personalize_template(
        self,
        template: str,
        contact: Contact,
        company: Optional[Company] = None,
    ) -> str:
        """Personalize a template using AI for natural variable replacement.

        Unlike simple find/replace, this makes substitutions feel natural.
        """
        context = self._build_context(contact, company)

        prompt = f"""Personalize this email template for a specific recipient.

TEMPLATE:
{template}

RECIPIENT INFO:
{context}

SENDER INFO:
- Name: {settings.your_name}
- Company: {settings.company_name}

INSTRUCTIONS:
1. Replace any placeholder variables naturally
2. If the template references their company/role, make it specific
3. Keep the same structure and length
4. Make it feel personally written, not templated
5. Don't add anything not in the original template

OUTPUT: Just the personalized email, nothing else."""

        response = self.client.messages.create(
            model=self.model,
            max_tokens=500,
            messages=[{"role": "user", "content": prompt}],
        )

        return response.content[0].text.strip()

    def _build_context(
        self,
        contact: Contact,
        company: Optional[Company] = None,
        extra: Optional[dict] = None,
    ) -> str:
        """Build context string for AI prompts."""
        parts = [
            f"- Name: {contact.full_name}",
            f"- Email: {contact.email}",
        ]

        if contact.title:
            parts.append(f"- Title: {contact.title}")

        if contact.company_name:
            parts.append(f"- Company: {contact.company_name}")

        if contact.industry:
            parts.append(f"- Industry: {contact.industry}")

        if contact.location:
            parts.append(f"- Location: {contact.location}")

        if contact.pain_points:
            parts.append(f"- Known pain points: {', '.join(contact.pain_points)}")

        if contact.interests:
            parts.append(f"- Interests: {', '.join(contact.interests)}")

        if contact.notes:
            parts.append(f"- Notes: {contact.notes}")

        if company:
            parts.append("\nCOMPANY DETAILS:")
            if company.description:
                parts.append(f"- About: {company.description}")
            if company.size:
                parts.append(f"- Size: {company.size}")
            if company.technologies:
                parts.append(f"- Tech stack: {', '.join(company.technologies)}")
            if company.pain_points:
                parts.append(f"- Company pain points: {', '.join(company.pain_points)}")
            if company.recent_news:
                parts.append(f"- Recent news: {', '.join(company.recent_news[:2])}")
            if company.why_target:
                parts.append(f"- Why good fit: {company.why_target}")

        return "\n".join(parts)

    def _parse_email_response(self, response: str) -> dict[str, str]:
        """Parse AI response into subject and body."""
        lines = response.strip().split("\n")
        subject = ""
        body_lines = []
        in_body = False

        for line in lines:
            if line.startswith("SUBJECT:"):
                subject = line.replace("SUBJECT:", "").strip()
            elif line.startswith("BODY:"):
                in_body = True
            elif in_body:
                body_lines.append(line)

        body = "\n".join(body_lines).strip()

        return {"subject": subject, "body": body}

    def _parse_response_with_analysis(self, response: str) -> dict[str, str]:
        """Parse AI response that includes analysis and email."""
        result = {"subject": "", "body": "", "analysis": {}}
        lines = response.strip().split("\n")

        current_section = None
        analysis_lines = []
        body_lines = []

        for line in lines:
            if line.startswith("ANALYSIS:"):
                current_section = "analysis"
            elif line.startswith("SUBJECT:"):
                current_section = "subject"
                result["subject"] = line.replace("SUBJECT:", "").strip()
            elif line.startswith("BODY:"):
                current_section = "body"
            elif current_section == "analysis":
                analysis_lines.append(line)
            elif current_section == "body":
                body_lines.append(line)

        result["body"] = "\n".join(body_lines).strip()

        # Parse analysis
        for line in analysis_lines:
            if line.startswith("Intent:"):
                result["analysis"]["intent"] = line.replace("Intent:", "").strip()
            elif line.startswith("Key points:"):
                result["analysis"]["key_points"] = line.replace("Key points:", "").strip()
            elif line.startswith("Recommended action:"):
                result["analysis"]["action"] = line.replace("Recommended action:", "").strip()

        return result

    def _parse_analysis(self, response: str) -> dict:
        """Parse analysis response."""
        result = {
            "sentiment": "neutral",
            "intent": "unknown",
            "key_points": [],
            "priority": 3,
            "suggested_action": "",
        }

        for line in response.strip().split("\n"):
            if line.startswith("SENTIMENT:"):
                result["sentiment"] = line.replace("SENTIMENT:", "").strip().lower()
            elif line.startswith("INTENT:"):
                result["intent"] = line.replace("INTENT:", "").strip().lower()
            elif line.startswith("KEY_POINTS:"):
                points = line.replace("KEY_POINTS:", "").strip()
                result["key_points"] = [p.strip("- ") for p in points.split(",")]
            elif line.startswith("PRIORITY:"):
                try:
                    result["priority"] = int(line.replace("PRIORITY:", "").strip()[0])
                except (ValueError, IndexError):
                    pass
            elif line.startswith("SUGGESTED_ACTION:"):
                result["suggested_action"] = line.replace("SUGGESTED_ACTION:", "").strip()

        return result

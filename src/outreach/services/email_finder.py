"""Email finder service to discover contact emails from company URLs."""

import asyncio
import logging
import re
from typing import Optional
from urllib.parse import urljoin, urlparse

import aiohttp

logger = logging.getLogger(__name__)

# Common email patterns
EMAIL_REGEX = re.compile(
    r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}",
    re.IGNORECASE,
)

# Pages likely to contain contact emails
CONTACT_PATHS = [
    "/contact",
    "/contact-us",
    "/about",
    "/about-us",
    "/team",
    "/our-team",
    "/leadership",
    "/people",
    "/company",
    "/support",
    "/help",
]

# Email patterns to filter out (generic/non-human)
GENERIC_PREFIXES = [
    "info@",
    "hello@",
    "contact@",
    "support@",
    "sales@",
    "help@",
    "admin@",
    "noreply@",
    "no-reply@",
    "marketing@",
    "press@",
    "media@",
    "hr@",
    "jobs@",
    "careers@",
    "privacy@",
    "legal@",
    "abuse@",
    "webmaster@",
    "postmaster@",
]


class EmailFinder:
    """Find contact emails from company websites."""

    def __init__(self, timeout: int = 10):
        """Initialize email finder.

        Args:
            timeout: Request timeout in seconds
        """
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self.headers = {
            "User-Agent": "Mozilla/5.0 (compatible; OutreachBot/1.0; +https://example.com/bot)"
        }

    async def find_emails_from_url(
        self,
        url: str,
        include_generic: bool = False,
        check_contact_pages: bool = True,
    ) -> dict:
        """Find emails from a website URL.

        Args:
            url: Website URL (e.g., "https://example.com" or "example.com")
            include_generic: Include generic emails like info@, contact@
            check_contact_pages: Also check common contact pages

        Returns:
            dict with 'emails', 'personal_emails', 'generic_emails', 'domain'
        """
        # Normalize URL
        if not url.startswith(("http://", "https://")):
            url = f"https://{url}"

        parsed = urlparse(url)
        domain = parsed.netloc.replace("www.", "")
        base_url = f"{parsed.scheme}://{parsed.netloc}"

        all_emails = set()
        pages_checked = []

        async with aiohttp.ClientSession(
            timeout=self.timeout, headers=self.headers
        ) as session:
            # Check main page
            emails = await self._extract_emails_from_page(session, url)
            all_emails.update(emails)
            pages_checked.append(url)

            # Check contact pages
            if check_contact_pages:
                for path in CONTACT_PATHS:
                    page_url = urljoin(base_url, path)
                    if page_url not in pages_checked:
                        emails = await self._extract_emails_from_page(session, page_url)
                        all_emails.update(emails)
                        pages_checked.append(page_url)

        # Filter to domain emails only
        domain_emails = {e for e in all_emails if domain in e.lower()}

        # Separate personal vs generic
        personal = set()
        generic = set()

        for email in domain_emails:
            email_lower = email.lower()
            if any(email_lower.startswith(prefix) for prefix in GENERIC_PREFIXES):
                generic.add(email)
            else:
                personal.add(email)

        result_emails = personal.copy()
        if include_generic:
            result_emails.update(generic)

        return {
            "domain": domain,
            "emails": sorted(result_emails),
            "personal_emails": sorted(personal),
            "generic_emails": sorted(generic),
            "pages_checked": len(pages_checked),
        }

    async def _extract_emails_from_page(
        self,
        session: aiohttp.ClientSession,
        url: str,
    ) -> set[str]:
        """Extract emails from a single page."""
        try:
            async with session.get(url, allow_redirects=True) as response:
                if response.status != 200:
                    return set()

                html = await response.text()
                emails = set(EMAIL_REGEX.findall(html))

                # Filter out image/file extensions that look like emails
                emails = {
                    e
                    for e in emails
                    if not any(
                        e.lower().endswith(ext)
                        for ext in [".png", ".jpg", ".gif", ".svg", ".css", ".js"]
                    )
                }

                return emails

        except Exception as e:
            logger.debug(f"Error fetching {url}: {e}")
            return set()

    async def find_emails_bulk(
        self,
        urls: list[str],
        include_generic: bool = False,
        max_concurrent: int = 5,
    ) -> list[dict]:
        """Find emails from multiple URLs concurrently.

        Args:
            urls: List of website URLs
            include_generic: Include generic emails
            max_concurrent: Max concurrent requests

        Returns:
            List of results for each URL
        """
        semaphore = asyncio.Semaphore(max_concurrent)

        async def limited_find(url: str) -> dict:
            async with semaphore:
                try:
                    result = await self.find_emails_from_url(
                        url, include_generic=include_generic
                    )
                    result["url"] = url
                    result["success"] = True
                    return result
                except Exception as e:
                    return {
                        "url": url,
                        "success": False,
                        "error": str(e),
                        "emails": [],
                    }

        tasks = [limited_find(url) for url in urls]
        return await asyncio.gather(*tasks)

    def guess_email_format(
        self,
        first_name: str,
        last_name: str,
        domain: str,
    ) -> list[str]:
        """Generate common email format guesses for a person.

        Args:
            first_name: Person's first name
            last_name: Person's last name
            domain: Company domain

        Returns:
            List of possible email addresses (most common first)
        """
        first = first_name.lower().strip()
        last = last_name.lower().strip()
        first_initial = first[0] if first else ""
        last_initial = last[0] if last else ""

        patterns = [
            f"{first}.{last}@{domain}",  # john.smith@
            f"{first}{last}@{domain}",  # johnsmith@
            f"{first_initial}{last}@{domain}",  # jsmith@
            f"{first}@{domain}",  # john@
            f"{first}_{last}@{domain}",  # john_smith@
            f"{first}-{last}@{domain}",  # john-smith@
            f"{last}.{first}@{domain}",  # smith.john@
            f"{last}{first}@{domain}",  # smithjohn@
            f"{first}{last_initial}@{domain}",  # johns@
            f"{first_initial}.{last}@{domain}",  # j.smith@
            f"{last}@{domain}",  # smith@
        ]

        return patterns


def find_emails(url: str, include_generic: bool = False) -> dict:
    """Synchronous wrapper for finding emails from a URL.

    Args:
        url: Website URL
        include_generic: Include generic emails like info@, contact@

    Returns:
        dict with found emails
    """
    finder = EmailFinder()
    return asyncio.run(finder.find_emails_from_url(url, include_generic))


def find_emails_bulk(urls: list[str], include_generic: bool = False) -> list[dict]:
    """Synchronous wrapper for bulk email finding.

    Args:
        urls: List of website URLs
        include_generic: Include generic emails

    Returns:
        List of results for each URL
    """
    finder = EmailFinder()
    return asyncio.run(finder.find_emails_bulk(urls, include_generic))

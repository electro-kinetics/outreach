"""Data import utilities for contacts and companies."""

import csv
import json
import logging
from pathlib import Path
from typing import Optional

import pandas as pd

from outreach.models import Company, Contact
from outreach.services.database import Database

logger = logging.getLogger(__name__)


class DataImporter:
    """Import contacts and companies from various formats."""

    def __init__(self, db: Database):
        """Initialize importer."""
        self.db = db

    def import_contacts_csv(
        self,
        file_path: Path,
        source: Optional[str] = None,
    ) -> dict:
        """Import contacts from a CSV file.

        Expected columns: email, first_name, last_name
        Optional columns: title, company_name, linkedin_url, phone,
                         industry, company_size, location, notes, tags

        Returns dict with import stats.
        """
        stats = {
            "imported": 0,
            "skipped": 0,
            "errors": [],
        }

        try:
            df = pd.read_csv(file_path)
            df.columns = df.columns.str.lower().str.strip().str.replace(" ", "_")

            # Required columns check
            required = ["email", "first_name", "last_name"]
            missing = [col for col in required if col not in df.columns]
            if missing:
                stats["errors"].append(f"Missing required columns: {missing}")
                return stats

            for _, row in df.iterrows():
                try:
                    # Check if contact already exists
                    existing = self.db.get_contact_by_email(row["email"])
                    if existing:
                        stats["skipped"] += 1
                        continue

                    # Parse tags if present
                    tags = []
                    if "tags" in row and pd.notna(row.get("tags")):
                        tags_str = str(row["tags"])
                        tags = [t.strip() for t in tags_str.split(",")]

                    # Create contact
                    contact = Contact(
                        email=row["email"],
                        first_name=row["first_name"],
                        last_name=row["last_name"],
                        title=row.get("title") if pd.notna(row.get("title")) else None,
                        company_name=row.get("company_name")
                        if pd.notna(row.get("company_name"))
                        else None,
                        linkedin_url=row.get("linkedin_url")
                        if pd.notna(row.get("linkedin_url"))
                        else None,
                        phone=str(row.get("phone")) if pd.notna(row.get("phone")) else None,
                        industry=row.get("industry") if pd.notna(row.get("industry")) else None,
                        company_size=row.get("company_size")
                        if pd.notna(row.get("company_size"))
                        else None,
                        location=row.get("location") if pd.notna(row.get("location")) else None,
                        notes=row.get("notes") if pd.notna(row.get("notes")) else None,
                        tags=tags,
                        source=source or file_path.name,
                    )

                    self.db.save_contact(contact)
                    stats["imported"] += 1

                except Exception as e:
                    stats["errors"].append(f"Row error: {e}")
                    stats["skipped"] += 1

        except Exception as e:
            stats["errors"].append(f"File error: {e}")

        logger.info(
            f"Imported {stats['imported']} contacts, "
            f"skipped {stats['skipped']}, "
            f"errors: {len(stats['errors'])}"
        )
        return stats

    def import_companies_csv(
        self,
        file_path: Path,
    ) -> dict:
        """Import companies from a CSV file.

        Expected columns: name
        Optional columns: domain, website, linkedin_url, industry, size,
                         employee_count, location, description, technologies,
                         pain_points, why_target

        Returns dict with import stats.
        """
        stats = {
            "imported": 0,
            "skipped": 0,
            "errors": [],
        }

        try:
            df = pd.read_csv(file_path)
            df.columns = df.columns.str.lower().str.strip().str.replace(" ", "_")

            if "name" not in df.columns:
                stats["errors"].append("Missing required column: name")
                return stats

            for _, row in df.iterrows():
                try:
                    # Parse list fields
                    technologies = []
                    if "technologies" in row and pd.notna(row.get("technologies")):
                        technologies = [t.strip() for t in str(row["technologies"]).split(",")]

                    pain_points = []
                    if "pain_points" in row and pd.notna(row.get("pain_points")):
                        pain_points = [p.strip() for p in str(row["pain_points"]).split(",")]

                    company = Company(
                        name=row["name"],
                        domain=row.get("domain") if pd.notna(row.get("domain")) else None,
                        website=row.get("website") if pd.notna(row.get("website")) else None,
                        linkedin_url=row.get("linkedin_url")
                        if pd.notna(row.get("linkedin_url"))
                        else None,
                        industry=row.get("industry") if pd.notna(row.get("industry")) else None,
                        size=row.get("size") if pd.notna(row.get("size")) else None,
                        employee_count=int(row.get("employee_count"))
                        if pd.notna(row.get("employee_count"))
                        else None,
                        location=row.get("location") if pd.notna(row.get("location")) else None,
                        description=row.get("description")
                        if pd.notna(row.get("description"))
                        else None,
                        technologies=technologies,
                        pain_points=pain_points,
                        why_target=row.get("why_target")
                        if pd.notna(row.get("why_target"))
                        else None,
                    )

                    self.db.save_company(company)
                    stats["imported"] += 1

                except Exception as e:
                    stats["errors"].append(f"Row error: {e}")
                    stats["skipped"] += 1

        except Exception as e:
            stats["errors"].append(f"File error: {e}")

        logger.info(f"Imported {stats['imported']} companies")
        return stats

    def import_contacts_json(self, file_path: Path) -> dict:
        """Import contacts from a JSON file."""
        stats = {"imported": 0, "skipped": 0, "errors": []}

        try:
            with open(file_path) as f:
                data = json.load(f)

            contacts = data if isinstance(data, list) else data.get("contacts", [])

            for item in contacts:
                try:
                    existing = self.db.get_contact_by_email(item["email"])
                    if existing:
                        stats["skipped"] += 1
                        continue

                    contact = Contact(**item)
                    self.db.save_contact(contact)
                    stats["imported"] += 1

                except Exception as e:
                    stats["errors"].append(f"Contact error: {e}")
                    stats["skipped"] += 1

        except Exception as e:
            stats["errors"].append(f"File error: {e}")

        return stats

    def export_contacts_csv(self, file_path: Path) -> int:
        """Export all contacts to a CSV file."""
        contacts = self.db.get_all_contacts()

        rows = []
        for c in contacts:
            rows.append({
                "id": c.id,
                "email": c.email,
                "first_name": c.first_name,
                "last_name": c.last_name,
                "title": c.title,
                "company_name": c.company_name,
                "linkedin_url": c.linkedin_url,
                "phone": c.phone,
                "industry": c.industry,
                "company_size": c.company_size,
                "location": c.location,
                "status": c.status.value,
                "messages_sent": c.messages_sent,
                "messages_received": c.messages_received,
                "last_contacted": c.last_contacted.isoformat() if c.last_contacted else "",
                "source": c.source,
                "tags": ",".join(c.tags),
            })

        df = pd.DataFrame(rows)
        df.to_csv(file_path, index=False)
        return len(rows)

    def link_contacts_to_companies(self) -> int:
        """Link contacts to companies based on company_name matching."""
        contacts = self.db.get_all_contacts()
        companies = {c.name.lower(): c for c in self.db.get_all_companies()}

        linked = 0
        for contact in contacts:
            if contact.company_name and not contact.company_id:
                company = companies.get(contact.company_name.lower())
                if company:
                    contact.company_id = company.id
                    self.db.save_contact(contact)
                    linked += 1

        return linked

"""Command-line interface for the outreach system."""

import asyncio
import logging
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from outreach.config import settings
from outreach.models import Campaign, CampaignStep, ContactStatus, StepTrigger
from outreach.services.ai_engine import AIEngine
from outreach.services.campaign_runner import CampaignRunner
from outreach.services.data_importer import DataImporter
from outreach.services.database import Database
from outreach.services.email_sender import EmailSender
from outreach.services.response_analyzer import ResponseAnalyzer

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

app = typer.Typer(help="AI-powered automated outreach system")
console = Console()


def get_db() -> Database:
    """Get database instance."""
    return Database(settings.db_path)


# ============================================================================
# CONTACTS COMMANDS
# ============================================================================


@app.command()
def import_contacts(
    file: Path = typer.Argument(..., help="CSV or JSON file with contacts"),
    source: Optional[str] = typer.Option(None, help="Source label for imported contacts"),
):
    """Import contacts from a CSV or JSON file."""
    if not file.exists():
        console.print(f"[red]File not found: {file}[/red]")
        raise typer.Exit(1)

    db = get_db()
    importer = DataImporter(db)

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        progress.add_task("Importing contacts...", total=None)

        if file.suffix == ".json":
            stats = importer.import_contacts_json(file)
        else:
            stats = importer.import_contacts_csv(file, source=source)

    console.print(
        Panel(
            f"[green]Imported:[/green] {stats['imported']}\n"
            f"[yellow]Skipped:[/yellow] {stats['skipped']}\n"
            f"[red]Errors:[/red] {len(stats['errors'])}",
            title="Import Results",
        )
    )

    if stats["errors"]:
        console.print("\n[red]Errors:[/red]")
        for err in stats["errors"][:5]:
            console.print(f"  - {err}")


@app.command()
def import_companies(
    file: Path = typer.Argument(..., help="CSV file with companies"),
):
    """Import companies from a CSV file."""
    if not file.exists():
        console.print(f"[red]File not found: {file}[/red]")
        raise typer.Exit(1)

    db = get_db()
    importer = DataImporter(db)

    stats = importer.import_companies_csv(file)

    console.print(
        f"[green]Imported {stats['imported']} companies[/green], "
        f"[yellow]skipped {stats['skipped']}[/yellow]"
    )


@app.command()
def list_contacts(
    status: Optional[str] = typer.Option(None, help="Filter by status"),
    limit: int = typer.Option(20, help="Max contacts to show"),
):
    """List contacts in the database."""
    db = get_db()
    contacts = db.get_all_contacts()

    if status:
        contacts = [c for c in contacts if c.status.value == status]

    table = Table(title=f"Contacts ({len(contacts)} total)")
    table.add_column("Name", style="cyan")
    table.add_column("Email")
    table.add_column("Company")
    table.add_column("Status", style="yellow")
    table.add_column("Sent")
    table.add_column("Received")

    for contact in contacts[:limit]:
        table.add_row(
            contact.full_name,
            contact.email,
            contact.company_name or "-",
            contact.status.value,
            str(contact.messages_sent),
            str(contact.messages_received),
        )

    console.print(table)


@app.command()
def export_contacts(
    file: Path = typer.Argument(..., help="Output CSV file"),
):
    """Export all contacts to a CSV file."""
    db = get_db()
    importer = DataImporter(db)
    count = importer.export_contacts_csv(file)
    console.print(f"[green]Exported {count} contacts to {file}[/green]")


# ============================================================================
# CAMPAIGN COMMANDS
# ============================================================================


@app.command()
def create_campaign(
    name: str = typer.Argument(..., help="Campaign name"),
    value_prop: str = typer.Option(..., help="Value proposition"),
    tone: str = typer.Option("professional", help="Tone: professional, casual, friendly"),
    daily_limit: int = typer.Option(50, help="Daily send limit"),
):
    """Create a new outreach campaign."""
    db = get_db()

    # Create default steps
    steps = [
        CampaignStep(
            step_number=1,
            name="Initial Outreach",
            subject_template="Quick question about {{company_name}}",
            body_template="AI-generated personalized message",
            delay_days=0,
        ),
        CampaignStep(
            step_number=2,
            name="Follow-up 1",
            subject_template="Re: Quick question about {{company_name}}",
            body_template="AI-generated follow-up",
            delay_days=3,
            trigger=StepTrigger.NO_REPLY,
        ),
        CampaignStep(
            step_number=3,
            name="Follow-up 2",
            subject_template="Re: Quick question about {{company_name}}",
            body_template="AI-generated follow-up",
            delay_days=5,
            trigger=StepTrigger.NO_REPLY,
        ),
    ]

    campaign = Campaign(
        name=name,
        value_proposition=value_prop,
        tone=tone,
        daily_limit=daily_limit,
        steps=steps,
    )

    db.save_campaign(campaign)
    console.print(f"[green]Created campaign: {name} (ID: {campaign.id})[/green]")


@app.command()
def list_campaigns():
    """List all campaigns."""
    db = get_db()
    campaigns = db.get_active_campaigns()

    table = Table(title="Campaigns")
    table.add_column("ID", style="dim")
    table.add_column("Name", style="cyan")
    table.add_column("Enrolled")
    table.add_column("Sent")
    table.add_column("Replies")
    table.add_column("Rate", style="green")
    table.add_column("Active")

    for c in campaigns:
        table.add_row(
            c.id[:8] + "...",
            c.name,
            str(c.contacts_enrolled),
            str(c.emails_sent),
            str(c.replies_received),
            f"{c.reply_rate:.1f}%",
            "Yes" if c.is_active else "No",
        )

    console.print(table)


@app.command()
def enroll_contacts(
    campaign_id: str = typer.Argument(..., help="Campaign ID"),
    all_new: bool = typer.Option(False, "--all-new", help="Enroll all new contacts"),
    limit: int = typer.Option(100, help="Max contacts to enroll"),
):
    """Enroll contacts in a campaign."""
    db = get_db()
    runner = CampaignRunner(db)

    if all_new:
        contacts = db.get_contacts_for_outreach(limit=limit)
        contact_ids = [c.id for c in contacts]
    else:
        console.print("[yellow]Specify --all-new or implement selection[/yellow]")
        raise typer.Exit(1)

    enrolled = runner.enroll_contacts(contact_ids, campaign_id)
    console.print(f"[green]Enrolled {enrolled} contacts in campaign[/green]")


# ============================================================================
# OUTREACH COMMANDS
# ============================================================================


@app.command()
def run_outreach(
    campaign_id: Optional[str] = typer.Option(None, help="Specific campaign ID"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Preview without sending"),
):
    """Run daily outreach for campaigns."""
    db = get_db()
    runner = CampaignRunner(db)

    console.print("[bold]Starting outreach run...[/bold]")
    if dry_run:
        console.print("[yellow]DRY RUN - no emails will be sent[/yellow]")

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        progress.add_task("Running outreach...", total=None)
        stats = asyncio.run(runner.run_daily_outreach(campaign_id, dry_run))

    console.print(
        Panel(
            f"[green]Emails sent:[/green] {stats['emails_sent']}\n"
            f"[blue]Follow-ups sent:[/blue] {stats['followups_sent']}\n"
            f"[yellow]Failed:[/yellow] {stats['emails_failed']}\n"
            f"Contacts processed: {stats['contacts_processed']}",
            title="Outreach Results",
        )
    )

    if stats["errors"]:
        console.print("\n[red]Errors:[/red]")
        for err in stats["errors"][:5]:
            console.print(f"  - {err}")


@app.command()
def preview_email(
    email: str = typer.Argument(..., help="Contact email to preview"),
):
    """Preview what the AI would generate for a contact."""
    db = get_db()
    ai = AIEngine()

    contact = db.get_contact_by_email(email)
    if not contact:
        console.print(f"[red]Contact not found: {email}[/red]")
        raise typer.Exit(1)

    company = None
    if contact.company_id:
        company = db.get_company(contact.company_id)

    console.print("[bold]Generating personalized email...[/bold]\n")

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        progress.add_task("Generating with AI...", total=None)
        email_content = ai.generate_initial_outreach(contact, company)

    console.print(Panel(f"[bold]{email_content['subject']}[/bold]", title="Subject"))
    console.print(Panel(email_content["body"], title="Body"))


# ============================================================================
# RESPONSE COMMANDS
# ============================================================================


@app.command()
def check_replies():
    """Check for pending replies that need responses."""
    db = get_db()
    analyzer = ResponseAnalyzer(db)

    pending = analyzer.get_pending_responses()

    if not pending:
        console.print("[green]No pending replies to handle[/green]")
        return

    table = Table(title=f"Pending Replies ({len(pending)})")
    table.add_column("Priority", style="bold")
    table.add_column("Contact", style="cyan")
    table.add_column("Subject")
    table.add_column("Next Action")

    for item in pending[:20]:
        priority_str = "⭐" * item["priority"]
        table.add_row(
            priority_str,
            item["contact"].full_name,
            item["conversation"].subject[:40] + "...",
            item["next_action"] or "-",
        )

    console.print(table)


@app.command()
def process_reply(
    from_email: str = typer.Argument(..., help="Email address of sender"),
    subject: str = typer.Argument(..., help="Email subject"),
    body: str = typer.Argument(..., help="Email body content"),
):
    """Process an incoming reply manually."""
    db = get_db()
    analyzer = ResponseAnalyzer(db)

    result = analyzer.process_reply(from_email, subject, body)

    if result["success"]:
        console.print(
            Panel(
                f"[bold]Intent:[/bold] {result['analysis']['intent']}\n"
                f"[bold]Sentiment:[/bold] {result['analysis']['sentiment']}\n"
                f"[bold]Priority:[/bold] {'⭐' * result['priority']}\n"
                f"[bold]Action:[/bold] {result['analysis']['suggested_action']}",
                title=f"Processed reply from {from_email}",
            )
        )

        if result.get("suggested_response"):
            console.print("\n[bold]Suggested Response:[/bold]")
            console.print(Panel(result["suggested_response"]["body"]))
    else:
        console.print(f"[red]Error: {result.get('error')}[/red]")


@app.command()
def mark_converted(
    email: str = typer.Argument(..., help="Contact email"),
):
    """Mark a contact as converted (signed up)."""
    db = get_db()
    contact = db.get_contact_by_email(email)

    if not contact:
        console.print(f"[red]Contact not found: {email}[/red]")
        raise typer.Exit(1)

    analyzer = ResponseAnalyzer(db)
    analyzer.mark_as_converted(contact.id)

    console.print(f"[green]Marked {contact.full_name} as converted![/green]")


# ============================================================================
# STATS COMMANDS
# ============================================================================


@app.command()
def stats(
    days: int = typer.Option(7, help="Number of days to show"),
):
    """Show outreach statistics."""
    db = get_db()
    daily_stats = db.get_daily_stats(days)

    # Overall stats
    contacts = db.get_all_contacts()
    total = len(contacts)
    by_status = {}
    for c in contacts:
        by_status[c.status.value] = by_status.get(c.status.value, 0) + 1

    console.print(
        Panel(
            f"[bold]Total Contacts:[/bold] {total}\n"
            f"[green]Converted:[/green] {by_status.get('converted', 0)}\n"
            f"[blue]Interested:[/blue] {by_status.get('interested', 0)}\n"
            f"[cyan]Replied:[/cyan] {by_status.get('replied', 0)}\n"
            f"[yellow]Contacted:[/yellow] {by_status.get('contacted', 0)}\n"
            f"[dim]Not Interested:[/dim] {by_status.get('not_interested', 0)}",
            title="Pipeline Overview",
        )
    )

    if daily_stats:
        table = Table(title=f"Last {days} Days")
        table.add_column("Date")
        table.add_column("Sent", style="cyan")
        table.add_column("Replies", style="green")
        table.add_column("Conversions", style="bold green")
        table.add_column("Bounces", style="red")

        for stat in daily_stats:
            table.add_row(
                stat["date"],
                str(stat.get("emails_sent", 0)),
                str(stat.get("replies_received", 0)),
                str(stat.get("conversions", 0)),
                str(stat.get("bounces", 0)),
            )

        console.print(table)


# ============================================================================
# CONFIG COMMANDS
# ============================================================================


@app.command()
def test_email():
    """Test email configuration by sending a test email."""
    sender = EmailSender()

    console.print("[bold]Testing SMTP connection...[/bold]")
    success, message = sender.test_connection()

    if success:
        console.print(f"[green]✓ {message}[/green]")

        if typer.confirm("Send a test email to yourself?"):
            result = sender.send_email(
                to_email=settings.smtp_from_email,
                subject="AI Outreach Test Email",
                body="This is a test email from your AI outreach system.\n\nIf you received this, your email configuration is working correctly!",
            )
            if result["success"]:
                console.print("[green]✓ Test email sent![/green]")
            else:
                console.print(f"[red]✗ Failed: {result['error']}[/red]")
    else:
        console.print(f"[red]✗ Connection failed: {message}[/red]")


@app.command()
def init():
    """Initialize the outreach system and create sample data."""
    # Create directories
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.logs_dir.mkdir(parents=True, exist_ok=True)

    # Initialize database
    db = get_db()
    console.print("[green]✓ Database initialized[/green]")

    # Create sample contact CSV
    sample_path = settings.data_dir / "sample_contacts.csv"
    if not sample_path.exists():
        sample_path.write_text(
            "email,first_name,last_name,title,company_name,industry,location\n"
            "john@example.com,John,Smith,CEO,Acme Corp,Technology,San Francisco\n"
            "jane@example.com,Jane,Doe,VP Sales,Beta Inc,SaaS,New York\n"
        )
        console.print(f"[green]✓ Created sample file: {sample_path}[/green]")

    console.print(
        "\n[bold]Next steps:[/bold]\n"
        "1. Copy .env.example to .env and configure your settings\n"
        "2. Import your contacts: outreach import-contacts data/contacts.csv\n"
        "3. Create a campaign: outreach create-campaign 'My Campaign' --value-prop 'Your value prop'\n"
        "4. Enroll contacts: outreach enroll-contacts CAMPAIGN_ID --all-new\n"
        "5. Run outreach: outreach run-outreach"
    )

    db.close()


if __name__ == "__main__":
    app()

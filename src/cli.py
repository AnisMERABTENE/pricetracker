"""Command-line interface for PriceTracker.

Provides a user-friendly CLI with subcommands for tracking prices,
viewing history, managing products, and exporting data.

Usage:
    python -m src.cli track          # Run a tracking cycle
    python -m src.cli list           # List tracked products
    python -m src.cli history        # View price history
    python -m src.cli export         # Export data to CSV
    python -m src.cli summary        # Send daily summary
    python -m src.cli test-notify    # Test notification channels
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from src.tracker import PriceTracker

console = Console()

BANNER = """
[bold cyan]
 ____       _        _____               _
|  _ \\ _ __(_) _____|_   _| __ __ _  ___| | _____ _ __
| |_) | '__| |/ __/ _ \\ || '__/ _` |/ __| |/ / _ \\ '__|
|  __/| |  | | (_|  __/ || | | (_| | (__|   <  __/ |
|_|   |_|  |_|\\___\\___|_||_|  \\__,_|\\___|_|\\_\\___|_|
[/bold cyan]
[dim]E-commerce price monitoring with smart alerts[/dim]
"""


def setup_logging(verbose: bool = False) -> None:
    """Configure application logging.

    Log files are created with restricted permissions (owner read/write only)
    to prevent other users on the system from reading potentially sensitive data.

    Args:
        verbose: If True, set log level to DEBUG with detailed format.
    """
    level = logging.DEBUG if verbose else logging.INFO
    log_format = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"

    # Ensure log directory exists with restricted permissions
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / "pricetracker.log"

    # Create log file with 0600 permissions (owner read/write only)
    if not log_file.exists():
        log_file.touch(mode=0o600)

    logging.basicConfig(
        level=level,
        format=log_format,
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(str(log_file), encoding="utf-8"),
        ],
    )


def cmd_track(args: argparse.Namespace) -> None:
    """Execute a price tracking cycle for all configured products."""
    console.print(BANNER)
    console.print("[bold green]Starting price tracking cycle...[/bold green]\n")

    tracker = PriceTracker(args.config)

    with console.status("[bold cyan]Scraping prices...") as status:
        alerts = tracker.run()

    if alerts:
        table = Table(title="Alerts Generated", border_style="cyan")
        table.add_column("Product", style="bold")
        table.add_column("Type", style="yellow")
        table.add_column("Price", style="green")
        table.add_column("Target", style="dim")

        for alert in alerts:
            symbols = {"EUR": "\u20ac", "USD": "$", "GBP": "\u00a3"}
            symbol = symbols.get(alert.product.currency, "\u20ac")
            table.add_row(
                alert.product.name,
                alert.alert_type.value.replace("_", " ").title(),
                f"{alert.current_price:.2f} {symbol}",
                f"{alert.target_price:.2f} {symbol}",
            )

        console.print(table)
        console.print(f"\n[bold green]{len(alerts)} alert(s) sent![/bold green]")
    else:
        console.print("[dim]No price alerts triggered this cycle.[/dim]")


def cmd_list(args: argparse.Namespace) -> None:
    """Display all configured products and their current status."""
    console.print(BANNER)
    tracker = PriceTracker(args.config)

    table = Table(title="Tracked Products", border_style="cyan")
    table.add_column("#", style="dim", width=3)
    table.add_column("Product", style="bold")
    table.add_column("Domain", style="cyan")
    table.add_column("Target", style="yellow")
    table.add_column("Last Price", style="green")
    table.add_column("Status", style="bold")

    for i, product in enumerate(tracker.products, 1):
        symbols = {"EUR": "\u20ac", "USD": "$", "GBP": "\u00a3"}
        symbol = symbols.get(product.currency, "\u20ac")

        latest = tracker.db.get_latest_price(product.product_id)
        last_price = f"{latest.price:.2f} {symbol}" if latest else "No data"

        if latest and latest.price <= product.target_price:
            status = Text("\u2705 Target reached", style="bold green")
        elif latest:
            status = Text("\U0001f50d Tracking", style="bold cyan")
        else:
            status = Text("\u23f3 Pending", style="dim")

        table.add_row(
            str(i),
            product.name,
            product.domain,
            f"{product.target_price:.2f} {symbol}",
            last_price,
            status,
        )

    console.print(table)


def cmd_history(args: argparse.Namespace) -> None:
    """Display price history for tracked products."""
    console.print(BANNER)
    tracker = PriceTracker(args.config)

    limit = args.limit or 20

    for product in tracker.products:
        history = tracker.db.get_price_history(product.product_id, limit=limit)

        if not history:
            console.print(f"[dim]No history for '{product.name}'[/dim]\n")
            continue

        table = Table(
            title=f"\U0001f4c8 {product.name}",
            border_style="cyan",
            caption=f"Showing last {len(history)} records",
        )
        table.add_column("Date", style="dim")
        table.add_column("Price", style="bold")
        table.add_column("Change", style="yellow")
        table.add_column("Status")

        symbols = {"EUR": "\u20ac", "USD": "$", "GBP": "\u00a3"}
        symbol = symbols.get(product.currency, "\u20ac")

        for j, record in enumerate(history):
            date_str = record.timestamp.strftime("%Y-%m-%d %H:%M")
            price_str = f"{record.price:.2f} {symbol}"

            # Calculate change from previous record
            change_str = ""
            if j < len(history) - 1:
                prev = history[j + 1]
                diff = record.price - prev.price
                if diff != 0:
                    pct = (diff / prev.price) * 100
                    arrow = "\u2191" if diff > 0 else "\u2193"
                    color = "red" if diff > 0 else "green"
                    change_str = f"[{color}]{arrow} {abs(diff):.2f} ({abs(pct):.1f}%)[/{color}]"

            avail = "\u2705" if record.available else "\u274c"

            table.add_row(date_str, price_str, change_str, avail)

        console.print(table)
        console.print()

        # Show summary
        report = tracker.get_product_report(product)
        if report:
            console.print(Panel(
                f"Lowest: [green]{report['lowest_price']:.2f} {symbol}[/green] | "
                f"Highest: [red]{report['highest_price']:.2f} {symbol}[/red] | "
                f"Average: [yellow]{report['average_price']:.2f} {symbol}[/yellow] | "
                f"Target: [cyan]{product.target_price:.2f} {symbol}[/cyan]",
                title="Summary",
                border_style="dim",
            ))
            console.print()


def cmd_export(args: argparse.Namespace) -> None:
    """Export price history to CSV files."""
    console.print(BANNER)
    tracker = PriceTracker(args.config)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    export_dir = tracker.config["storage"].get("export_path", "data/exports")

    if args.product:
        # Export single product
        matching = [p for p in tracker.products if args.product.lower() in p.name.lower()]
        if not matching:
            console.print(f"[red]No product matching '{args.product}'[/red]")
            return

        for product in matching:
            filepath = f"{export_dir}/{product.product_id}_{timestamp}.csv"
            count = tracker.db.export_to_csv(filepath, product_id=product.product_id)
            console.print(f"[green]Exported {count} records for '{product.name}' to {filepath}[/green]")
    else:
        # Export all
        filepath = f"{export_dir}/all_prices_{timestamp}.csv"
        count = tracker.db.export_to_csv(filepath)
        console.print(f"[green]Exported {count} total records to {filepath}[/green]")


def cmd_summary(args: argparse.Namespace) -> None:
    """Send a daily summary through all notification channels."""
    console.print(BANNER)
    tracker = PriceTracker(args.config)

    console.print("[bold cyan]Sending daily summary...[/bold cyan]")
    tracker.send_daily_summary()
    console.print("[bold green]Summary sent![/bold green]")


def cmd_test_notify(args: argparse.Namespace) -> None:
    """Test notification channels by sending test messages."""
    console.print(BANNER)
    tracker = PriceTracker(args.config)

    console.print("[bold cyan]Testing notification channels...[/bold cyan]\n")

    if not tracker.notifiers:
        console.print("[yellow]No notification channels configured.[/yellow]")
        console.print("[dim]Check your .env file and config.yaml[/dim]")
        return

    for notifier in tracker.notifiers:
        with console.status(f"Testing {notifier.name}..."):
            success = notifier.test_connection()

        if success:
            console.print(f"  [green]\u2713[/green] {notifier.name} - [green]OK[/green]")
        else:
            console.print(f"  [red]\u2717[/red] {notifier.name} - [red]FAILED[/red]")


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser with all subcommands.

    Returns:
        Configured ArgumentParser instance.
    """
    parser = argparse.ArgumentParser(
        prog="pricetracker",
        description="E-commerce price monitoring bot with smart alerts.",
    )
    parser.add_argument(
        "-c", "--config",
        default="config.yaml",
        help="Path to configuration file (default: config.yaml)",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable debug logging",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # track
    sub_track = subparsers.add_parser("track", help="Run a price tracking cycle")
    sub_track.set_defaults(func=cmd_track)

    # list
    sub_list = subparsers.add_parser("list", help="List all tracked products")
    sub_list.set_defaults(func=cmd_list)

    # history
    sub_history = subparsers.add_parser("history", help="View price history")
    sub_history.add_argument("-n", "--limit", type=int, default=20, help="Number of records per product")
    sub_history.set_defaults(func=cmd_history)

    # export
    sub_export = subparsers.add_parser("export", help="Export price data to CSV")
    sub_export.add_argument("-p", "--product", type=str, help="Filter by product name")
    sub_export.set_defaults(func=cmd_export)

    # summary
    sub_summary = subparsers.add_parser("summary", help="Send daily summary notification")
    sub_summary.set_defaults(func=cmd_summary)

    # test-notify
    sub_test = subparsers.add_parser("test-notify", help="Test notification channels")
    sub_test.set_defaults(func=cmd_test_notify)

    return parser


def main() -> None:
    """Application entry point."""
    parser = build_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    setup_logging(args.verbose)
    args.func(args)


if __name__ == "__main__":
    main()

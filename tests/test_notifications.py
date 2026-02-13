"""Tests for notification modules.

Tests message formatting and alert rendering without sending
actual emails or Telegram messages.
"""

from __future__ import annotations

from datetime import datetime

from src.models.product import Alert, AlertType, Product
from src.notifications.email_notifier import EmailNotifier
from src.notifications.telegram_notifier import TelegramNotifier


class TestEmailNotifier:
    """Test email notification formatting."""

    def test_build_subject_price_drop(self) -> None:
        product = Product("Test Item", "https://example.com", 100.0)
        alert = Alert(
            product=product,
            alert_type=AlertType.PRICE_DROP,
            current_price=89.99,
            previous_price=120.0,
            target_price=100.0,
        )
        subject = EmailNotifier._build_subject(alert)
        assert "PriceTracker" in subject
        assert "Test Item" in subject

    def test_build_subject_target_reached(self) -> None:
        product = Product("Test Item", "https://example.com", 100.0)
        alert = Alert(
            product=product,
            alert_type=AlertType.TARGET_REACHED,
            current_price=95.0,
            previous_price=120.0,
            target_price=100.0,
        )
        subject = EmailNotifier._build_subject(alert)
        assert "PriceTracker" in subject

    def test_build_alert_html_contains_price(self) -> None:
        product = Product("Sony Headphones", "https://amazon.fr/dp/test", 150.0)
        alert = Alert(
            product=product,
            alert_type=AlertType.PRICE_DROP,
            current_price=129.99,
            previous_price=179.99,
            target_price=150.0,
            timestamp=datetime(2024, 6, 15, 10, 0),
        )
        html = EmailNotifier._build_alert_html(alert)
        assert "129.99" in html
        assert "Sony Headphones" in html
        assert "View Product" in html

    def test_build_summary_html_multiple_alerts(self) -> None:
        alerts = []
        for i in range(3):
            product = Product(f"Product {i}", f"https://example.com/{i}", 100.0)
            alerts.append(Alert(
                product=product,
                alert_type=AlertType.PRICE_CHANGE,
                current_price=90.0 + i,
                previous_price=100.0,
                target_price=100.0,
            ))
        html = EmailNotifier._build_summary_html(alerts, "Test Summary")
        assert "Test Summary" in html
        assert "3 alert(s)" in html
        assert "Product 0" in html
        assert "Product 2" in html


class TestTelegramNotifier:
    """Test Telegram notification formatting."""

    def test_escape_markdown(self) -> None:
        text = "Hello *world* (test) [link]"
        escaped = TelegramNotifier._escape_markdown(text)
        assert "\\*" in escaped
        assert "\\(" in escaped
        assert "\\[" in escaped

    def test_format_alert_contains_product_info(self) -> None:
        notifier = TelegramNotifier.__new__(TelegramNotifier)
        product = Product("Test Item", "https://amazon.fr/dp/test", 100.0)
        alert = Alert(
            product=product,
            alert_type=AlertType.PRICE_DROP,
            current_price=85.0,
            previous_price=120.0,
            target_price=100.0,
            timestamp=datetime(2024, 6, 15, 10, 0),
        )
        message = notifier._format_alert(alert)
        assert "PriceTracker Alert" in message
        assert "85" in message

    def test_format_summary(self) -> None:
        notifier = TelegramNotifier.__new__(TelegramNotifier)
        alerts = [
            Alert(
                product=Product("Item A", "https://example.com/a", 50.0),
                alert_type=AlertType.PRICE_DROP,
                current_price=40.0,
                previous_price=55.0,
                target_price=50.0,
            ),
        ]
        message = notifier._format_summary(alerts, "Daily Report")
        assert "Daily Report" in message
        assert "1 alert" in message

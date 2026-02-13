"""Telegram notification channel via Bot API.

Sends price alerts and daily summaries as formatted messages
through a Telegram bot using the official Bot API.
"""

from __future__ import annotations

import logging

import requests

from src.models.product import Alert, AlertType
from src.notifications.base import NotifierBase

logger = logging.getLogger(__name__)

TELEGRAM_API_BASE = "https://api.telegram.org/bot{token}"


class TelegramNotifier(NotifierBase):
    """Send price alerts via Telegram Bot API.

    Requires a Telegram bot token (from @BotFather) and a chat ID.
    Messages are sent as formatted Markdown with inline links.

    Args:
        bot_token: Telegram bot API token.
        chat_id: Target chat/channel/group ID.

    Example:
        >>> notifier = TelegramNotifier(
        ...     bot_token="123456:ABC-DEF...",
        ...     chat_id="987654321",
        ... )
        >>> notifier.send_alert(alert)
    """

    def __init__(self, bot_token: str, chat_id: str) -> None:
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.api_url = TELEGRAM_API_BASE.format(token=bot_token)

    def send_alert(self, alert: Alert) -> bool:
        """Send a single price alert as a Telegram message.

        Args:
            alert: The price alert to send.

        Returns:
            True if the message was sent successfully.
        """
        message = self._format_alert(alert)
        return self._send_message(message)

    def send_summary(self, alerts: list[Alert], title: str = "Daily Summary") -> bool:
        """Send a summary of multiple alerts as a Telegram message.

        Args:
            alerts: List of alerts to include.
            title: Title for the summary.

        Returns:
            True if the message was sent successfully.
        """
        if not alerts:
            logger.info("[Telegram] No alerts to include in summary")
            return True

        message = self._format_summary(alerts, title)
        return self._send_message(message)

    def test_connection(self) -> bool:
        """Send a test message to verify Telegram bot configuration.

        Returns:
            True if the test message was sent successfully.
        """
        message = "\u2705 *PriceTracker* \\- Connection test successful\\!"
        return self._send_message(message)

    def _send_message(self, text: str) -> bool:
        """Send a message through the Telegram Bot API.

        Args:
            text: The message text in MarkdownV2 format.

        Returns:
            True if the API returned a success response.
        """
        url = f"{self.api_url}/sendMessage"
        # Telegram Bot API payload.
        # MarkdownV2 is used for rich formatting (bold, links, strikethrough).
        # disable_web_page_preview=False allows link previews for product URLs.
        payload = {
            "chat_id": self.chat_id,
            "text": text,
            "parse_mode": "MarkdownV2",
            "disable_web_page_preview": False,
        }

        try:
            response = requests.post(url, json=payload, timeout=10)
            data = response.json()

            if data.get("ok"):
                logger.info("[Telegram] Message sent successfully")
                return True

            logger.error("[Telegram] API error: %s", data.get("description", "Unknown error"))
            return False

        except requests.ConnectionError:
            logger.error("[Telegram] Connection failed - check internet connectivity")
            return False

        except requests.Timeout:
            logger.error("[Telegram] Request timed out")
            return False

        except requests.RequestException as e:
            logger.error("[Telegram] Request failed: %s", str(e))
            return False

    @staticmethod
    def _escape_markdown(text: str) -> str:
        """Escape special characters for Telegram MarkdownV2.

        Telegram's MarkdownV2 requires ALL special characters to be escaped
        with a backslash, or the API will reject the message with a 400 error.
        This is stricter than standard Markdown.

        Args:
            text: Raw text to escape.

        Returns:
            Text with special characters escaped.
        """
        # Full list of characters that must be escaped per Telegram Bot API docs
        special_chars = r"_*[]()~`>#+-=|{}.!"
        escaped = ""
        for char in text:
            if char in special_chars:
                escaped += f"\\{char}"
            else:
                escaped += char
        return escaped

    def _format_alert(self, alert: Alert) -> str:
        """Format an alert as a Telegram MarkdownV2 message.

        Args:
            alert: The alert to format.

        Returns:
            Formatted message string.
        """
        icons = {
            AlertType.TARGET_REACHED: "\U0001f3af",
            AlertType.PRICE_DROP: "\U0001f4c9",
            AlertType.BACK_IN_STOCK: "\u2705",
            AlertType.PRICE_CHANGE: "\U0001f514",
        }
        icon = icons.get(alert.alert_type, "\U0001f514")
        symbols = {"EUR": "\u20ac", "USD": "$", "GBP": "\u00a3"}
        symbol = symbols.get(alert.product.currency, alert.product.currency)

        name = self._escape_markdown(alert.product.name)
        current = self._escape_markdown(f"{alert.current_price:.2f} {symbol}")
        target = self._escape_markdown(f"{alert.target_price:.2f} {symbol}")
        domain = self._escape_markdown(alert.product.domain)
        timestamp = self._escape_markdown(alert.timestamp.strftime("%Y\\-%m\\-%d %H:%M"))

        lines = [
            f"{icon} *PriceTracker Alert*",
            "",
            f"*{name}*",
            f"\U0001f4b0 Current: *{current}*",
            f"\U0001f3af Target: {target}",
        ]

        if alert.previous_price and alert.previous_price != alert.current_price:
            diff = alert.previous_price - alert.current_price
            pct = (diff / alert.previous_price) * 100
            prev = self._escape_markdown(f"{alert.previous_price:.2f} {symbol}")
            change = self._escape_markdown(f"-{abs(diff):.2f} {symbol} (-{abs(pct):.1f}%)")
            lines.append(f"\U0001f4c9 Was: ~{prev}~ {change}")

        escaped_url = alert.product.url.replace(")", "\\)")
        lines.extend([
            "",
            f"\U0001f517 [View Product]({escaped_url})",
            f"\U0001f4c5 {timestamp} \\| {domain}",
        ])

        return "\n".join(lines)

    def _format_summary(self, alerts: list[Alert], title: str) -> str:
        """Format a summary of multiple alerts as a Telegram message.

        Args:
            alerts: List of alerts to include.
            title: Summary title.

        Returns:
            Formatted MarkdownV2 message string.
        """
        symbols = {"EUR": "\u20ac", "USD": "$", "GBP": "\u00a3"}
        escaped_title = self._escape_markdown(title)
        count = self._escape_markdown(str(len(alerts)))

        lines = [
            f"\U0001f4ca *{escaped_title}*",
            f"{count} alert\\(s\\) detected",
            "",
        ]

        for i, alert in enumerate(alerts, 1):
            symbol = symbols.get(alert.product.currency, alert.product.currency)
            name = self._escape_markdown(alert.product.name)
            price = self._escape_markdown(f"{alert.current_price:.2f} {symbol}")
            escaped_url = alert.product.url.replace(")", "\\)")

            icon = {
                AlertType.TARGET_REACHED: "\U0001f3af",
                AlertType.PRICE_DROP: "\U0001f4c9",
                AlertType.BACK_IN_STOCK: "\u2705",
                AlertType.PRICE_CHANGE: "\U0001f514",
            }.get(alert.alert_type, "\U0001f514")

            num = self._escape_markdown(str(i))
            lines.append(f"{num}\\. {icon} *{name}*")
            lines.append(f"   {price} \\- [View]({escaped_url})")
            lines.append("")

        return "\n".join(lines)

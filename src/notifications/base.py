"""Abstract base class for notification channels.

Defines the interface that all notification implementations
(email, Telegram, etc.) must follow.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.models.product import Alert


class NotifierBase(ABC):
    """Abstract base class for alert notification channels.

    Each notifier handles sending alerts through a specific channel.
    Implementations must provide `send_alert` and `send_summary` methods.
    """

    @property
    def name(self) -> str:
        """Return the notifier's class name for logging."""
        return self.__class__.__name__

    @abstractmethod
    def send_alert(self, alert: Alert) -> bool:
        """Send a single price alert notification.

        Args:
            alert: The alert to send.

        Returns:
            True if the notification was sent successfully.
        """

    @abstractmethod
    def send_summary(self, alerts: list[Alert], title: str = "Daily Summary") -> bool:
        """Send a summary of multiple alerts.

        Args:
            alerts: List of alerts to include in the summary.
            title: Title for the summary notification.

        Returns:
            True if the summary was sent successfully.
        """

    @abstractmethod
    def test_connection(self) -> bool:
        """Verify that the notification channel is properly configured.

        Returns:
            True if a test message can be sent successfully.
        """

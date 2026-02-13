"""Email notification channel via SMTP.

Sends price alerts and daily summaries as formatted HTML emails
through any SMTP-compatible email provider.
"""

from __future__ import annotations

import html
import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

from src.models.product import Alert, AlertType
from src.notifications.base import NotifierBase

logger = logging.getLogger(__name__)


class EmailNotifier(NotifierBase):
    """Send price alerts via SMTP email.

    Supports any SMTP provider (Gmail, Outlook, custom SMTP servers).
    Sends formatted HTML emails with price change details.

    Args:
        host: SMTP server hostname.
        port: SMTP server port (587 for TLS, 465 for SSL).
        username: SMTP authentication username.
        password: SMTP authentication password.
        from_addr: Sender email address.
        to_addr: Recipient email address.

    Example:
        >>> notifier = EmailNotifier(
        ...     host="smtp.gmail.com", port=587,
        ...     username="user@gmail.com", password="app_password",
        ...     from_addr="user@gmail.com", to_addr="alerts@gmail.com",
        ... )
        >>> notifier.send_alert(alert)
    """

    def __init__(
        self,
        host: str,
        port: int,
        username: str,
        password: str,
        from_addr: str,
        to_addr: str,
    ) -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.from_addr = from_addr
        self.to_addr = to_addr

    def send_alert(self, alert: Alert) -> bool:
        """Send a single price alert as an HTML email.

        Args:
            alert: The price alert to send.

        Returns:
            True if the email was sent successfully.
        """
        subject = self._build_subject(alert)
        html_body = self._build_alert_html(alert)

        return self._send_email(subject, html_body)

    def send_summary(self, alerts: list[Alert], title: str = "Daily Summary") -> bool:
        """Send a summary email containing multiple alerts.

        Args:
            alerts: List of alerts to include.
            title: Email subject prefix.

        Returns:
            True if the email was sent successfully.
        """
        if not alerts:
            logger.info("[Email] No alerts to include in summary")
            return True

        subject = f"\U0001f4ca PriceTracker {title} - {len(alerts)} alert(s)"
        html_body = self._build_summary_html(alerts, title)

        return self._send_email(subject, html_body)

    def test_connection(self) -> bool:
        """Send a test email to verify SMTP configuration.

        Returns:
            True if the test email was sent successfully.
        """
        subject = "\u2705 PriceTracker - Connection Test"
        html_body = """
        <div style="font-family: Arial, sans-serif; padding: 20px;">
            <h2 style="color: #10b981;">Connection Successful!</h2>
            <p>Your PriceTracker email notifications are properly configured.</p>
        </div>
        """
        return self._send_email(subject, html_body)

    def _send_email(self, subject: str, html_body: str) -> bool:
        """Send an HTML email via SMTP.

        Args:
            subject: Email subject line.
            html_body: HTML content for the email body.

        Returns:
            True if sent successfully, False on error.
        """
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = self.from_addr
        msg["To"] = self.to_addr
        msg.attach(MIMEText(html_body, "html"))

        try:
            with smtplib.SMTP(self.host, self.port) as server:
                server.ehlo()             # Identify ourselves to the SMTP server
                server.starttls()         # Upgrade to encrypted TLS connection
                server.ehlo()             # Re-identify after TLS handshake
                server.login(self.username, self.password)
                server.sendmail(self.from_addr, self.to_addr, msg.as_string())

            logger.info("[Email] Sent: %s", subject)
            return True

        except smtplib.SMTPAuthenticationError:
            logger.error("[Email] Authentication failed - check SMTP credentials")
            return False

        except smtplib.SMTPException as e:
            logger.error("[Email] Failed to send: %s", str(e))
            return False

    @staticmethod
    def _build_subject(alert: Alert) -> str:
        """Generate an email subject line from an alert.

        Args:
            alert: The alert to create a subject for.

        Returns:
            A formatted subject string.
        """
        icons = {
            AlertType.TARGET_REACHED: "\U0001f3af",
            AlertType.PRICE_DROP: "\U0001f4c9",
            AlertType.BACK_IN_STOCK: "\u2705",
            AlertType.PRICE_CHANGE: "\U0001f514",
        }
        icon = icons.get(alert.alert_type, "\U0001f514")
        return f"{icon} PriceTracker - {alert.product.name}"

    @staticmethod
    def _build_alert_html(alert: Alert) -> str:
        """Build an HTML email body for a single alert.

        All user-controlled strings are escaped with html.escape()
        to prevent HTML/XSS injection via malicious product names or URLs.

        Args:
            alert: The alert to render.

        Returns:
            Formatted HTML string.
        """
        color = "#ef4444" if alert.alert_type == AlertType.PRICE_DROP else "#0ea5e9"
        symbols = {"EUR": "\u20ac", "USD": "$", "GBP": "\u00a3"}
        symbol = symbols.get(alert.product.currency, alert.product.currency)

        # Sanitize all user-controlled values to prevent HTML injection
        safe_name = html.escape(alert.product.name)
        safe_url = html.escape(alert.product.url)
        safe_domain = html.escape(alert.product.domain)

        price_change = ""
        if alert.previous_price and alert.previous_price != alert.current_price:
            diff = alert.previous_price - alert.current_price
            pct = (diff / alert.previous_price) * 100
            direction = "decrease" if diff > 0 else "increase"
            arrow = "\u2193" if diff > 0 else "\u2191"
            price_change = f"""
            <div style="margin: 15px 0; padding: 10px; background: #f8fafc; border-radius: 8px;">
                <span style="font-size: 14px; color: #64748b;">Previous price:</span>
                <span style="text-decoration: line-through; color: #94a3b8;">
                    {alert.previous_price:.2f} {symbol}
                </span>
                <span style="color: {color}; font-weight: bold; margin-left: 10px;">
                    {arrow} {abs(diff):.2f} {symbol} ({abs(pct):.1f}% {direction})
                </span>
            </div>
            """

        return f"""
        <div style="font-family: 'Segoe UI', Arial, sans-serif; max-width: 600px; margin: 0 auto;">
            <div style="background: linear-gradient(135deg, #1a1a2e, #16213e); padding: 25px; border-radius: 12px 12px 0 0;">
                <h1 style="color: white; margin: 0; font-size: 22px;">
                    \U0001f4ca PriceTracker Alert
                </h1>
            </div>
            <div style="background: white; padding: 25px; border: 1px solid #e2e8f0; border-top: none; border-radius: 0 0 12px 12px;">
                <h2 style="color: #1e293b; margin-top: 0;">{safe_name}</h2>
                <div style="font-size: 36px; font-weight: bold; color: {color}; margin: 15px 0;">
                    {alert.current_price:.2f} {symbol}
                </div>
                <div style="font-size: 14px; color: #64748b;">
                    Target price: {alert.target_price:.2f} {symbol}
                </div>
                {price_change}
                <div style="margin-top: 20px;">
                    <a href="{safe_url}"
                       style="background: #0ea5e9; color: white; padding: 12px 24px;
                              text-decoration: none; border-radius: 8px; font-weight: 600;">
                        View Product
                    </a>
                </div>
                <div style="margin-top: 20px; font-size: 12px; color: #94a3b8;">
                    Tracked at {alert.timestamp.strftime('%Y-%m-%d %H:%M')} |
                    Source: {safe_domain}
                </div>
            </div>
        </div>
        """

    @staticmethod
    def _build_summary_html(alerts: list[Alert], title: str) -> str:
        """Build an HTML email body for a summary of multiple alerts.

        Args:
            alerts: List of alerts to render.
            title: Summary title.

        Returns:
            Formatted HTML string.
        """
        symbols = {"EUR": "\u20ac", "USD": "$", "GBP": "\u00a3"}

        rows = ""
        for alert in alerts:
            symbol = symbols.get(alert.product.currency, alert.product.currency)
            icon = {
                AlertType.TARGET_REACHED: "\U0001f3af",
                AlertType.PRICE_DROP: "\U0001f4c9",
                AlertType.BACK_IN_STOCK: "\u2705",
                AlertType.PRICE_CHANGE: "\U0001f514",
            }.get(alert.alert_type, "\U0001f514")

            # Sanitize user-controlled values to prevent HTML injection
            safe_name = html.escape(alert.product.name)
            safe_url = html.escape(alert.product.url)

            rows += f"""
            <tr style="border-bottom: 1px solid #e2e8f0;">
                <td style="padding: 12px;">{icon} {safe_name}</td>
                <td style="padding: 12px; font-weight: bold;">{alert.current_price:.2f} {symbol}</td>
                <td style="padding: 12px; color: #64748b;">{alert.target_price:.2f} {symbol}</td>
                <td style="padding: 12px;">
                    <a href="{safe_url}" style="color: #0ea5e9;">View</a>
                </td>
            </tr>
            """

        return f"""
        <div style="font-family: 'Segoe UI', Arial, sans-serif; max-width: 700px; margin: 0 auto;">
            <div style="background: linear-gradient(135deg, #1a1a2e, #16213e); padding: 25px; border-radius: 12px 12px 0 0;">
                <h1 style="color: white; margin: 0;">\U0001f4ca {title}</h1>
                <p style="color: rgba(255,255,255,0.7); margin: 5px 0 0;">{len(alerts)} alert(s) detected</p>
            </div>
            <div style="background: white; padding: 20px; border: 1px solid #e2e8f0; border-radius: 0 0 12px 12px;">
                <table style="width: 100%; border-collapse: collapse;">
                    <thead>
                        <tr style="background: #f8fafc;">
                            <th style="padding: 10px; text-align: left;">Product</th>
                            <th style="padding: 10px; text-align: left;">Price</th>
                            <th style="padding: 10px; text-align: left;">Target</th>
                            <th style="padding: 10px; text-align: left;">Link</th>
                        </tr>
                    </thead>
                    <tbody>{rows}</tbody>
                </table>
            </div>
        </div>
        """

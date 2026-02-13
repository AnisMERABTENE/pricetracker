"""Main orchestrator for the PriceTracker application.

Coordinates scraping, price comparison, alert generation,
and notification dispatch across all configured products.
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

import yaml
from dotenv import load_dotenv

from src.models.product import Alert, AlertType, PriceRecord, Product
from src.notifications.base import NotifierBase
from src.notifications.email_notifier import EmailNotifier
from src.notifications.telegram_notifier import TelegramNotifier
from src.scrapers import ScraperFactory
from src.storage.database import PriceDatabase

logger = logging.getLogger(__name__)


class PriceTracker:
    """Core orchestrator that ties together scraping, storage, and notifications.

    Loads configuration, manages the scraping lifecycle, detects price changes,
    generates alerts, and dispatches notifications through enabled channels.

    Args:
        config_path: Path to the YAML configuration file.

    Example:
        >>> tracker = PriceTracker("config.yaml")
        >>> alerts = tracker.run()
        >>> print(f"Generated {len(alerts)} alerts")
    """

    def __init__(self, config_path: str = "config.yaml") -> None:
        # Load .env file for secrets (SMTP credentials, Telegram token, etc.)
        self._check_env_permissions()
        load_dotenv()

        # 1. Parse YAML configuration (products, scraping rules, notification prefs)
        self.config = self._load_config(config_path)
        # 2. Convert raw config entries into typed Product objects
        self.products = self._load_products()
        # 3. Initialize SQLite database for price history persistence
        self.db = PriceDatabase(self.config["storage"]["database_path"])
        # 4. Set up notification channels (Email, Telegram) based on config + env vars
        self.notifiers = self._init_notifiers()

        # 5. Configure scraper factory with browser settings
        scraping_cfg = self.config.get("scraping", {})
        self.scraper_factory = ScraperFactory(
            headless=True,
            timeout=scraping_cfg.get("timeout", 30),
        )
        # Delay between requests to be respectful to target sites
        self.delay = scraping_cfg.get("delay_between_requests", 3)
        self.max_retries = scraping_cfg.get("max_retries", 3)

    @staticmethod
    def _check_env_permissions() -> None:
        """Warn if the .env file has overly permissive file permissions.

        The .env file contains secrets (SMTP passwords, API tokens).
        If it's readable by other users on the system, credentials could
        be compromised. Recommended permissions: 0600 (owner read/write only).
        """
        import os
        import stat

        env_path = Path(".env")
        if not env_path.exists():
            return

        file_stat = env_path.stat()
        # Check if group or others have any permissions
        if file_stat.st_mode & (stat.S_IRGRP | stat.S_IWGRP | stat.S_IROTH | stat.S_IWOTH):
            logger.warning(
                "Security: .env file has overly permissive permissions (%s). "
                "Run 'chmod 600 .env' to restrict access to owner only.",
                oct(file_stat.st_mode)[-3:],
            )

    @staticmethod
    def _load_config(config_path: str) -> dict:
        """Load and validate the YAML configuration file.

        Args:
            config_path: Path to the configuration file.

        Returns:
            Parsed configuration dictionary.

        Raises:
            FileNotFoundError: If the config file doesn't exist.
            yaml.YAMLError: If the file contains invalid YAML.
        """
        path = Path(config_path)
        if not path.exists():
            raise FileNotFoundError(f"Configuration file not found: {config_path}")

        with open(path, encoding="utf-8") as f:
            config = yaml.safe_load(f)

        if not config.get("products"):
            logger.warning("No products configured in %s", config_path)

        return config

    def _load_products(self) -> list[Product]:
        """Parse product entries from the configuration into Product objects.

        Returns:
            List of Product instances.
        """
        products = []
        for entry in self.config.get("products", []):
            product = Product(
                name=entry["name"],
                url=entry["url"],
                target_price=entry["target_price"],
                currency=entry.get("currency", "EUR"),
            )
            products.append(product)

        logger.info("Loaded %d products from configuration", len(products))
        return products

    def _init_notifiers(self) -> list[NotifierBase]:
        """Initialize enabled notification channels from environment variables.

        Returns:
            List of configured NotifierBase instances.
        """
        import os

        notifiers: list[NotifierBase] = []
        notif_config = self.config.get("notifications", {})

        # Email notifier
        if notif_config.get("email", {}).get("enabled", False):
            host = os.getenv("SMTP_HOST")
            port = os.getenv("SMTP_PORT")
            username = os.getenv("SMTP_USERNAME")
            password = os.getenv("SMTP_PASSWORD")
            from_addr = os.getenv("SMTP_FROM")
            to_addr = os.getenv("SMTP_TO")

            if all([host, port, username, password, from_addr, to_addr]):
                notifiers.append(EmailNotifier(
                    host=host,
                    port=int(port),
                    username=username,
                    password=password,
                    from_addr=from_addr,
                    to_addr=to_addr,
                ))
                logger.info("Email notifier enabled")
            else:
                logger.warning("Email enabled but SMTP env vars are missing")

        # Telegram notifier
        if notif_config.get("telegram", {}).get("enabled", False):
            bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
            chat_id = os.getenv("TELEGRAM_CHAT_ID")

            if bot_token and chat_id:
                notifiers.append(TelegramNotifier(
                    bot_token=bot_token,
                    chat_id=chat_id,
                ))
                logger.info("Telegram notifier enabled")
            else:
                logger.warning("Telegram enabled but env vars are missing")

        if not notifiers:
            logger.warning("No notification channels are configured")

        return notifiers

    def run(self) -> list[Alert]:
        """Execute a full tracking cycle for all configured products.

        For each product:
        1. Scrape the current price
        2. Compare with the last known price
        3. Generate alerts if conditions are met
        4. Save the price record
        5. Dispatch notifications

        Returns:
            List of alerts generated during this cycle.
        """
        logger.info("Starting price tracking cycle for %d products", len(self.products))
        all_alerts: list[Alert] = []

        try:
            for product in self.products:
                scraper = self.scraper_factory.get_scraper(product.url)
                if not scraper:
                    logger.warning("No scraper for '%s' (%s)", product.name, product.domain)
                    continue

                record = scraper.scrape(product, max_retries=self.max_retries)
                if not record:
                    continue

                # Check for alerts
                alerts = self._check_alerts(product, record)
                all_alerts.extend(alerts)

                # Save to database
                self.db.save_price(record)

                # Send notifications
                for alert in alerts:
                    self._dispatch_alert(alert)

                scraper._random_delay(self.delay, self.delay + 2)

        finally:
            self.scraper_factory.close_all()

        logger.info(
            "Tracking cycle complete: %d products checked, %d alerts generated",
            len(self.products), len(all_alerts),
        )
        return all_alerts

    def _check_alerts(self, product: Product, record: PriceRecord) -> list[Alert]:
        """Compare the new price against history and generate alerts.

        Args:
            product: The product being tracked.
            record: The freshly scraped price record.

        Returns:
            List of generated alerts (may be empty).
        """
        alerts: list[Alert] = []

        # Fetch the last known price from the database to compare against
        previous = self.db.get_latest_price(product.product_id)
        previous_price = previous.price if previous else None

        # Read notification preferences to decide which alert types to generate
        notif_config = self.config.get("notifications", {})
        email_cfg = notif_config.get("email", {})
        telegram_cfg = notif_config.get("telegram", {})

        on_price_drop = email_cfg.get("on_price_drop") or telegram_cfg.get("on_price_drop")
        on_price_change = email_cfg.get("on_price_change") or telegram_cfg.get("on_price_change")

        # Alert priority: target_reached > price_drop > price_change
        # Only the highest-priority matching alert is generated (elif chain)

        # 1. Target price reached: the user's goal is achieved
        if record.price <= product.target_price:
            alerts.append(Alert(
                product=product,
                alert_type=AlertType.TARGET_REACHED,
                current_price=record.price,
                previous_price=previous_price,
                target_price=product.target_price,
            ))

        # 2. Price drop detected: price went down but hasn't hit target yet
        elif previous_price and record.price < previous_price and on_price_drop:
            alerts.append(Alert(
                product=product,
                alert_type=AlertType.PRICE_DROP,
                current_price=record.price,
                previous_price=previous_price,
                target_price=product.target_price,
            ))

        # 3. Any price change (up or down): informational alert
        elif previous_price and record.price != previous_price and on_price_change:
            alerts.append(Alert(
                product=product,
                alert_type=AlertType.PRICE_CHANGE,
                current_price=record.price,
                previous_price=previous_price,
                target_price=product.target_price,
            ))

        # 4. Back in stock: separate check (can fire alongside other alerts)
        # This is an "if" not "elif" because stock status is independent of price
        if previous and not previous.available and record.available:
            alerts.append(Alert(
                product=product,
                alert_type=AlertType.BACK_IN_STOCK,
                current_price=record.price,
                previous_price=previous_price,
                target_price=product.target_price,
            ))

        return alerts

    def _dispatch_alert(self, alert: Alert) -> None:
        """Send an alert through all configured notification channels.

        Args:
            alert: The alert to dispatch.
        """
        for notifier in self.notifiers:
            try:
                success = notifier.send_alert(alert)
                if success:
                    logger.info("[%s] Alert sent for '%s'", notifier.name, alert.product.name)
                else:
                    logger.warning("[%s] Failed to send alert for '%s'", notifier.name, alert.product.name)
            except Exception as e:
                logger.error("[%s] Error sending alert: %s", notifier.name, str(e))

    def send_daily_summary(self) -> None:
        """Generate and send a daily summary of all tracked prices.

        Compiles the latest prices for all products and sends
        a summary through all configured notification channels.
        """
        alerts: list[Alert] = []

        for product in self.products:
            latest = self.db.get_latest_price(product.product_id)
            if latest:
                lowest = self.db.get_lowest_price(product.product_id)
                alert_type = (
                    AlertType.TARGET_REACHED if latest.price <= product.target_price
                    else AlertType.PRICE_CHANGE
                )
                alerts.append(Alert(
                    product=product,
                    alert_type=alert_type,
                    current_price=latest.price,
                    previous_price=lowest.price if lowest else None,
                    target_price=product.target_price,
                ))

        title = f"Daily Summary - {datetime.now().strftime('%Y-%m-%d')}"
        for notifier in self.notifiers:
            try:
                notifier.send_summary(alerts, title=title)
            except Exception as e:
                logger.error("[%s] Error sending summary: %s", notifier.name, str(e))

    def get_product_report(self, product: Product) -> Optional[dict]:
        """Generate a detailed report for a single product.

        Args:
            product: The product to report on.

        Returns:
            A dictionary with price statistics, or None if no data exists.
        """
        history = self.db.get_price_history(product.product_id, limit=100)
        if not history:
            return None

        prices = [r.price for r in history]
        lowest = self.db.get_lowest_price(product.product_id)

        return {
            "product": product,
            "current_price": history[0].price,
            "lowest_price": lowest.price if lowest else min(prices),
            "highest_price": max(prices),
            "average_price": sum(prices) / len(prices),
            "total_records": len(history),
            "first_tracked": history[-1].timestamp,
            "last_updated": history[0].timestamp,
            "target_reached": history[0].price <= product.target_price,
        }

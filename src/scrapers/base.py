"""Abstract base class for all e-commerce scrapers.

Defines the interface that every scraper must implement, along with
shared utilities for browser management and polite scraping.
"""

from __future__ import annotations

import logging
import random
import time
from abc import ABC, abstractmethod
from typing import Optional

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager

from src.models.product import PriceRecord, Product

logger = logging.getLogger(__name__)


class ScraperBase(ABC):
    """Abstract base class for e-commerce price scrapers.

    Provides shared browser management, retry logic, and rate limiting.
    Concrete scrapers must implement `_extract_price` and `_extract_availability`.

    Args:
        headless: Run the browser without a visible window.
        timeout: Maximum wait time for page loads in seconds.
        user_agent: Custom user agent string for the browser.
    """

    SUPPORTED_DOMAINS: list[str] = []

    def __init__(
        self,
        headless: bool = True,
        timeout: int = 30,
        user_agent: Optional[str] = None,
    ) -> None:
        self.headless = headless
        self.timeout = timeout
        self.user_agent = user_agent or (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )
        self._driver: Optional[webdriver.Chrome] = None

    @property
    def name(self) -> str:
        """Return the scraper's class name for logging."""
        return self.__class__.__name__

    def _create_driver(self) -> webdriver.Chrome:
        """Initialize a Chrome WebDriver with stealth-optimized options.

        Returns:
            A configured Chrome WebDriver instance.
        """
        options = Options()

        if self.headless:
            # Use the new headless mode (Chrome 109+), more stable than legacy --headless
            options.add_argument("--headless=new")

        # --- Anti-detection options ---
        # Spoof a real browser user-agent to avoid being flagged as a bot
        options.add_argument(f"--user-agent={self.user_agent}")
        # Required for running in Docker/CI environments without a display
        options.add_argument("--no-sandbox")
        # Prevents crashes in memory-constrained environments (Docker)
        options.add_argument("--disable-dev-shm-usage")
        # Hides the "Chrome is being controlled by automated software" bar
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_argument("--disable-extensions")
        # Set a standard desktop viewport to avoid responsive/mobile layouts
        options.add_argument("--window-size=1920,1080")
        # French locale to match target sites (amazon.fr, leboncoin.fr, etc.)
        options.add_argument("--lang=fr-FR")

        # Remove the "enable-automation" flag from Chrome's internals,
        # which many anti-bot systems check for
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option("useAutomationExtension", False)

        # webdriver-manager auto-downloads the correct ChromeDriver version
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)
        driver.set_page_load_timeout(self.timeout)

        # Inject JavaScript to override the navigator.webdriver property.
        # By default, Selenium sets navigator.webdriver = true, which is
        # a dead giveaway for bot detection scripts. This makes it undefined.
        driver.execute_cdp_cmd(
            "Page.addScriptToEvaluateOnNewDocument",
            {"source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"},
        )

        logger.debug("[%s] Browser initialized (headless=%s)", self.name, self.headless)
        return driver

    def _get_driver(self) -> webdriver.Chrome:
        """Get or create the WebDriver instance.

        Returns:
            An active Chrome WebDriver.
        """
        if self._driver is None:
            self._driver = self._create_driver()
        return self._driver

    def _wait(self) -> WebDriverWait:
        """Create a WebDriverWait instance with the configured timeout.

        Returns:
            A WebDriverWait bound to the current driver.
        """
        return WebDriverWait(self._get_driver(), self.timeout)

    def _random_delay(self, min_seconds: float = 1.0, max_seconds: float = 3.0) -> None:
        """Sleep for a random duration to mimic human behavior.

        Args:
            min_seconds: Minimum delay in seconds.
            max_seconds: Maximum delay in seconds.
        """
        delay = random.uniform(min_seconds, max_seconds)
        logger.debug("[%s] Waiting %.1fs before next action", self.name, delay)
        time.sleep(delay)

    @abstractmethod
    def _extract_price(self, url: str) -> Optional[float]:
        """Extract the current price from a product page.

        Args:
            url: The product page URL to scrape.

        Returns:
            The extracted price as a float, or None if extraction fails.
        """

    @abstractmethod
    def _extract_availability(self, url: str) -> bool:
        """Check if the product is currently available/in stock.

        Args:
            url: The product page URL to check.

        Returns:
            True if the product is available, False otherwise.
        """

    def scrape(self, product: Product, max_retries: int = 3) -> Optional[PriceRecord]:
        """Scrape the current price for a product with retry logic.

        Navigates to the product page, extracts price and availability,
        and returns a PriceRecord. Retries on failure with exponential backoff.

        Args:
            product: The product to scrape.
            max_retries: Maximum number of retry attempts.

        Returns:
            A PriceRecord with the current price, or None if all retries fail.
        """
        for attempt in range(1, max_retries + 1):
            try:
                logger.info(
                    "[%s] Scraping '%s' (attempt %d/%d)",
                    self.name, product.name, attempt, max_retries,
                )

                # Step 1: Navigate to the page and extract the price
                price = self._extract_price(product.url)
                if price is None:
                    logger.warning("[%s] Could not extract price for '%s'", self.name, product.name)
                    continue

                # Step 2: Check stock availability (page is already loaded)
                available = self._extract_availability(product.url)

                # Step 3: Build a PriceRecord with all collected data
                record = PriceRecord(
                    product_id=product.product_id,
                    price=price,
                    currency=product.currency,
                    available=available,
                    source=self.name,
                )

                logger.info(
                    "[%s] Found price %s for '%s' (available=%s)",
                    self.name, record.formatted_price, product.name, available,
                )
                return record

            except Exception as e:
                logger.error(
                    "[%s] Attempt %d failed for '%s': %s",
                    self.name, attempt, product.name, str(e),
                )
                if attempt < max_retries:
                    # Exponential backoff: wait 2^attempt + jitter seconds
                    # This avoids hammering the server after a failure
                    backoff = 2 ** attempt + random.uniform(0, 1)
                    logger.debug("[%s] Retrying in %.1fs...", self.name, backoff)
                    time.sleep(backoff)

        logger.error("[%s] All %d attempts failed for '%s'", self.name, max_retries, product.name)
        return None

    def close(self) -> None:
        """Shut down the browser and release resources."""
        if self._driver:
            self._driver.quit()
            self._driver = None
            logger.debug("[%s] Browser closed", self.name)

    def __enter__(self) -> ScraperBase:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

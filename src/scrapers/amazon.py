"""Amazon price scraper.

Extracts product prices and availability from Amazon product pages
using Selenium with anti-detection measures.
"""

from __future__ import annotations

import logging
import re
from typing import Optional

from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC

from src.scrapers.base import ScraperBase

logger = logging.getLogger(__name__)


class AmazonScraper(ScraperBase):
    """Scraper for Amazon product pages (amazon.fr, amazon.com, amazon.de).

    Handles Amazon's dynamic pricing elements including deal prices,
    whole/fraction price formats, and availability banners.

    Example:
        >>> with AmazonScraper(headless=True) as scraper:
        ...     record = scraper.scrape(product)
        ...     print(record.formatted_price)
    """

    SUPPORTED_DOMAINS = ["amazon.fr", "amazon.com", "amazon.de", "amazon.co.uk"]

    # CSS selectors for price elements, ordered by priority.
    # Amazon uses different HTML structures depending on the product type,
    # seller, and whether there's a deal active. We try each selector
    # in order until one returns a valid price.
    PRICE_SELECTORS = [
        "span.priceToPay .a-price-whole",              # Standard product page (2023+ layout)
        "#corePrice_feature_div .a-price-whole",        # Core price block (newer layout)
        "#priceblock_ourprice",                         # Legacy "Our Price" block
        "#priceblock_dealprice",                        # Deal/Lightning deal price
        "span.a-price .a-offscreen",                    # Screen-reader accessible price
        "#price_inside_buybox",                         # Buy box price (marketplace)
        "#newBuyBoxPrice",                              # New buy box layout
        ".a-price.a-text-price.a-size-medium .a-offscreen",  # Secondary offer price
    ]

    # Selectors to determine if the product is in stock
    AVAILABILITY_SELECTORS = [
        "#availability span",       # "In stock" / "Indisponible" text
        "#add-to-cart-button",      # If this button exists, product is buyable
        "#buyNow",                  # "Buy Now" button (Prime items)
    ]

    def _extract_price(self, url: str) -> Optional[float]:
        """Extract the price from an Amazon product page.

        Tries multiple CSS selectors to find the price element,
        as Amazon uses different layouts for different product types.

        Args:
            url: Amazon product page URL.

        Returns:
            The product price as a float, or None if not found.
        """
        driver = self._get_driver()
        driver.get(url)
        self._random_delay(2.0, 4.0)

        # Handle cookie consent popup
        self._dismiss_cookie_banner()

        for selector in self.PRICE_SELECTORS:
            try:
                element = self._wait().until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, selector))
                )
                raw_text = element.text.strip() or element.get_attribute("textContent").strip()

                if raw_text:
                    price = self._parse_price(raw_text)
                    if price:
                        logger.debug("[Amazon] Extracted price %.2f from selector '%s'", price, selector)
                        return price

            except Exception:
                continue

        # Fallback: search the entire page source for price patterns
        return self._extract_price_from_source(driver.page_source)

    def _extract_availability(self, url: str) -> bool:
        """Check if the product is currently available on Amazon.

        Args:
            url: Amazon product page URL (page should already be loaded).

        Returns:
            True if the product appears to be in stock.
        """
        driver = self._get_driver()

        try:
            availability_el = driver.find_element(By.CSS_SELECTOR, "#availability span")
            text = availability_el.text.strip().lower()

            unavailable_keywords = [
                "indisponible", "unavailable", "rupture",
                "currently unavailable", "not available",
            ]
            return not any(kw in text for kw in unavailable_keywords)

        except Exception:
            # If we can't find availability info, check for add-to-cart button
            try:
                driver.find_element(By.CSS_SELECTOR, "#add-to-cart-button")
                return True
            except Exception:
                return False

    def _dismiss_cookie_banner(self) -> None:
        """Attempt to close Amazon's cookie consent popup."""
        cookie_selectors = [
            "#sp-cc-accept",
            "#sp-cc-rejectall-link",
            "[data-action='a-cookie-consent-accept']",
        ]
        driver = self._get_driver()

        for selector in cookie_selectors:
            try:
                btn = driver.find_element(By.CSS_SELECTOR, selector)
                btn.click()
                self._random_delay(0.5, 1.0)
                logger.debug("[Amazon] Dismissed cookie banner")
                return
            except Exception:
                continue

    @staticmethod
    def _parse_price(raw_text: str) -> Optional[float]:
        """Parse a price string into a float value.

        Handles various Amazon price formats:
        - "29,99" (French format)
        - "29.99" (US format)
        - "29,99 €"
        - "$29.99"

        Args:
            raw_text: The raw price text from the page.

        Returns:
            The price as a float, or None if parsing fails.
        """
        # Step 1: Remove non-breaking spaces and currency symbols
        cleaned = raw_text.replace("\u00a0", "").replace(" ", "")
        cleaned = re.sub(r"[€$£]", "", cleaned)

        # Step 2: Extract the numeric part with a regex that handles:
        #   - European format: "1.299,99" (dot=thousands, comma=decimal)
        #   - US format:       "1,299.99" (comma=thousands, dot=decimal)
        #   - Simple formats:  "29,99" or "29.99"
        match = re.search(r"(\d{1,3}(?:[.\s]\d{3})*[,]\d{2}|\d{1,3}(?:[,\s]\d{3})*[.]\d{2}|\d+[,.]?\d*)", cleaned)
        if not match:
            return None

        price_str = match.group(1)

        # Step 3: Normalize to a Python-parseable float string.
        # The key challenge is determining which character is the decimal separator.
        if "," in price_str and "." in price_str:
            # Both present: the LAST separator is the decimal one
            if price_str.rindex(",") > price_str.rindex("."):
                # European: "1.299,99" -> "1299.99"
                price_str = price_str.replace(".", "").replace(",", ".")
            else:
                # US: "1,299.99" -> "1299.99"
                price_str = price_str.replace(",", "")
        elif "," in price_str:
            parts = price_str.split(",")
            if len(parts[-1]) == 2:
                # "29,99" -> decimal comma (European)
                price_str = price_str.replace(",", ".")
            else:
                # "1,299" -> thousands comma (US, no decimals)
                price_str = price_str.replace(",", "")

        try:
            return float(price_str)
        except ValueError:
            return None

    @staticmethod
    def _extract_price_from_source(page_source: str) -> Optional[float]:
        """Fallback: extract price from page HTML source using regex.

        Args:
            page_source: The complete page HTML.

        Returns:
            The first price found, or None.
        """
        # Amazon embeds structured pricing data in JSON-LD and data attributes.
        # These patterns target common locations where price data appears
        # in the raw HTML, even when CSS selectors fail (e.g. A/B tests).
        patterns = [
            r'"priceAmount"\s*:\s*"?([\d.,]+)"?',        # JSON-LD schema.org data
            r'"price"\s*:\s*"?([\d.,]+)"?',              # Generic JSON price field
            r'data-a-color="price"[^>]*>.*?(\d+[.,]\d{2})',  # Amazon price data attribute
        ]

        for pattern in patterns:
            match = re.search(pattern, page_source)
            if match:
                try:
                    price_str = match.group(1).replace(",", ".")
                    return float(price_str)
                except ValueError:
                    continue

        return None

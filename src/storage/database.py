"""SQLite storage layer for price history.

Provides a repository-pattern abstraction over SQLite for storing
and querying product price records over time.
"""

from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Generator, Optional

from src.models.product import PriceRecord

logger = logging.getLogger(__name__)


class PriceDatabase:
    """SQLite-based storage for product price history.

    Handles database initialization, price record persistence,
    and historical price queries with automatic schema migration.

    Args:
        db_path: Path to the SQLite database file.

    Example:
        >>> db = PriceDatabase("data/prices.db")
        >>> db.save_price(PriceRecord(product_id="abc123", price=29.99, currency="EUR"))
        >>> history = db.get_price_history("abc123", limit=10)
    """

    def __init__(self, db_path: str = "data/prices.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize_schema()

    @contextmanager
    def _get_connection(self) -> Generator[sqlite3.Connection, None, None]:
        """Create a database connection with automatic cleanup.

        Yields:
            An active SQLite connection with row factory enabled.
        """
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except sqlite3.Error:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _initialize_schema(self) -> None:
        """Create database tables if they don't exist."""
        with self._get_connection() as conn:
            # Main table storing one row per price observation.
            # - product_id: MD5 hash of the product URL (see Product model)
            # - price: floating-point price value
            # - available: 1 = in stock, 0 = out of stock
            # - source: name of the scraper class that collected this record
            conn.execute("""
                CREATE TABLE IF NOT EXISTS price_records (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id  TEXT    NOT NULL,
                    price       REAL    NOT NULL,
                    currency    TEXT    NOT NULL DEFAULT 'EUR',
                    timestamp   TEXT    NOT NULL,
                    available   INTEGER NOT NULL DEFAULT 1,
                    source      TEXT    NOT NULL DEFAULT '',
                    created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
                )
            """)
            # Composite index for fast lookups: "latest price for product X"
            # The DESC on timestamp ensures ORDER BY timestamp DESC queries
            # can use the index directly without a filesort.
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_product_timestamp
                ON price_records (product_id, timestamp DESC)
            """)
            logger.info("Database initialized at %s", self.db_path)

    def save_price(self, record: PriceRecord) -> None:
        """Persist a price record to the database.

        Args:
            record: The price observation to store.
        """
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO price_records (product_id, price, currency, timestamp, available, source)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    record.product_id,
                    record.price,
                    record.currency,
                    record.timestamp.isoformat(),
                    int(record.available),
                    record.source,
                ),
            )
        logger.debug("Saved price %.2f for product %s", record.price, record.product_id)

    def get_latest_price(self, product_id: str) -> Optional[PriceRecord]:
        """Retrieve the most recent price record for a product.

        Args:
            product_id: The unique product identifier.

        Returns:
            The latest PriceRecord, or None if no records exist.
        """
        with self._get_connection() as conn:
            row = conn.execute(
                """
                SELECT product_id, price, currency, timestamp, available, source
                FROM price_records
                WHERE product_id = ?
                ORDER BY timestamp DESC
                LIMIT 1
                """,
                (product_id,),
            ).fetchone()

        if not row:
            return None

        return PriceRecord(
            product_id=row["product_id"],
            price=row["price"],
            currency=row["currency"],
            timestamp=datetime.fromisoformat(row["timestamp"]),
            available=bool(row["available"]),
            source=row["source"],
        )

    def get_price_history(
        self,
        product_id: str,
        limit: int = 50,
        since: Optional[datetime] = None,
    ) -> list[PriceRecord]:
        """Retrieve price history for a product.

        Args:
            product_id: The unique product identifier.
            limit: Maximum number of records to return.
            since: Only return records after this timestamp.

        Returns:
            List of PriceRecord objects, most recent first.
        """
        query = """
            SELECT product_id, price, currency, timestamp, available, source
            FROM price_records
            WHERE product_id = ?
        """
        params: list = [product_id]

        if since:
            query += " AND timestamp >= ?"
            params.append(since.isoformat())

        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)

        with self._get_connection() as conn:
            rows = conn.execute(query, params).fetchall()

        return [
            PriceRecord(
                product_id=row["product_id"],
                price=row["price"],
                currency=row["currency"],
                timestamp=datetime.fromisoformat(row["timestamp"]),
                available=bool(row["available"]),
                source=row["source"],
            )
            for row in rows
        ]

    def get_lowest_price(self, product_id: str) -> Optional[PriceRecord]:
        """Get the lowest recorded price for a product.

        Args:
            product_id: The unique product identifier.

        Returns:
            The PriceRecord with the lowest price, or None.
        """
        with self._get_connection() as conn:
            row = conn.execute(
                """
                SELECT product_id, price, currency, timestamp, available, source
                FROM price_records
                WHERE product_id = ? AND available = 1
                ORDER BY price ASC
                LIMIT 1
                """,
                (product_id,),
            ).fetchone()

        if not row:
            return None

        return PriceRecord(
            product_id=row["product_id"],
            price=row["price"],
            currency=row["currency"],
            timestamp=datetime.fromisoformat(row["timestamp"]),
            available=bool(row["available"]),
            source=row["source"],
        )

    def get_tracked_product_ids(self) -> list[str]:
        """Get all unique product IDs that have price records.

        Returns:
            List of product ID strings.
        """
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT DISTINCT product_id FROM price_records"
            ).fetchall()

        return [row["product_id"] for row in rows]

    def get_record_count(self, product_id: Optional[str] = None) -> int:
        """Count total price records, optionally filtered by product.

        Args:
            product_id: If provided, count only records for this product.

        Returns:
            The number of matching records.
        """
        if product_id:
            query = "SELECT COUNT(*) as cnt FROM price_records WHERE product_id = ?"
            params = (product_id,)
        else:
            query = "SELECT COUNT(*) as cnt FROM price_records"
            params = ()

        with self._get_connection() as conn:
            row = conn.execute(query, params).fetchone()

        return row["cnt"] if row else 0

    def export_to_csv(self, filepath: str, product_id: Optional[str] = None) -> int:
        """Export price records to a CSV file.

        All string values are sanitized to prevent CSV injection attacks.
        Characters like =, +, -, @ at the start of a cell could trigger
        formula execution in Excel/LibreOffice if left unescaped.

        Args:
            filepath: Output CSV file path.
            product_id: If provided, export only this product's records.

        Returns:
            Number of records exported.
        """
        import csv

        query = """
            SELECT product_id, price, currency, timestamp, available, source
            FROM price_records
        """
        params: tuple = ()
        if product_id:
            query += " WHERE product_id = ?"
            params = (product_id,)
        query += " ORDER BY timestamp DESC"

        with self._get_connection() as conn:
            rows = conn.execute(query, params).fetchall()

        output_path = Path(filepath)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["product_id", "price", "currency", "timestamp", "available", "source"])
            for row in rows:
                writer.writerow([
                    self._sanitize_csv_value(row["product_id"]),
                    row["price"],
                    self._sanitize_csv_value(row["currency"]),
                    row["timestamp"],
                    row["available"],
                    self._sanitize_csv_value(row["source"]),
                ])

        logger.info("Exported %d records to %s", len(rows), filepath)
        return len(rows)

    @staticmethod
    def _sanitize_csv_value(value: str) -> str:
        """Sanitize a string value to prevent CSV injection.

        Spreadsheet applications (Excel, LibreOffice) interpret cells
        starting with =, +, -, @, \\t, \\r as formulas. An attacker
        could craft a payload like '=cmd|"/c calc"!A0' to execute
        arbitrary commands when the CSV is opened.

        This method prefixes dangerous characters with a single quote
        to force text interpretation.

        Args:
            value: The raw string value.

        Returns:
            Sanitized string safe for CSV export.
        """
        if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
            return f"'{value}"
        return str(value)

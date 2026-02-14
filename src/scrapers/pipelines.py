"""Scrapy pipelines for processing scraped equipment data.

Pipelines:
1. ValidationPipeline - Validates items against Pydantic models
2. UnityCatalogWriterPipeline - Writes validated data to Unity Catalog Delta tables
"""

from typing import Any

from pydantic import ValidationError
from scrapy import Spider
from scrapy.crawler import Crawler

from core.databricks_utils import TableManager
from core.models import create_equipment


class ValidationPipeline:
    """Validate scraped items using Pydantic models."""

    crawler: Crawler

    @classmethod
    def from_crawler(cls, crawler: Crawler) -> "ValidationPipeline":
        """Create pipeline instance from crawler.

        Args:
            crawler: The crawler instance

        Returns:
            ValidationPipeline instance
        """
        pipeline = cls()
        pipeline.crawler = crawler
        return pipeline

    @property
    def spider(self) -> Spider:
        """Get the spider instance from the crawler.

        Returns:
            The spider instance

        Raises:
            RuntimeError: If spider is not set
        """
        if self.crawler.spider is None:
            raise RuntimeError("Spider not initialized")
        return self.crawler.spider

    def process_item(self, item: dict) -> dict:
        """Process and validate an item.

        Args:
            item: Scraped item dictionary

        Returns:
            Validated item or error item for downstream processing

        Note:
            Failed items are marked with '_validation_error' and passed to
            the next pipeline for writing to error tables instead of being dropped.
        """
        try:
            # Create appropriate equipment model based on category
            equipment = create_equipment(item)

            # Convert back to dict for further processing
            validated_item: dict[Any, Any] = equipment.model_dump()

            self.spider.logger.info(
                f"Validated {item.get('make')} {item.get('model')} "
                f"({item.get('category')})"
            )

            return validated_item

        except ValidationError as e:
            self.spider.logger.error(f"Validation error for item {item}: {e}")
            # Mark item as error and pass to writer pipeline instead of dropping
            error_item = {
                **item,  # Keep original data
                "_validation_error": str(e),
                "_error_type": "ValidationError",
            }
            return error_item
        except Exception as e:
            self.spider.logger.error(f"Unexpected error validating item {item}: {e}")
            # Mark item as error and pass to writer pipeline instead of dropping
            error_item = {
                **item,  # Keep original data
                "_validation_error": str(e),
                "_error_type": type(e).__name__,
            }
            return error_item


class UnityCatalogWriterPipeline:
    """Write validated items to Unity Catalog Delta tables.

    This pipeline stages validated equipment data for writing to Unity Catalog
    using DuckDB.
    """

    crawler: Crawler

    def __init__(self) -> None:
        """Initialize the pipeline."""
        self.items_buffer: list[dict] = []
        self.error_items_buffer: list[dict] = []
        self.buffer_size = 10  # Write in batches
        self.table_manager: TableManager | None = None
        # Track statistics for debugging
        self.items_processed = 0
        self.items_written = 0
        self.errors_processed = 0
        self.errors_written = 0

    @classmethod
    def from_crawler(cls, crawler: Crawler) -> "UnityCatalogWriterPipeline":
        """Create pipeline instance from crawler.

        Args:
            crawler: The crawler instance

        Returns:
            UnityCatalogWriterPipeline instance
        """
        pipeline = cls()
        pipeline.crawler = crawler
        return pipeline

    @property
    def spider(self) -> Spider:
        """Get the spider instance from the crawler.

        Returns:
            The spider instance

        Raises:
            RuntimeError: If spider is not set
        """
        if self.crawler.spider is None:
            raise RuntimeError("Spider not initialized")
        return self.crawler.spider

    def open_spider(self) -> None:
        """Called when spider is opened."""
        self.spider.logger.info("=" * 60)
        self.spider.logger.info("Unity Catalog writer pipeline opened")
        self.spider.logger.info(f"Buffer size: {self.buffer_size} items")
        self.items_buffer = []
        self.error_items_buffer = []
        # Reset statistics
        self.items_processed = 0
        self.items_written = 0
        self.errors_processed = 0
        self.errors_written = 0

        # Initialize Unity Catalog connection - fail immediately if it fails
        from core.databricks_utils import get_table_manager

        try:
            self.table_manager = get_table_manager()
            self.spider.logger.info("✓ Successfully connected to Unity Catalog")
        except Exception as e:
            self.spider.logger.error(
                f"✗ Failed to connect to Unity Catalog: {e}. "
                "Spider will fail immediately."
            )
            raise
        self.spider.logger.info("=" * 60)

    def close_spider(self) -> None:
        """Called when spider is closed. Flush remaining items."""
        self.spider.logger.info("=" * 60)
        self.spider.logger.info("Closing Unity Catalog writer pipeline")
        # Flush remaining items
        if self.items_buffer:
            self.spider.logger.info(
                f"Flushing {len(self.items_buffer)} remaining items"
            )
            self._write_batch()
        else:
            self.spider.logger.info("No items in buffer to flush")

        if self.error_items_buffer:
            self.spider.logger.info(
                f"Flushing {len(self.error_items_buffer)} remaining error items"
            )
            self._write_error_batch()
        else:
            self.spider.logger.info("No error items in buffer to flush")

        # Log statistics
        self.spider.logger.info("-" * 60)
        self.spider.logger.info("Pipeline Statistics:")
        self.spider.logger.info(f"  Total items processed: {self.items_processed}")
        self.spider.logger.info(f"  Total items written to DB: {self.items_written}")
        self.spider.logger.info(f"  Total errors processed: {self.errors_processed}")
        self.spider.logger.info(f"  Total errors written to DB: {self.errors_written}")
        self.spider.logger.info("-" * 60)

        # Close Unity Catalog connection
        if self.table_manager:
            try:
                self.table_manager.close()
                self.spider.logger.info("✓ Closed Unity Catalog connection")
            except Exception as e:
                self.spider.logger.warning(
                    f"✗ Error closing Unity Catalog connection: {e}"
                )
        else:
            self.spider.logger.warning(
                "No table manager to close (was never initialized)"
            )

        self.spider.logger.info("Unity Catalog writer pipeline closed")
        self.spider.logger.info("=" * 60)

    def _normalize_error_item(self, error_item: dict, category: str) -> dict:
        """Normalize error item to have consistent schema with all expected fields.

        Error items may have inconsistent schemas due to partial scraping or validation
        failures. This method ensures all items have the same fields by adding missing
        fields with None values based on the Pydantic model for the category.

        Args:
            error_item: The error item dictionary to normalize
            category: The equipment category (tractor, combine, implement)

        Returns:
            Normalized error item with all expected fields
        """
        from typing import Any

        from core.models import Combine, Implement, Tractor

        # Map category to Pydantic model class
        model_class: Any = {
            "tractor": Tractor,
            "combine": Combine,
            "implement": Implement,
        }.get(category)

        if not model_class:
            # Unknown category, return as-is
            return error_item

        # Get all expected fields from the model
        expected_fields = set(model_class.model_fields.keys())

        # Get current fields (excluding error metadata fields)
        current_fields = set(error_item.keys()) - {"_validation_error", "_error_type"}

        # Create normalized copy with all expected fields
        normalized = error_item.copy()

        # Add missing fields with None
        for field in expected_fields - current_fields:
            normalized[field] = None

        # Remove any extra fields that aren't in the model
        # (keep error metadata fields though)
        extra_fields = current_fields - expected_fields
        for field in extra_fields:
            if field not in {"_validation_error", "_error_type"}:
                del normalized[field]

        return normalized

    def process_item(self, item: dict) -> dict:
        """Process an item by adding it to the appropriate buffer.

        Args:
            item: Validated item or error item dictionary

        Returns:
            The item (unchanged)
        """
        # Check if this is an error item
        if "_validation_error" in item:
            self.errors_processed += 1
            self.error_items_buffer.append(item)
            self.spider.logger.debug(
                f"Added error item to buffer (category: {item.get('category')}, "
                f"buffer size: {len(self.error_items_buffer)}/{self.buffer_size})"
            )
            if len(self.error_items_buffer) >= self.buffer_size:
                self.spider.logger.info(
                    f"Error buffer full ({len(self.error_items_buffer)} items), "
                    "triggering batch write"
                )
                self._write_error_batch()
        else:
            self.items_processed += 1
            self.items_buffer.append(item)
            self.spider.logger.debug(
                f"Added item to buffer (category: {item.get('category')}, "
                f"make: {item.get('make')}, model: {item.get('model')}, "
                f"buffer size: {len(self.items_buffer)}/{self.buffer_size})"
            )
            if len(self.items_buffer) >= self.buffer_size:
                self.spider.logger.info(
                    f"Buffer full ({len(self.items_buffer)} items), "
                    "triggering batch write"
                )
                self._write_batch()

        return item

    def _write_batch(self) -> None:
        """Write buffered items to Unity Catalog Delta table."""
        batch_size = len(self.items_buffer)
        self.spider.logger.info(
            f"→ Writing batch of {batch_size} items to Unity Catalog"
        )

        if not self.table_manager:
            raise RuntimeError(
                "✗ Table manager not initialized. Cannot write batch. "
                f"Failing spider with {batch_size} items in buffer."
            )

        try:
            # Group by category in a single pass for efficiency
            items_by_category: dict[str, list[dict]] = {
                "tractor": [],
                "combine": [],
                "implement": [],
            }

            for item in self.items_buffer:
                category = item.get("category")
                if category in items_by_category:
                    items_by_category[category].append(item)
                else:
                    self.spider.logger.warning(
                        f"Unknown category '{category}' for item: "
                        f"{item.get('make')} {item.get('model')}"
                    )

            # Log category breakdown
            self.spider.logger.info(
                f"  Category breakdown: "
                f"{len(items_by_category.get('tractor', []))} tractors, "
                f"{len(items_by_category.get('combine', []))} combines, "
                f"{len(items_by_category.get('implement', []))} implements"
            )

            # Write to appropriate tables
            if items_by_category["tractor"]:
                count = len(items_by_category["tractor"])
                self.spider.logger.info(
                    f"  Inserting {count} records into 'tractors' table..."
                )
                self.table_manager.insert_records(
                    "tractors", items_by_category["tractor"]
                )
                self.items_written += len(items_by_category["tractor"])
                self.spider.logger.info(f"  ✓ Successfully wrote {count} tractors")

            if items_by_category["combine"]:
                count = len(items_by_category["combine"])
                self.spider.logger.info(
                    f"  Inserting {count} records into 'combines' table..."
                )
                self.table_manager.insert_records(
                    "combines", items_by_category["combine"]
                )
                self.items_written += len(items_by_category["combine"])
                self.spider.logger.info(f"  ✓ Successfully wrote {count} combines")

            if items_by_category["implement"]:
                count = len(items_by_category["implement"])
                self.spider.logger.info(
                    f"  Inserting {count} records into 'implements' table..."
                )
                self.table_manager.insert_records(
                    "implements", items_by_category["implement"]
                )
                self.items_written += len(items_by_category["implement"])
                self.spider.logger.info(f"  ✓ Successfully wrote {count} implements")

            self.spider.logger.info("✓ Batch write completed successfully")

        except Exception as e:
            self.spider.logger.error(
                f"✗ Error writing batch to Unity Catalog: {type(e).__name__}: {e}",
                exc_info=True,
            )
            # Clear buffer before re-raising to avoid duplicate writes
            self.items_buffer = []
            # Re-raise to fail the spider immediately
            raise

        # Only clear buffer on success
        self.items_buffer = []

    def _write_error_batch(self) -> None:
        """Write buffered error items to Unity Catalog error tables."""
        batch_size = len(self.error_items_buffer)
        self.spider.logger.info(
            f"→ Writing batch of {batch_size} error items to Unity Catalog error tables"
        )

        if not self.table_manager:
            raise RuntimeError(
                "✗ Table manager not initialized. Cannot write error batch. "
                f"Failing spider with {batch_size} error items in buffer."
            )

        try:
            # Group by category in a single pass for efficiency
            error_items_by_category: dict[str, list[dict]] = {
                "tractor": [],
                "combine": [],
                "implement": [],
            }

            for error_item in self.error_items_buffer:
                category = error_item.get("category")
                if category in error_items_by_category:
                    # Normalize error item to ensure consistent schema
                    normalized_item = self._normalize_error_item(error_item, category)
                    error_items_by_category[category].append(normalized_item)
                else:
                    self.spider.logger.warning(
                        f"Unknown category '{category}' for error item: "
                        f"{error_item.get('make')} {error_item.get('model')}"
                    )

            # Log category breakdown
            self.spider.logger.info(
                f"  Error category breakdown: "
                f"{len(error_items_by_category.get('tractor', []))} tractors, "
                f"{len(error_items_by_category.get('combine', []))} combines, "
                f"{len(error_items_by_category.get('implement', []))} implements"
            )

            # Write to appropriate error tables
            if error_items_by_category["tractor"]:
                count = len(error_items_by_category["tractor"])
                self.spider.logger.info(
                    f"  Inserting {count} records into 'tractors_error' table..."
                )
                self.table_manager.insert_records(
                    "tractors_error", error_items_by_category["tractor"]
                )
                self.errors_written += len(error_items_by_category["tractor"])
                self.spider.logger.info(
                    f"  ✓ Successfully wrote {count} failed tractors to error table"
                )

            if error_items_by_category["combine"]:
                count = len(error_items_by_category["combine"])
                self.spider.logger.info(
                    f"  Inserting {count} records into 'combines_error' table..."
                )
                self.table_manager.insert_records(
                    "combines_error", error_items_by_category["combine"]
                )
                self.errors_written += len(error_items_by_category["combine"])
                self.spider.logger.info(
                    f"  ✓ Successfully wrote {count} failed combines to error table"
                )

            if error_items_by_category["implement"]:
                count = len(error_items_by_category["implement"])
                self.spider.logger.info(
                    f"  Inserting {count} records into 'implements_error' table..."
                )
                self.table_manager.insert_records(
                    "implements_error", error_items_by_category["implement"]
                )
                self.errors_written += len(error_items_by_category["implement"])
                self.spider.logger.info(
                    f"  ✓ Successfully wrote {count} failed implements to error table"
                )

            self.spider.logger.info("✓ Error batch write completed successfully")

        except Exception as e:
            error_msg = (
                f"✗ Error writing error batch to Unity Catalog: "
                f"{type(e).__name__}: {e}"
            )
            self.spider.logger.error(error_msg, exc_info=True)
            # Clear buffer before re-raising to avoid duplicate writes
            self.error_items_buffer = []
            # Re-raise to fail the spider immediately
            raise

        # Only clear buffer on success
        self.error_items_buffer = []

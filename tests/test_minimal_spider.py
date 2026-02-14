"""Minimal test spider for debugging batch write issues.

This spider uses the same pipeline as the real scraper but with minimal
test data to isolate the batch write problem.
"""

import logging
import scrapy
from scrapy.crawler import CrawlerProcess

from scrapers.pipelines import UnityCatalogWriterPipeline, ValidationPipeline


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)


class TestItem(scrapy.Item):
    """Test equipment item matching our real scraper format."""

    make = scrapy.Field()
    model = scrapy.Field()
    category = scrapy.Field()
    year_start = scrapy.Field()
    year_end = scrapy.Field()
    engine_hp = scrapy.Field()
    drive_type = scrapy.Field()
    source = scrapy.Field()
    url = scrapy.Field()


class MinimalTestSpider(scrapy.Spider):
    """Minimal spider that yields test items to trigger batch writes."""

    name = "minimal_test"
    allowed_domains = ["test.local"]

    def start_requests(self):
        """Don't make real requests."""
        return []

    def generate_items(self):
        """Generate mocked items to test the pipeline.

        This yields items one at a time, which will trigger a batch write
        when the buffer reaches 10 items.
        """
        for i in range(15):  # More than buffer size (10) to trigger writes
            yield {
                "id": f"test-{i:03d}",
                "make": f"TestMake{i}",
                "model": f"TestModel{i}",
                "category": "tractor",
                "year_start": 1980 + i,
                "year_end": 1985 + i,
                "engine_hp": 50 + (i * 5),
                "drive_type": "2WD" if i % 2 == 0 else "4WD",
                "source": "test",
                "url": f"https://test.local/{i}",
            }


def run_test_spider():
    """Run the minimal test spider with batch write pipeline."""
    logger = logging.getLogger(__name__)

    logger.info("=" * 60)
    logger.info("Running Minimal Test Spider")
    logger.info("=" * 60)

    # Configure minimal spider settings
    process = CrawlerProcess(
        settings={
            "ROBOTSTXT_OBEY": False,
            # Enable pipelines
            "ITEM_PIPELINES": {
                "scrapers.pipelines.ValidationPipeline": 100,
                "scrapers.pipelines.UnityCatalogWriterPipeline": 200,
            },
            # Log level
            "LOG_LEVEL": "INFO",
        }
    )

    # Create spider instance and manually yield items
    spider = MinimalTestSpider()
    logger.info(f"Created spider: {spider.name}")

    # Instead of running the crawler with HTTP requests,
    # we'll manually test the pipeline with generated items
    logger.info("Generating test items and passing through pipelines...")

    try:
        # Create pipeline instances
        class FakeCrawler:
            def __init__(self):
                self.spider = spider

        crawler = FakeCrawler()

        validation_pipeline = ValidationPipeline.from_crawler(crawler)
        writer_pipeline = UnityCatalogWriterPipeline.from_crawler(crawler)

        # Open pipelines
        logger.info("Opening pipelines...")
        validation_pipeline.process_item({})  # Dummy to test
        writer_pipeline.open_spider()

        # Generate and process items
        logger.info("Processing generated items...")
        item_count = 0
        for item in spider.generate_items():
            logger.info(f"Processing item {item_count + 1}...")
            # Validate
            validated_item = validation_pipeline.process_item(item)
            # Write
            writer_pipeline.process_item(validated_item)
            item_count += 1

        logger.info(f"Processed {item_count} items")

        # Close pipelines (flushes remaining items)
        logger.info("Closing pipelines...")
        writer_pipeline.close_spider()

        logger.info("=" * 60)
        logger.info("✓ Test spider completed successfully!")
        logger.info("=" * 60)

    except Exception as e:
        logger.error("=" * 60)
        logger.error(f"✗ Test spider failed: {type(e).__name__}: {e}")
        logger.error("=" * 60)
        import traceback
        traceback.print_exc()
        raise


if __name__ == "__main__":
    try:
        run_test_spider()
    except Exception as e:
        exit(1)

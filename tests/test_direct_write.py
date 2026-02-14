"""Direct test of Unity Catalog write operations without Scrapy pipeline.

This test isolates the write operation to debug connection issues.
"""

import logging
from core.databricks_utils import get_table_manager


# Configure logging to see what's happening
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger(__name__)


def test_single_item_write():
    """Test writing a single mocked tractor item to Unity Catalog."""
    logger.info("=" * 60)
    logger.info("Direct Write Test - Single Item")
    logger.info("=" * 60)

    try:
        # Initialize the table manager
        logger.info("Step 1: Getting table manager...")
        manager = get_table_manager()
        logger.info("✓ Table manager initialized successfully")

        # Create a minimal mocked tractor item
        mocked_item = {
            "id": "test-001",
            "make": "John Deere",
            "model": "4020",
            "category": "tractor",
            "year_start": 1985,
            "year_end": 1990,
            "engine_hp": 80,
            "drive_type": "2WD",
            "source": "test",
            "url": "https://test.example.com",
        }

        logger.info(f"Step 2: Prepared mocked item: {mocked_item}")

        # Try to insert the single item
        logger.info("Step 3: Attempting to insert single item...")
        manager.insert_records("tractors", [mocked_item])
        logger.info("✓ Successfully wrote single item to tractors table")

        # Try to query it back to verify
        logger.info("Step 4: Querying tractors table to verify...")
        results = manager.query_table("tractors")
        logger.info(f"✓ Query successful, got {len(results)} total records")

        # Try another write
        logger.info("Step 5: Attempting second insert...")
        mocked_item_2 = {
            "id": "test-002",
            "make": "Case IH",
            "model": "1086",
            "category": "tractor",
            "year_start": 1980,
            "year_end": 1985,
            "engine_hp": 100,
            "drive_type": "4WD",
            "source": "test",
            "url": "https://test.example.com",
        }
        manager.insert_records("tractors", [mocked_item_2])
        logger.info("✓ Successfully wrote second item")

        logger.info("=" * 60)
        logger.info("Test completed successfully!")
        logger.info("=" * 60)

    except Exception as e:
        logger.error("=" * 60)
        logger.error(f"✗ Test failed with error: {type(e).__name__}: {e}")
        logger.error("=" * 60)
        import traceback
        traceback.print_exc()
        raise


def test_batch_write():
    """Test writing multiple items in a batch (like the pipeline does)."""
    logger.info("=" * 60)
    logger.info("Direct Write Test - Batch Write")
    logger.info("=" * 60)

    try:
        logger.info("Step 1: Getting table manager...")
        manager = get_table_manager()
        logger.info("✓ Table manager initialized")

        # Create a batch of 10 items (replicating the buffer size)
        logger.info("Step 2: Creating batch of 10 items...")
        batch_items = []
        for i in range(10):
            item = {
                "id": f"batch-{i:03d}",
                "make": f"Make{i}",
                "model": f"Model{i}",
                "category": "tractor",
                "year_start": 1980 + i,
                "year_end": 1985 + i,
                "engine_hp": 50 + (i * 5),
                "drive_type": "2WD" if i % 2 == 0 else "4WD",
                "source": "test",
                "url": f"https://test.example.com/{i}",
            }
            batch_items.append(item)

        logger.info(f"Step 3: Writing batch of {len(batch_items)} items...")
        manager.insert_records("tractors", batch_items)
        logger.info(f"✓ Successfully wrote batch of {len(batch_items)} items")

        logger.info("=" * 60)
        logger.info("Batch test completed successfully!")
        logger.info("=" * 60)

    except Exception as e:
        logger.error("=" * 60)
        logger.error(f"✗ Batch test failed: {type(e).__name__}: {e}")
        logger.error("=" * 60)
        import traceback
        traceback.print_exc()
        raise


if __name__ == "__main__":
    # Run both tests
    try:
        test_single_item_write()
        test_batch_write()
        logger.info("\n✓ All tests passed!\n")
    except Exception as e:
        logger.info(f"\n✗ Tests failed: {e}\n")
        exit(1)

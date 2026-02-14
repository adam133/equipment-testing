"""Tests for Scrapy pipelines and pipeline configuration."""

import importlib
from unittest.mock import Mock

import pytest
from scrapy import Spider

from core.models import EquipmentCategory
from scrapers.pipelines import UnityCatalogWriterPipeline, ValidationPipeline


@pytest.fixture
def mock_spider():
    """Create a mock spider for testing."""

    class MockSpider(Spider):
        name = "test_spider"

        def __init__(self):
            super().__init__()

    return MockSpider()


@pytest.fixture
def valid_tractor_item():
    """Create a valid tractor item for testing."""
    return {
        "make": "John Deere",
        "model": "5075E",
        "category": "tractor",
        "series": "5E Series",
        "engine_hp": 75,
        "pto_hp": 65,
        "source_url": "https://example.com/tractor",
    }


@pytest.fixture
def invalid_item():
    """Create an invalid item for testing."""
    return {
        "make": "John Deere",
        # Missing required 'model' field
        "category": "tractor",
    }


class TestValidationPipeline:
    """Tests for the ValidationPipeline."""

    @pytest.fixture
    def pipeline(self):
        """Create a ValidationPipeline instance."""
        return ValidationPipeline()

    def test_process_valid_item(self, pipeline, mock_spider, valid_tractor_item):
        """Test processing a valid item."""
        # Set up the crawler attribute
        pipeline.crawler = Mock()
        pipeline.crawler.spider = mock_spider

        result = pipeline.process_item(valid_tractor_item)

        # Should return validated item
        assert result is not None
        assert result["make"] == "John Deere"
        assert result["model"] == "5075E"
        assert result["category"] == EquipmentCategory.TRACTOR.value

    def test_process_invalid_item(self, pipeline, mock_spider, invalid_item):
        """Test processing an invalid item returns error item."""
        # Set up the crawler attribute
        pipeline.crawler = Mock()
        pipeline.crawler.spider = mock_spider

        result = pipeline.process_item(invalid_item)

        # Should return error item instead of raising DropItem
        assert result is not None
        assert "_validation_error" in result
        assert "_error_type" in result
        assert result["_error_type"] == "ValidationError"
        # Original data should be preserved
        assert result["make"] == "John Deere"
        assert result["category"] == "tractor"

    def test_process_item_with_extra_fields(self, pipeline, mock_spider):
        """Test that extra fields are handled correctly."""
        # Set up the crawler attribute
        pipeline.crawler = Mock()
        pipeline.crawler.spider = mock_spider

        item = {
            "make": "John Deere",
            "model": "5075E",
            "category": "tractor",
            "extra_field": "should be ignored",
        }

        result = pipeline.process_item(item)

        # Should validate and strip extra fields per Pydantic model config
        assert result is not None
        assert result["make"] == "John Deere"
        assert result["model"] == "5075E"

    def test_process_combine_item(self, pipeline, mock_spider):
        """Test processing a combine harvester item."""
        # Set up the crawler attribute
        pipeline.crawler = Mock()
        pipeline.crawler.spider = mock_spider

        item = {
            "make": "Case IH",
            "model": "8250",
            "category": "combine",
            "separator_width_inches": 35,
            "grain_tank_capacity_bu": 300,
            "source_url": "https://example.com/combine",
        }

        result = pipeline.process_item(item)

        assert result is not None
        assert result["make"] == "Case IH"
        assert result["category"] == EquipmentCategory.COMBINE.value
        assert result["separator_width_inches"] == 35

    def test_process_implement_item(self, pipeline, mock_spider):
        """Test processing an implement item."""
        # Set up the crawler attribute
        pipeline.crawler = Mock()
        pipeline.crawler.spider = mock_spider

        item = {
            "make": "John Deere",
            "model": "1890",
            "category": "implement",
            "working_width_ft": 60,
            "number_of_rows": 24,
            "source_url": "https://example.com/implement",
        }

        result = pipeline.process_item(item)

        assert result is not None
        assert result["make"] == "John Deere"
        assert result["category"] == EquipmentCategory.IMPLEMENT.value
        assert result["working_width_ft"] == 60


class TestUnityCatalogWriterPipeline:
    """Tests for the UnityCatalogWriterPipeline."""

    @pytest.fixture
    def pipeline(self):
        """Create a UnityCatalogWriterPipeline instance."""
        return UnityCatalogWriterPipeline()

    def test_pipeline_initialization(self, pipeline):
        """Test that pipeline initializes correctly."""
        assert pipeline.items_buffer == []
        assert pipeline.error_items_buffer == []
        assert pipeline.buffer_size == 100
        assert pipeline.table_manager is None

    def test_open_spider(self, pipeline, mock_spider):
        """Test open_spider initialization."""
        # Set up the crawler attribute
        pipeline.crawler = Mock()
        pipeline.crawler.spider = mock_spider

        pipeline.open_spider()

        # Buffers should be reset
        assert pipeline.items_buffer == []
        assert pipeline.error_items_buffer == []

    def test_close_spider(self, pipeline, mock_spider):
        """Test close_spider cleanup."""
        # Set up the crawler attribute
        pipeline.crawler = Mock()
        pipeline.crawler.spider = mock_spider

        pipeline.open_spider()

        # Add some items to buffer
        pipeline.items_buffer = [{"test": "item"}]

        pipeline.close_spider()

        # Buffer should be cleared after close
        assert len(pipeline.items_buffer) == 0

    def test_process_item_adds_to_buffer(
        self, pipeline, mock_spider, valid_tractor_item
    ):
        """Test that process_item adds items to buffer."""
        # Set up the crawler attribute
        pipeline.crawler = Mock()
        pipeline.crawler.spider = mock_spider

        pipeline.open_spider()

        result = pipeline.process_item(valid_tractor_item)

        # Should return the item unchanged
        assert result == valid_tractor_item

        # Should add to buffer
        assert len(pipeline.items_buffer) == 1
        assert pipeline.items_buffer[0] == valid_tractor_item

    def test_process_multiple_items(self, pipeline, mock_spider):
        """Test processing multiple items."""
        # Set up the crawler attribute
        pipeline.crawler = Mock()
        pipeline.crawler.spider = mock_spider

        pipeline.open_spider()

        items = [
            {
                "make": "John Deere",
                "model": f"Model{i}",
                "category": "tractor",
                "source_url": f"https://example.com/{i}",
            }
            for i in range(5)
        ]

        for item in items:
            pipeline.process_item(item)

        # All items should be in buffer
        assert len(pipeline.items_buffer) == 5

    def test_buffer_flush_on_close(self, pipeline, mock_spider, valid_tractor_item):
        """Test that buffer is flushed when spider closes."""
        # Set up the crawler attribute
        pipeline.crawler = Mock()
        pipeline.crawler.spider = mock_spider

        pipeline.open_spider()
        pipeline.process_item(valid_tractor_item)

        # Buffer should have item
        assert len(pipeline.items_buffer) == 1

        # Close spider (should attempt to flush)
        pipeline.close_spider()

        # After close, buffer should be empty (even if write failed due to no
        # connection). The _write_batch method clears the buffer regardless of
        # write success
        assert len(pipeline.items_buffer) == 0

    def test_process_error_item_adds_to_error_buffer(self, pipeline, mock_spider):
        """Test that error items are added to error buffer."""
        # Set up the crawler attribute
        pipeline.crawler = Mock()
        pipeline.crawler.spider = mock_spider

        pipeline.open_spider()

        # Create an error item
        error_item = {
            "make": "John Deere",
            "category": "tractor",
            "_validation_error": "Field required: model",
            "_error_type": "ValidationError",
        }

        result = pipeline.process_item(error_item)

        # Should return the item unchanged
        assert result == error_item

        # Should add to error buffer, not regular buffer
        assert len(pipeline.error_items_buffer) == 1
        assert len(pipeline.items_buffer) == 0
        assert pipeline.error_items_buffer[0] == error_item

    def test_error_buffer_flush_on_close(self, pipeline, mock_spider):
        """Test that error buffer is flushed when spider closes."""
        # Set up the crawler attribute
        pipeline.crawler = Mock()
        pipeline.crawler.spider = mock_spider

        pipeline.open_spider()

        error_item = {
            "make": "John Deere",
            "category": "tractor",
            "_validation_error": "Field required: model",
            "_error_type": "ValidationError",
        }

        pipeline.process_item(error_item)

        # Error buffer should have item
        assert len(pipeline.error_items_buffer) == 1

        # Close spider (should attempt to flush)
        pipeline.close_spider()

        # After close, error buffer should be empty
        assert len(pipeline.error_items_buffer) == 0

    def test_mixed_valid_and_error_items(
        self, pipeline, mock_spider, valid_tractor_item
    ):
        """Test processing both valid and error items."""
        # Set up the crawler attribute
        pipeline.crawler = Mock()
        pipeline.crawler.spider = mock_spider

        pipeline.open_spider()

        # Process valid item
        pipeline.process_item(valid_tractor_item)

        # Process error item
        error_item = {
            "make": "Case IH",
            "category": "combine",
            "_validation_error": "Invalid separator_type",
            "_error_type": "ValidationError",
        }
        pipeline.process_item(error_item)

        # Valid item should be in items buffer
        assert len(pipeline.items_buffer) == 1
        assert pipeline.items_buffer[0] == valid_tractor_item

        # Error item should be in error buffer
        assert len(pipeline.error_items_buffer) == 1
        assert pipeline.error_items_buffer[0] == error_item

    def test_normalize_error_item_adds_missing_fields(self, pipeline, mock_spider):
        """Test that _normalize_error_item adds missing fields with None."""
        # Set up the crawler attribute
        pipeline.crawler = Mock()
        pipeline.crawler.spider = mock_spider

        pipeline.open_spider()

        # Create an error item with only a few fields
        error_item = {
            "make": "John Deere",
            "model": "5075E",
            "category": "tractor",
            "_validation_error": "Some validation error",
            "_error_type": "ValidationError",
        }

        # Normalize the error item
        normalized = pipeline._normalize_error_item(error_item, "tractor")

        # Should have all tractor model fields
        from core.models import Tractor

        expected_fields = set(Tractor.model_fields.keys())

        # Check that all expected fields are present
        for field in expected_fields:
            assert field in normalized, f"Missing field: {field}"

        # Original fields should be preserved
        assert normalized["make"] == "John Deere"
        assert normalized["model"] == "5075E"
        assert normalized["category"] == "tractor"

        # Error metadata should be preserved
        assert normalized["_validation_error"] == "Some validation error"
        assert normalized["_error_type"] == "ValidationError"

        # Missing fields should be None
        assert normalized.get("pto_hp") is None
        assert normalized.get("engine_hp") is None

    def test_normalize_error_item_removes_extra_fields(self, pipeline, mock_spider):
        """Test that _normalize_error_item removes fields not in the model."""
        # Set up the crawler attribute
        pipeline.crawler = Mock()
        pipeline.crawler.spider = mock_spider

        pipeline.open_spider()

        # Create an error item with extra fields not in the model
        error_item = {
            "make": "John Deere",
            "model": "5075E",
            "category": "tractor",
            "extra_field_1": "should be removed",
            "extra_field_2": "also removed",
            "_validation_error": "Some validation error",
            "_error_type": "ValidationError",
        }

        # Normalize the error item
        normalized = pipeline._normalize_error_item(error_item, "tractor")

        # Extra fields should be removed (but error metadata preserved)
        assert "extra_field_1" not in normalized
        assert "extra_field_2" not in normalized
        assert "_validation_error" in normalized
        assert "_error_type" in normalized

    def test_normalize_error_item_consistent_schemas(self, pipeline, mock_spider):
        """Test that normalizing multiple error items creates consistent schemas."""
        # Set up the crawler attribute
        pipeline.crawler = Mock()
        pipeline.crawler.spider = mock_spider

        pipeline.open_spider()

        # Create multiple error items with different fields
        error_item_1 = {
            "make": "John Deere",
            "model": "5075E",
            "category": "tractor",
            "pto_hp": 65,
            "engine_hp": 75,
            "_validation_error": "Error 1",
            "_error_type": "ValidationError",
        }

        error_item_2 = {
            "make": "Case IH",
            "model": "Farmall 100A",
            "category": "tractor",
            "weight_lbs": 5500,
            "wheelbase_inches": 85,
            "_validation_error": "Error 2",
            "_error_type": "ValidationError",
        }

        # Normalize both items
        normalized_1 = pipeline._normalize_error_item(error_item_1, "tractor")
        normalized_2 = pipeline._normalize_error_item(error_item_2, "tractor")

        # Both should have exactly the same set of keys
        assert set(normalized_1.keys()) == set(normalized_2.keys())

        # Should include all tractor model fields
        from core.models import Tractor

        expected_fields = set(Tractor.model_fields.keys())
        for field in expected_fields:
            assert field in normalized_1
            assert field in normalized_2


class TestPipelineConfiguration:
    """Tests for pipeline configuration from settings."""

    def test_pipeline_classes_are_importable(self):
        """Test that all configured pipeline classes can be imported."""
        # Import settings module
        from scrapers import settings

        # Get configured pipelines
        pipelines = settings.ITEM_PIPELINES

        # Verify each pipeline class can be imported
        for pipeline_path in pipelines.keys():
            module_path, class_name = pipeline_path.rsplit(".", 1)

            # Import the module
            module = importlib.import_module(module_path)

            # Verify the class exists
            assert hasattr(module, class_name), (
                f"Module '{module_path}' does not have class '{class_name}'"
            )

            # Get the class
            pipeline_class = getattr(module, class_name)

            # Verify it's a class
            assert isinstance(pipeline_class, type), f"'{pipeline_path}' is not a class"

    def test_validation_pipeline_is_configured(self):
        """Test that ValidationPipeline is in settings."""
        from scrapers import settings

        pipelines = settings.ITEM_PIPELINES

        # Should have ValidationPipeline configured
        assert any("ValidationPipeline" in path for path in pipelines.keys()), (
            "ValidationPipeline not found in ITEM_PIPELINES"
        )

    def test_writer_pipeline_is_configured(self):
        """Test that a writer pipeline is configured."""
        from scrapers import settings

        pipelines = settings.ITEM_PIPELINES

        # Should have a writer pipeline (UnityCatalogWriterPipeline)
        assert any("WriterPipeline" in path for path in pipelines.keys()), (
            "No WriterPipeline found in ITEM_PIPELINES"
        )

    def test_pipeline_priorities_are_correct(self):
        """Test that pipeline priorities are set correctly."""
        from scrapers import settings

        pipelines = settings.ITEM_PIPELINES

        # ValidationPipeline should run first (lower priority number)
        validation_priority = None
        writer_priority = None

        for path, priority in pipelines.items():
            if "ValidationPipeline" in path:
                validation_priority = priority
            elif "WriterPipeline" in path:
                writer_priority = priority

        # Both should be configured
        assert validation_priority is not None, "ValidationPipeline not configured"
        assert writer_priority is not None, "Writer pipeline not configured"

        # Validation should run before writer
        assert validation_priority < writer_priority, (
            "ValidationPipeline should have lower priority (run first) "
            "than WriterPipeline"
        )

    def test_can_instantiate_all_pipelines(self):
        """Test that all configured pipelines can be instantiated."""
        from scrapers import settings

        pipelines = settings.ITEM_PIPELINES

        for pipeline_path in pipelines.keys():
            module_path, class_name = pipeline_path.rsplit(".", 1)
            module = importlib.import_module(module_path)
            pipeline_class = getattr(module, class_name)

            # Try to instantiate
            try:
                instance = pipeline_class()
                assert instance is not None
            except Exception as e:
                pytest.fail(f"Failed to instantiate {pipeline_path}: {e}")

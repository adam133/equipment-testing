"""Test transmission type and year validation fixes for Quality Farm Supply spider."""

import pytest

from scrapers.spiders.quality_farm_supply import QualityFarmSupplySpider


class TestTransmissionMapping:
    """Test comprehensive transmission type mapping."""

    @pytest.fixture
    def spider(self):
        """Create a QualityFarmSupplySpider instance."""
        return QualityFarmSupplySpider()

    @pytest.mark.parametrize(
        "input_value,expected_output",
        [
            # Manual transmission variants
            ("sm", "manual"),
            ("SM", "manual"),
            ("synchro", "manual"),
            ("SYNCHRO", "manual"),
            ("gear", "manual"),
            ("GEAR", "manual"),
            ("sg", "manual"),
            ("SG", "manual"),
            ("ss", "manual"),
            ("SS", "manual"),
            ("cs", "manual"),
            ("CS", "manual"),
            ("quad", "manual"),
            ("QUAD", "manual"),
            ("std", "manual"),
            ("STD", "manual"),
            ("cm&pl", "manual"),
            ("CM&PL", "manual"),
            ("partial sync", "manual"),
            ("PARTIAL SYNC", "manual"),
            # Powershift variants
            ("powersync", "powershift"),
            ("POWERSYNC", "powershift"),
            ("pq", "powershift"),
            ("PQ", "powershift"),
            ("ps", "powershift"),
            ("PS", "powershift"),
            # Hydrostatic
            ("hydro", "hydrostatic"),
            ("HYDRO", "hydrostatic"),
            # CVT/IVT
            ("cvt", "cvt"),
            ("CVT", "cvt"),
            ("ivt", "ivt"),
            ("IVT", "ivt"),
            # Unknown should map to "other"
            ("unknown", "other"),
            ("xyz", "other"),
        ],
    )
    def test_transmission_type_mapping(self, spider, input_value, expected_output):
        """Test that various transmission type abbreviations map correctly."""
        api_data = {
            "spec": {
                "Transmission std": input_value,
            }
        }
        result = spider._map_api_response_to_tractor(
            api_data, "TEST", "MODEL", "http://test.com"
        )
        assert result.get("transmission_type") == expected_output

    def test_unknown_transmission_maps_to_other(self, spider):
        """Test that unknown transmission types map to 'other'."""
        api_data = {
            "spec": {
                "Transmission std": "completely_unknown_type",
            }
        }
        result = spider._map_api_response_to_tractor(
            api_data, "TEST", "MODEL", "http://test.com"
        )
        assert result.get("transmission_type") == "other"


class TestYearValidation:
    """Test year validation and correction logic."""

    @pytest.fixture
    def spider(self):
        """Create a QualityFarmSupplySpider instance."""
        return QualityFarmSupplySpider()

    @pytest.mark.parametrize(
        "year_range,expected_start,expected_end",
        [
            # Normal cases
            ("1998-1999", 1998, 1999),
            ("2010-2020", 2010, 2020),
            # Two-digit years (should add 1900)
            ("93-99", 1993, 1999),
            ("80-85", 1980, 1985),
            # Three-digit year_start (e.g., 193 -> 1993)
            ("193-1996", 1993, 1996),
            # Three-digit year_end (e.g., 165 -> 1965)
            ("1960-165", 1960, 1965),
            # Five-digit year_end (e.g., 19999 -> 1999)
            ("1996-19999", 1996, 1999),
            # Single year (no end)
            ("1995", 1995, None),
        ],
    )
    def test_year_validation(self, spider, year_range, expected_start, expected_end):
        """Test that various year formats are parsed and corrected properly."""
        api_data = {
            "spec": {
                "Years manufactured": year_range,
            }
        }
        result = spider._map_api_response_to_tractor(
            api_data, "TEST", "MODEL", "http://test.com"
        )

        assert result.get("year_start") == expected_start
        if expected_end is not None:
            assert result.get("year_end") == expected_end

    def test_invalid_years_are_skipped(self, spider):
        """Test that invalid years outside 1900-2100 range are skipped."""
        api_data = {
            "spec": {
                "Years manufactured": "1800-2200",  # Both out of range
            }
        }
        result = spider._map_api_response_to_tractor(
            api_data, "TEST", "MODEL", "http://test.com"
        )

        # Should not include invalid years
        assert "year_start" not in result
        assert "year_end" not in result

"""Tests for FlatFileExtractor and CDCHandler."""

import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from etl.extractor import FlatFileExtractor
from etl.cdc_handler import CDCHandler


# --- FlatFileExtractor ---

def test_csv_extraction_basic():
    extractor = FlatFileExtractor("test")
    content = "id,name,value\n1,Alpha,100\n2,Beta,200\n"
    records = extractor.extract_csv_from_string(content)
    assert len(records) == 2
    assert records[0]["id"] == "1"
    assert records[0]["name"] == "Alpha"


def test_csv_empty_strings_become_none():
    extractor = FlatFileExtractor("test")
    content = "id,name,value\n1,,100\n"
    records = extractor.extract_csv_from_string(content)
    assert records[0]["name"] is None


def test_csv_file_extraction(tmp_path):
    extractor = FlatFileExtractor("test")
    csv_file = tmp_path / "test.csv"
    csv_file.write_text("account_nk,account_name,currency\nACC001,Alpha Ltd,GBP\nACC002,Beta Corp,USD\n")
    records = extractor.extract_csv(csv_file)
    assert len(records) == 2
    assert records[1]["account_name"] == "Beta Corp"


def test_csv_file_not_found():
    extractor = FlatFileExtractor("test")
    with pytest.raises(FileNotFoundError):
        extractor.extract_csv(Path("/nonexistent/file.csv"))


def test_csv_pipe_delimiter():
    extractor = FlatFileExtractor("test")
    content = "id|name|value\n1|Alpha|100\n"
    records = extractor.extract_csv_from_string(content, delimiter="|")
    assert records[0]["name"] == "Alpha"


# --- CDCHandler ---

def test_cdc_no_previous_watermark():
    handler = CDCHandler(watermark_col="updated_at")
    records = [
        {"id": 1, "name": "A", "updated_at": "2024-01-15T10:00:00"},
        {"id": 2, "name": "B", "updated_at": "2024-01-15T11:00:00"},
    ]
    changed, new_wm = handler.filter_changed_records(records, "transactions")
    assert len(changed) == 2
    assert new_wm == "2024-01-15T11:00:00"


def test_cdc_filters_old_records():
    handler = CDCHandler(watermark_col="updated_at", watermark_store={"transactions": "2024-01-15T10:30:00"})
    records = [
        {"id": 1, "name": "A", "updated_at": "2024-01-15T10:00:00"},  # Old
        {"id": 2, "name": "B", "updated_at": "2024-01-15T11:00:00"},  # New
    ]
    changed, new_wm = handler.filter_changed_records(records, "transactions")
    assert len(changed) == 1
    assert changed[0]["id"] == 2


def test_cdc_classify_inserts_and_updates():
    handler = CDCHandler(watermark_col="updated_at")
    current = [
        {"nk": "A", "val": 100, "updated_at": "2024-01-15"},
        {"nk": "B", "val": 200, "updated_at": "2024-01-15"},  # Changed
        {"nk": "C", "val": 300, "updated_at": "2024-01-15"},  # New
    ]
    from etl.cdc_handler import _row_hash
    previous_hashes = {
        "A": _row_hash({"nk": "A", "val": 100, "updated_at": "2024-01-15"}),
        "B": _row_hash({"nk": "B", "val": 999, "updated_at": "2024-01-14"}),  # Different val
    }
    changes = handler.classify_changes(current, previous_hashes, "nk")
    assert len(changes["inserts"]) == 1  # C is new
    assert len(changes["updates"]) == 1  # B changed
    assert len(changes["deletes"]) == 0


def test_cdc_detects_deletes():
    handler = CDCHandler(watermark_col="updated_at")
    current = [{"nk": "A", "val": 100, "updated_at": "2024-01-15"}]
    from etl.cdc_handler import _row_hash
    previous_hashes = {
        "A": _row_hash({"nk": "A", "val": 100, "updated_at": "2024-01-15"}),
        "B": _row_hash({"nk": "B", "val": 200, "updated_at": "2024-01-14"}),  # Gone
    }
    changes = handler.classify_changes(current, previous_hashes, "nk")
    assert len(changes["deletes"]) == 1
    assert changes["deletes"][0]["nk"] == "B"


def test_cdc_watermark_persistence():
    handler = CDCHandler(watermark_col="updated_at")
    handler.set_watermark("orders", "2024-01-20T12:00:00")
    assert handler.get_watermark("orders") == "2024-01-20T12:00:00"
    assert handler.get_watermark("nonexistent") is None

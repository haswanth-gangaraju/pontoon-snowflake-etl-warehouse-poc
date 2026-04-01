"""Tests for DataValidator and row-count reconciliation."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from quality.validator import DataValidator, reconcile_row_counts

SCHEMA_CONFIG = {
    "required_columns": ["source_id", "account_nk", "transaction_date"],
    "numeric_columns": ["quantity", "price", "notional_value"],
    "max_null_rate": 0.05,
    "allowed_values": {"transaction_type": ["BUY", "SELL", "TRANSFER", "DIVIDEND"]},
}

VALID_RECORDS = [
    {"source_id": "T001", "account_nk": "ACC001", "transaction_date": "2024-01-15", "transaction_type": "BUY", "quantity": "100", "price": "50.5", "notional_value": "5050.0"},
    {"source_id": "T002", "account_nk": "ACC002", "transaction_date": "2024-01-16", "transaction_type": "SELL", "quantity": "50", "price": "55.0", "notional_value": "2750.0"},
]


def test_validator_passes_valid_records():
    v = DataValidator(SCHEMA_CONFIG)
    passed, errors = v.validate(VALID_RECORDS)
    assert passed is True
    assert errors == []


def test_validator_fails_missing_required_column():
    bad = [{"account_nk": "ACC001", "transaction_date": "2024-01-15"}]  # Missing source_id
    v = DataValidator(SCHEMA_CONFIG)
    passed, errors = v.validate(bad)
    assert passed is False
    assert any("source_id" in e for e in errors)


def test_validator_fails_high_null_rate():
    records = [
        {"source_id": None, "account_nk": "ACC001", "transaction_date": "2024-01-15"},
        {"source_id": None, "account_nk": "ACC002", "transaction_date": "2024-01-16"},
        {"source_id": "T003", "account_nk": "ACC003", "transaction_date": "2024-01-17"},
    ]
    v = DataValidator(SCHEMA_CONFIG)
    passed, errors = v.validate(records)
    assert passed is False
    assert any("source_id" in e and "Null rate" in e for e in errors)


def test_validator_fails_disallowed_values():
    bad = [{"source_id": "T001", "account_nk": "ACC001", "transaction_date": "2024-01-15", "transaction_type": "INVALID"}]
    v = DataValidator(SCHEMA_CONFIG)
    passed, errors = v.validate(bad)
    assert passed is False
    assert any("transaction_type" in e for e in errors)


def test_validator_empty_records():
    v = DataValidator(SCHEMA_CONFIG)
    passed, errors = v.validate([])
    assert passed is False


# --- Row-count reconciliation ---

def test_reconcile_exact_match():
    passed, msg = reconcile_row_counts(1000, 1000, "transactions")
    assert passed is True


def test_reconcile_within_tolerance():
    passed, msg = reconcile_row_counts(1000, 999, "transactions", tolerance=0.002)
    assert passed is True


def test_reconcile_exceeds_tolerance():
    passed, msg = reconcile_row_counts(1000, 900, "transactions", tolerance=0.001)
    assert passed is False
    assert "FAIL" in msg


def test_reconcile_zero_source():
    passed, msg = reconcile_row_counts(0, 0, "transactions")
    assert passed is False

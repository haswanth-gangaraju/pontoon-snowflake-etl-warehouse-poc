"""Tests for SCD Type 1 and Type 2 handlers."""

import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from warehouse.scd_handler import SCDType1Handler, SCDType2Handler, FAR_FUTURE_DATE


# --- SCD Type 1 ---

def test_scd1_new_record():
    handler = SCDType1Handler(natural_key_col="account_nk", surrogate_key_col="account_sk")
    incoming = [{"account_nk": "ACC001", "account_name": "Alpha Ltd", "currency": "GBP"}]
    inserts, updates = handler.apply(incoming, existing={})
    assert len(inserts) == 1
    assert len(updates) == 0
    assert inserts[0]["account_nk"] == "ACC001"


def test_scd1_unchanged_record():
    handler = SCDType1Handler(natural_key_col="account_nk", surrogate_key_col="account_sk")
    existing_row = {"account_sk": 1, "account_nk": "ACC001", "account_name": "Alpha Ltd", "currency": "GBP"}
    incoming = [{"account_nk": "ACC001", "account_name": "Alpha Ltd", "currency": "GBP"}]
    inserts, updates = handler.apply(incoming, existing={"ACC001": existing_row})
    assert len(inserts) == 0
    assert len(updates) == 0


def test_scd1_updated_record():
    handler = SCDType1Handler(natural_key_col="account_nk", surrogate_key_col="account_sk")
    existing_row = {"account_sk": 1, "account_nk": "ACC001", "account_name": "Alpha Ltd", "currency": "GBP"}
    incoming = [{"account_nk": "ACC001", "account_name": "Alpha Holdings Ltd", "currency": "GBP"}]
    inserts, updates = handler.apply(incoming, existing={"ACC001": existing_row})
    assert len(inserts) == 0
    assert len(updates) == 1
    assert updates[0]["account_name"] == "Alpha Holdings Ltd"
    assert updates[0]["account_sk"] == 1  # Surrogate key preserved


# --- SCD Type 2 ---

def test_scd2_new_record():
    handler = SCDType2Handler(natural_key_col="account_nk")
    incoming = [{"account_nk": "ACC001", "account_name": "Alpha Ltd", "currency": "GBP"}]
    new_rows, expire_nks = handler.apply(incoming, existing_current={}, effective_date=date(2024, 1, 15))
    assert len(new_rows) == 1
    assert len(expire_nks) == 0
    assert new_rows[0]["effective_from"] == "2024-01-15"
    assert new_rows[0]["effective_to"] == FAR_FUTURE_DATE.isoformat()
    assert new_rows[0]["is_current"] is True


def test_scd2_unchanged_record():
    handler = SCDType2Handler(natural_key_col="account_nk")
    base = {"account_nk": "ACC001", "account_name": "Alpha Ltd", "currency": "GBP"}
    # Build the hash as the handler would
    from warehouse.scd_handler import _attribute_hash
    existing_hash = _attribute_hash(base, exclude_cols=["sk", "effective_from", "effective_to", "is_current", "row_hash"])
    existing_row = dict(base)
    existing_row["row_hash"] = existing_hash
    incoming = [dict(base)]
    new_rows, expire_nks = handler.apply(incoming, existing_current={"ACC001": existing_row})
    assert len(new_rows) == 0
    assert len(expire_nks) == 0


def test_scd2_changed_record_expires_and_inserts():
    handler = SCDType2Handler(natural_key_col="account_nk")
    from warehouse.scd_handler import _attribute_hash
    base = {"account_nk": "ACC001", "account_name": "Alpha Ltd", "currency": "GBP"}
    existing_hash = _attribute_hash(base, exclude_cols=["sk", "effective_from", "effective_to", "is_current", "row_hash"])
    existing_row = dict(base)
    existing_row["row_hash"] = existing_hash

    changed = {"account_nk": "ACC001", "account_name": "Alpha Holdings Ltd", "currency": "GBP"}
    new_rows, expire_nks = handler.apply([changed], existing_current={"ACC001": existing_row}, effective_date=date(2024, 6, 1))
    assert len(new_rows) == 1
    assert len(expire_nks) == 1
    assert "ACC001" in expire_nks
    assert new_rows[0]["account_name"] == "Alpha Holdings Ltd"
    assert new_rows[0]["effective_from"] == "2024-06-01"


def test_scd2_multiple_records():
    handler = SCDType2Handler(natural_key_col="account_nk")
    incoming = [
        {"account_nk": "ACC001", "account_name": "Alpha Ltd"},
        {"account_nk": "ACC002", "account_name": "Beta Corp"},
    ]
    new_rows, expire_nks = handler.apply(incoming, existing_current={})
    assert len(new_rows) == 2
    assert len(expire_nks) == 0

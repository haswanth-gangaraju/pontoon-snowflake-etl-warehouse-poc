"""
Data quality validator — schema validation, null rate checks, and row-count reconciliation.
Used as quality gates between extraction and warehouse load stages.
"""

import logging
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


class DataValidator:
    """Validates extracted records against schema expectations."""

    def __init__(self, schema_config: Dict):
        self.required_cols = schema_config.get("required_columns", [])
        self.numeric_cols = schema_config.get("numeric_columns", [])
        self.date_cols = schema_config.get("date_columns", [])
        self.max_null_rate = schema_config.get("max_null_rate", 0.05)
        self.allowed_values = schema_config.get("allowed_values", {})

    def validate(self, records: List[Dict]) -> Tuple[bool, List[str]]:
        """
        Run all validations. Returns (passed: bool, errors: list[str]).
        """
        if not records:
            return False, ["No records to validate"]

        errors = []
        errors.extend(self._check_required_columns(records))
        errors.extend(self._check_null_rates(records))
        errors.extend(self._check_allowed_values(records))

        passed = len(errors) == 0
        if passed:
            logger.info(f"Validation PASSED: {len(records)} records, 0 errors")
        else:
            logger.warning(f"Validation FAILED: {len(records)} records, {len(errors)} errors")

        return passed, errors

    def _check_required_columns(self, records: List[Dict]) -> List[str]:
        errors = []
        actual = set(records[0].keys())
        for col in self.required_cols:
            if col not in actual:
                errors.append(f"Missing required column: '{col}'")
        return errors

    def _check_null_rates(self, records: List[Dict]) -> List[str]:
        errors = []
        n = len(records)
        for col in self.required_cols:
            nulls = sum(1 for r in records if r.get(col) is None or r.get(col) == "")
            rate = nulls / n
            if rate > self.max_null_rate:
                errors.append(f"Null rate for '{col}': {rate:.1%} > threshold {self.max_null_rate:.1%}")
        return errors

    def _check_allowed_values(self, records: List[Dict]) -> List[str]:
        errors = []
        for col, allowed in self.allowed_values.items():
            violations = [r.get(col) for r in records if r.get(col) not in allowed and r.get(col) is not None]
            if violations:
                errors.append(f"Column '{col}' has {len(violations)} values not in allowed set: {set(violations)}")
        return errors


def reconcile_row_counts(
    source_count: int, target_count: int, source_name: str,
    tolerance: float = 0.001
) -> Tuple[bool, str]:
    """
    Gate: source_count ≈ target_count within tolerance.
    Returns (passed: bool, message: str).
    """
    if source_count == 0:
        return False, f"FAIL: Source '{source_name}' has 0 records"

    diff = abs(source_count - target_count) / source_count

    if diff > tolerance:
        msg = (
            f"FAIL: Row-count mismatch for '{source_name}': "
            f"source={source_count}, target={target_count} ({diff:.2%} deviation > {tolerance:.2%} tolerance)"
        )
        logger.error(msg)
        return False, msg

    msg = (
        f"PASS: Row-count reconciliation '{source_name}': "
        f"source={source_count}, target={target_count} ({diff:.4%} deviation)"
    )
    logger.info(msg)
    return True, msg

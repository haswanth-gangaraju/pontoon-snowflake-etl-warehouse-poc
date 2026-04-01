"""
SCD Handler — Slowly Changing Dimension management for Kimball dimensional model.
Supports SCD Type 1 (overwrite) and SCD Type 2 (historical rows with effective dating).
"""

import hashlib
import json
import logging
from datetime import date, datetime, timezone
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

FAR_FUTURE_DATE = date(9999, 12, 31)


def _attribute_hash(record: Dict, exclude_cols: Optional[List[str]] = None) -> str:
    """Hash non-key attributes to detect changes."""
    exclude = set(exclude_cols or [])
    data = {k: v for k, v in sorted(record.items()) if k not in exclude}
    return hashlib.md5(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


class SCDType1Handler:
    """
    SCD Type 1: Overwrite the existing dimension row with the latest values.
    No history is preserved. Use for attributes where history is irrelevant.
    """

    def __init__(self, natural_key_col: str, surrogate_key_col: str = "sk"):
        self.nk_col = natural_key_col
        self.sk_col = surrogate_key_col

    def apply(
        self, incoming: List[Dict], existing: Dict[str, Dict]
    ) -> Tuple[List[Dict], List[Dict]]:
        """
        Apply SCD Type 1 logic.
        Returns (rows_to_insert, rows_to_update).
        """
        inserts, updates = [], []

        for record in incoming:
            nk = str(record.get(self.nk_col, ""))
            current = existing.get(nk)

            if current is None:
                inserts.append(record)
            else:
                # Check if any attribute changed
                current_hash = _attribute_hash(current, exclude_cols=[self.sk_col])
                incoming_hash = _attribute_hash(record, exclude_cols=[self.sk_col])
                if current_hash != incoming_hash:
                    row = dict(record)
                    row[self.sk_col] = current[self.sk_col]  # Preserve surrogate key
                    updates.append(row)

        logger.info(f"SCD Type 1: {len(inserts)} inserts, {len(updates)} updates")
        return inserts, updates


class SCDType2Handler:
    """
    SCD Type 2: Preserve history by expiring old rows and inserting new ones.
    Each row has effective_from / effective_to / is_current columns.
    """

    def __init__(
        self,
        natural_key_col: str,
        surrogate_key_col: str = "sk",
        effective_from_col: str = "effective_from",
        effective_to_col: str = "effective_to",
        is_current_col: str = "is_current",
        row_hash_col: str = "row_hash",
        exclude_from_hash: Optional[List[str]] = None,
    ):
        self.nk_col = natural_key_col
        self.sk_col = surrogate_key_col
        self.eff_from = effective_from_col
        self.eff_to = effective_to_col
        self.is_current = is_current_col
        self.hash_col = row_hash_col
        self.exclude_hash = set(exclude_from_hash or [
            surrogate_key_col, effective_from_col, effective_to_col,
            is_current_col, row_hash_col
        ])

    def apply(
        self,
        incoming: List[Dict],
        existing_current: Dict[str, Dict],
        effective_date: Optional[date] = None,
    ) -> Tuple[List[Dict], List[str]]:
        """
        Apply SCD Type 2 logic.
        Returns:
          - new_rows: rows to INSERT into the dimension table
          - expire_nks: natural keys of current rows to EXPIRE (set effective_to + is_current=False)
        """
        if effective_date is None:
            effective_date = datetime.now(tz=timezone.utc).date()

        new_rows: List[Dict] = []
        expire_nks: List[str] = []

        for record in incoming:
            nk = str(record.get(self.nk_col, ""))
            current = existing_current.get(nk)
            incoming_hash = _attribute_hash(record, exclude_cols=list(self.exclude_hash))

            if current is None:
                # New dimension member — straight insert
                row = dict(record)
                row[self.eff_from] = effective_date.isoformat()
                row[self.eff_to] = FAR_FUTURE_DATE.isoformat()
                row[self.is_current] = True
                row[self.hash_col] = incoming_hash
                new_rows.append(row)

            elif current.get(self.hash_col) != incoming_hash:
                # Attribute changed — expire old row, insert new
                expire_nks.append(nk)

                row = dict(record)
                row[self.eff_from] = effective_date.isoformat()
                row[self.eff_to] = FAR_FUTURE_DATE.isoformat()
                row[self.is_current] = True
                row[self.hash_col] = incoming_hash
                new_rows.append(row)
            # else: no change — skip

        logger.info(
            f"SCD Type 2: {len(new_rows)} new rows, {len(expire_nks)} rows to expire"
        )
        return new_rows, expire_nks

    def generate_expire_update(self, nk: str, expire_date: date) -> Dict:
        """Build the update payload to close an expiring dimension row."""
        return {
            self.nk_col: nk,
            self.eff_to: expire_date.isoformat(),
            self.is_current: False,
        }

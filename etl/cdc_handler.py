"""
CDC Handler — Change Data Capture for near real-time integration.
Detects changed records since last watermark and applies inserts/updates/deletes.
"""

import hashlib
import json
import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


def _row_hash(record: Dict, key_cols: Optional[List[str]] = None) -> str:
    """Compute a deterministic hash of a record for change detection."""
    if key_cols:
        data = {k: record.get(k) for k in sorted(key_cols)}
    else:
        data = {k: record[k] for k in sorted(record.keys())}
    return hashlib.md5(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


class CDCHandler:
    """
    Watermark-based CDC: tracks the high-watermark of a timestamp/sequence column
    to detect new and changed records since the last extraction run.
    """

    def __init__(self, watermark_col: str = "updated_at", watermark_store: Optional[Dict] = None):
        self.watermark_col = watermark_col
        self._watermarks: Dict[str, str] = watermark_store or {}

    def get_watermark(self, source_table: str) -> Optional[str]:
        """Return the last known watermark for a source table."""
        return self._watermarks.get(source_table)

    def set_watermark(self, source_table: str, value: str) -> None:
        """Update the watermark after a successful extraction."""
        self._watermarks[source_table] = value
        logger.info(f"Watermark updated: {source_table} → {value}")

    def filter_changed_records(
        self, records: List[Dict], source_table: str
    ) -> Tuple[List[Dict], str]:
        """
        Filter records to only those changed since the last watermark.
        Returns (changed_records, new_max_watermark).
        """
        last_watermark = self.get_watermark(source_table)

        changed = []
        max_wm = last_watermark

        for r in records:
            wm_val = r.get(self.watermark_col)
            if wm_val is None:
                continue

            wm_str = str(wm_val)

            if last_watermark is None or wm_str > last_watermark:
                changed.append(r)

            if max_wm is None or wm_str > max_wm:
                max_wm = wm_str

        logger.info(
            f"CDC filter: {source_table} | previous_watermark={last_watermark} | "
            f"new_watermark={max_wm} | changed_records={len(changed)}/{len(records)}"
        )
        return changed, max_wm or ""

    def classify_changes(
        self, current_records: List[Dict], previous_hashes: Dict[str, str],
        natural_key_col: str
    ) -> Dict[str, List[Dict]]:
        """
        Classify records as INSERT, UPDATE, or DELETE by comparing to previous hash state.
        Returns {"inserts": [...], "updates": [...], "deletes": [...]}.
        """
        inserts, updates, deletes = [], [], []

        current_keys = set()
        for r in current_records:
            nk = str(r.get(natural_key_col, ""))
            current_keys.add(nk)

            current_hash = _row_hash(r)
            prev_hash = previous_hashes.get(nk)

            if prev_hash is None:
                inserts.append(r)
            elif current_hash != prev_hash:
                updates.append(r)
            # else: unchanged, skip

        # Records in previous but not in current = deletes
        for nk in previous_hashes:
            if nk not in current_keys:
                deletes.append({natural_key_col: nk, "_cdc_op": "DELETE"})

        logger.info(
            f"CDC classify: {len(inserts)} inserts, {len(updates)} updates, {len(deletes)} deletes"
        )
        return {"inserts": inserts, "updates": updates, "deletes": deletes}

    def build_upsert_batch(self, changes: Dict[str, List[Dict]]) -> List[Dict]:
        """
        Merge inserts and updates into a single upsert batch.
        Each record gets a _cdc_op tag for downstream processing.
        """
        batch = []
        ts = datetime.now(tz=timezone.utc).isoformat()
        for r in changes.get("inserts", []):
            row = dict(r); row["_cdc_op"] = "INSERT"; row["_cdc_ts"] = ts
            batch.append(row)
        for r in changes.get("updates", []):
            row = dict(r); row["_cdc_op"] = "UPDATE"; row["_cdc_ts"] = ts
            batch.append(row)
        return batch

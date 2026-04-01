"""
Multi-source ETL Extractor — simulates Matillion-style extraction.
Supports: relational databases (PostgreSQL), CSV flat files, REST APIs.
"""

import csv
import json
import logging
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

logger = logging.getLogger(__name__)


class DatabaseExtractor:
    """Extracts records from a relational database (PostgreSQL/SQL Server pattern)."""

    def __init__(self, connection_config: Dict):
        self.host = connection_config["host"]
        self.database = connection_config["database"]
        self.schema = connection_config.get("schema", "public")
        self.source_name = connection_config["source_name"]

    def extract_table(
        self, table: str, columns: Optional[List[str]] = None,
        where_clause: Optional[str] = None, batch_size: int = 10000
    ) -> Iterator[List[Dict]]:
        """
        Extract records from a table in batches.
        Yields batches of records as lists of dicts.
        """
        col_list = ", ".join(columns) if columns else "*"
        base_query = f"SELECT {col_list} FROM {self.schema}.{table}"
        if where_clause:
            base_query += f" WHERE {where_clause}"

        logger.info(f"DB extract: {self.source_name}.{self.schema}.{table} (batch_size={batch_size})")
        logger.info(f"Query: {base_query}")

        # Simulate extraction — in production this calls psycopg2/pyodbc
        logger.info(f"Would execute query and yield {batch_size}-row batches from {table}")
        # Yield empty batch for simulation
        yield []

    def extract_incremental(self, table: str, watermark_col: str, last_value: Any) -> List[Dict]:
        """Extract only records changed since last_value (incremental load pattern)."""
        where = f"{watermark_col} > '{last_value}'"
        logger.info(f"Incremental extract: {table} WHERE {where}")
        return []


class FlatFileExtractor:
    """Extracts records from CSV/delimited flat files."""

    def __init__(self, source_name: str = "flat_files"):
        self.source_name = source_name

    def extract_csv(
        self, file_path: Path, delimiter: str = ",",
        encoding: str = "utf-8", skip_header: bool = True
    ) -> List[Dict]:
        """Extract all records from a CSV file."""
        if not file_path.exists():
            raise FileNotFoundError(f"Flat file not found: {file_path}")

        records = []
        with open(file_path, encoding=encoding, newline="") as f:
            reader = csv.DictReader(f, delimiter=delimiter)
            for row in reader:
                # Normalise empty strings to None
                cleaned = {k: (v.strip() if v.strip() != "" else None) for k, v in row.items()}
                records.append(cleaned)

        logger.info(f"Flat file extract: {file_path.name} → {len(records)} records")
        return records

    def extract_csv_from_string(self, content: str, delimiter: str = ",") -> List[Dict]:
        """Extract records from a CSV string (e.g., downloaded from SFTP)."""
        reader = csv.DictReader(StringIO(content), delimiter=delimiter)
        records = []
        for row in reader:
            cleaned = {k: (v.strip() if v.strip() != "" else None) for k, v in row.items()}
            records.append(cleaned)
        return records


class APIExtractor:
    """Extracts records from a REST API endpoint."""

    def __init__(self, config: Dict):
        self.endpoint = config["endpoint"]
        self.auth_token = config.get("auth_token")
        self.source_name = config["source_name"]
        self.page_size = config.get("page_size", 500)

    def extract_paginated(self, params: Optional[Dict] = None) -> List[Dict]:
        """
        Extract all pages from a paginated API endpoint.
        Returns flattened list of all records.
        """
        import requests

        headers = {"Accept": "application/json"}
        if self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"

        all_records = []
        page = 1

        while True:
            page_params = dict(params or {})
            page_params.update({"page": page, "page_size": self.page_size})

            try:
                resp = requests.get(self.endpoint, headers=headers, params=page_params, timeout=30)
                resp.raise_for_status()
                data = resp.json()
            except Exception as e:
                logger.error(f"API extract failed on page {page}: {e}")
                break

            # Handle common pagination shapes
            if isinstance(data, list):
                if not data:
                    break
                all_records.extend(data)
                if len(data) < self.page_size:
                    break
            elif isinstance(data, dict):
                records = data.get("data", data.get("results", data.get("items", [])))
                all_records.extend(records)
                has_next = data.get("has_next", data.get("next_page", None))
                if not records or not has_next:
                    break
            else:
                break

            page += 1
            logger.info(f"API extract page {page}: {len(all_records)} total records so far")

        logger.info(f"API extract complete: {self.source_name} → {len(all_records)} records")
        return all_records


class ExtractionMetadata:
    """Tracks extraction run metadata for auditability."""

    def __init__(self, run_id: str, source_name: str, table_or_endpoint: str):
        self.run_id = run_id
        self.source_name = source_name
        self.table_or_endpoint = table_or_endpoint
        self.start_ts = datetime.now(tz=timezone.utc)
        self.end_ts: Optional[datetime] = None
        self.records_extracted = 0
        self.status = "running"
        self.error: Optional[str] = None

    def complete(self, records_extracted: int):
        self.end_ts = datetime.now(tz=timezone.utc)
        self.records_extracted = records_extracted
        self.status = "success"

    def fail(self, error: str):
        self.end_ts = datetime.now(tz=timezone.utc)
        self.status = "failed"
        self.error = error

    def to_dict(self) -> Dict:
        return {
            "run_id": self.run_id,
            "source": self.source_name,
            "table": self.table_or_endpoint,
            "start_ts": self.start_ts.isoformat(),
            "end_ts": self.end_ts.isoformat() if self.end_ts else None,
            "records_extracted": self.records_extracted,
            "status": self.status,
            "error": self.error,
        }

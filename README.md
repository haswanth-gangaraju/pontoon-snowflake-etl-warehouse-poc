# Snowflake ETL Data Warehouse — Kimball Dimensional Model POC

A production-grade demonstration of enterprise ETL/ELT and Snowflake data warehouse patterns for large-scale data infrastructure. Implements Kimball dimensional modelling with multi-source extraction (databases, flat files, REST APIs), near real-time CDC integration, Snowflake RBAC security, and data quality validation gates.

## Architecture Overview

```
External Sources
  ┌────────────────┬─────────────────┬──────────────┐
  │  PostgreSQL DB │  CSV Flat Files  │  REST API    │
  └───────┬────────┴────────┬─────────┴──────┬───────┘
          │                 │                │
          ▼                 ▼                ▼
┌─────────────────────────────────────────────────────┐
│              ETL EXTRACTION LAYER                   │
│  Multi-source extractors + CDC change detection     │
│  Batch (hourly/daily) + Near real-time CDC          │
└───────────────────┬─────────────────────────────────┘
                    │  (Schema validation + null checks)
                    ▼
┌─────────────────────────────────────────────────────┐
│            SNOWFLAKE STAGING LAYER                  │
│  Raw staging tables, schema-on-write validation     │
└───────────────────┬─────────────────────────────────┘
                    │  (Row-count reconciliation gate)
                    ▼
┌─────────────────────────────────────────────────────┐
│        KIMBALL DIMENSIONAL MODEL (STAR SCHEMA)      │
│                                                     │
│  Fact Tables:                                       │
│    fact_transactions  fact_positions                │
│                                                     │
│  Dimension Tables (SCD Type 1/2):                  │
│    dim_account  dim_instrument  dim_date  dim_org   │
│                                                     │
│  Security: RBAC roles (ANALYST, ENGINEER, ADMIN)   │
└───────────────────┬─────────────────────────────────┘
                    ▼
         Analytics / Reporting Consumers
```

## Tech Stack

| Component | Technology |
|---|---|
| Data Warehouse | Snowflake (simulated via Python/SQL patterns) |
| ETL/ELT | Matillion-style Python orchestration |
| Sources | PostgreSQL, CSV flat files, REST API |
| Data Modelling | Kimball star schema (SCD Type 1 & 2) |
| Integration | Batch ETL + Near real-time CDC |
| Security | RBAC role hierarchy (DDL scripts) |
| Quality | Schema validation, row-count reconciliation, null checks |
| Testing | pytest (26 tests) |

## Project Structure

```
pontoon-snowflake-etl-warehouse-poc/
├── etl/
│   ├── extractor.py          # Multi-source extraction (DB, CSV, API)
│   ├── cdc_handler.py        # Change data capture — near real-time delta detection
│   └── loader.py             # Snowflake staging load + upsert patterns
├── warehouse/
│   ├── schema.py             # Kimball dimensional model definitions (DDL)
│   ├── scd_handler.py        # SCD Type 1 & 2 dimension management
│   └── rbac_setup.py        # Snowflake RBAC role hierarchy DDL
├── quality/
│   ├── validator.py          # Schema validation, null rates, row-count reconciliation
│   └── profiler.py           # Data profiling — distributions, freshness, anomalies
├── tests/
│   ├── test_extractor.py
│   ├── test_scd_handler.py
│   └── test_validator.py
├── requirements.txt
└── README.md
```

## Kimball Dimensional Model

### Fact Tables
```sql
-- fact_transactions: daily transaction grain
CREATE TABLE fact_transactions (
    transaction_sk      BIGINT AUTOINCREMENT PRIMARY KEY,
    account_sk          BIGINT NOT NULL,
    instrument_sk       BIGINT NOT NULL,
    date_sk             INT NOT NULL,
    org_sk              BIGINT NOT NULL,
    transaction_type    VARCHAR(20),
    quantity            DECIMAL(18,6),
    price               DECIMAL(18,6),
    notional_value      DECIMAL(18,2),
    settlement_date_sk  INT,
    source_system       VARCHAR(50),
    load_ts             TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);
```

### SCD Type 2 Dimension Example
```sql
-- dim_account: SCD Type 2 with effective dating
CREATE TABLE dim_account (
    account_sk          BIGINT AUTOINCREMENT PRIMARY KEY,
    account_nk          VARCHAR(50) NOT NULL,   -- natural key
    account_name        VARCHAR(200),
    account_type        VARCHAR(50),
    currency            CHAR(3),
    legal_entity        VARCHAR(100),
    -- SCD Type 2 columns
    effective_from      DATE NOT NULL,
    effective_to        DATE,
    is_current          BOOLEAN DEFAULT TRUE,
    row_hash            VARCHAR(64)             -- change detection
);
```

## Running the POC

```bash
pip install -r requirements.txt

# Run ETL extraction (batch mode)
python -m etl.extractor --mode batch --source all

# Run CDC near real-time delta
python -m etl.cdc_handler --source-table transactions --watermark-col updated_at

# Run data quality validation
python -m quality.validator --check all

# Run all tests
pytest tests/ -v
```

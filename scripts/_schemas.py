from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd


@dataclass(frozen=True)
class Schema:
    name: str
    required_columns: tuple[str, ...]
    numeric_columns: tuple[str, ...] = ()


SCHEMAS: dict[str, Schema] = {
    "prices_daily": Schema(
        name="prices_daily",
        required_columns=("Date",),
    ),
    "fundamentals": Schema(
        name="fundamentals",
        required_columns=(
            "sector", "ticker", "company", "market", "fiscal_period",
            "revenue", "net_income", "roe", "gross_margin", "debt_to_asset",
            "pe", "pb", "ev_ebitda", "ev_sales", "source_url", "source_date", "as_of",
        ),
        numeric_columns=(
            "revenue", "net_income", "roe", "gross_margin", "debt_to_asset",
            "pe", "pb", "ev_ebitda", "ev_sales",
        ),
    ),
    "income_trends_detail": Schema(
        name="income_trends_detail",
        required_columns=("sector", "ticker", "company", "fiscal_year", "revenue", "net_income"),
        numeric_columns=("fiscal_year", "revenue", "net_income"),
    ),
    "income_trends_sector_index": Schema(
        name="income_trends_sector_index",
        required_columns=("sector", "fiscal_year", "revenue_index", "net_income_index"),
        numeric_columns=("fiscal_year", "revenue_index", "net_income_index"),
    ),
    "chart_summary": Schema(
        name="chart_summary",
        required_columns=("sector", "ticker", "benchmark", "return_1y", "return_3y", "volatility_1y", "relative_latest"),
    ),
}


class SchemaError(ValueError):
    pass


def validate(frame: pd.DataFrame, schema_name: str) -> None:
    schema = SCHEMAS[schema_name]
    missing = [c for c in schema.required_columns if c not in frame.columns]
    if missing:
        raise SchemaError(f"{schema.name}: missing required columns {missing}")
    for col in schema.numeric_columns:
        coerced = pd.to_numeric(frame[col], errors="coerce")
        if frame[col].notna().any() and coerced.isna().all():
            raise SchemaError(f"{schema.name}: column '{col}' contains no numeric values")


def write_validated(frame: pd.DataFrame, schema_name: str, path: Path, logger=None, **to_csv_kwargs) -> None:
    """Validate then write. On failure, write to <path>.rejected.csv and raise."""
    try:
        validate(frame, schema_name)
    except SchemaError as exc:
        rejected = path.with_suffix(path.suffix + ".rejected.csv")
        rejected.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(rejected, index=to_csv_kwargs.get("index", False), encoding="utf-8-sig")
        if logger is not None:
            logger.error("Schema validation failed for %s: %s. Wrote %s.", schema_name, exc, rejected)
        raise
    path.parent.mkdir(parents=True, exist_ok=True)
    to_csv_kwargs.setdefault("index", False)
    to_csv_kwargs.setdefault("encoding", "utf-8-sig")
    frame.to_csv(path, **to_csv_kwargs)

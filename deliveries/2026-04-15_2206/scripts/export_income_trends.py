from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import yfinance as yf
import yaml


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "research_scope.yaml"
DETAIL_PATH = ROOT / "data" / "processed" / "income_trends_detail.csv"
AGG_PATH = ROOT / "data" / "processed" / "income_trends_sector_agg.csv"


@dataclass(frozen=True)
class Equity:
    sector: str
    ticker: str
    company: str


def load_config() -> dict:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def collect_equities(config: dict) -> list[Equity]:
    rows: list[Equity] = []
    seen: set[tuple[str, str]] = set()
    for sector in config["sectors"]:
        for item in sector["sample_stocks"]:
            key = (sector["name"], item["ticker"])
            if key in seen:
                continue
            seen.add(key)
            rows.append(Equity(sector=sector["name"], ticker=item["ticker"], company=item["name"]))
    return rows


def pick_value(frame: pd.DataFrame, labels: list[str], column) -> float | None:
    for label in labels:
        if label in frame.index and column in frame.columns:
            value = frame.at[label, column]
            if pd.notna(value):
                return float(value)
    return None


def fetch_rows(eq: Equity) -> list[dict]:
    income = yf.Ticker(eq.ticker).income_stmt
    if income is None or income.empty:
        return []

    rows: list[dict] = []
    columns = sorted(income.columns)[-4:]
    for col in columns:
        revenue = pick_value(income, ["Total Revenue", "Operating Revenue"], col)
        net_income = pick_value(
            income,
            ["Net Income Common Stockholders", "Net Income", "Net Income Including Noncontrolling Interests"],
            col,
        )
        rows.append(
            {
                "sector": eq.sector,
                "ticker": eq.ticker,
                "company": eq.company,
                "fiscal_year": pd.to_datetime(col).year,
                "revenue": revenue if revenue is not None else "",
                "net_income": net_income if net_income is not None else "",
            }
        )
    return rows


def main() -> None:
    config = load_config()
    cache_dir = ROOT / ".cache" / "yfinance"
    cache_dir.mkdir(parents=True, exist_ok=True)
    yf.set_tz_cache_location(str(cache_dir))
    DETAIL_PATH.parent.mkdir(parents=True, exist_ok=True)

    detail_rows: list[dict] = []
    for eq in collect_equities(config):
        detail_rows.extend(fetch_rows(eq))

    detail = pd.DataFrame(detail_rows)
    detail.to_csv(DETAIL_PATH, index=False, encoding="utf-8-sig")

    agg = (
        detail.assign(revenue=pd.to_numeric(detail["revenue"], errors="coerce"), net_income=pd.to_numeric(detail["net_income"], errors="coerce"))
        .groupby(["sector", "fiscal_year"], as_index=False)[["revenue", "net_income"]]
        .sum(min_count=1)
        .sort_values(["sector", "fiscal_year"])
    )
    agg.to_csv(AGG_PATH, index=False, encoding="utf-8-sig")
    print(f"Wrote {DETAIL_PATH}")
    print(f"Wrote {AGG_PATH}")


if __name__ == "__main__":
    main()

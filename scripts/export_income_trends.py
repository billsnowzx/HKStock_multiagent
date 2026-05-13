from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import yfinance as yf
from _schemas import write_validated
from _util import ROOT, archive_file, configure_logging, load_config, retry_yf, setup_yfinance_cache


@dataclass(frozen=True)
class Equity:
    sector: str
    ticker: str
    company: str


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


@retry_yf
def _yf_income_stmt(ticker_symbol: str) -> pd.DataFrame:
    return yf.Ticker(ticker_symbol).income_stmt


def fetch_rows(eq: Equity) -> list[dict]:
    try:
        income = _yf_income_stmt(eq.ticker)
    except Exception:
        return []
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
    logger = configure_logging("export_income_trends")
    as_of = str(config["as_of_date"])
    detail_path = ROOT / config["paths"]["income_trends_detail"]
    index_path = ROOT / config["paths"]["income_trends_sector_index"]
    setup_yfinance_cache()
    detail_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.parent.mkdir(parents=True, exist_ok=True)

    detail_rows: list[dict] = []
    for eq in collect_equities(config):
        detail_rows.extend(fetch_rows(eq))

    detail = pd.DataFrame(detail_rows)
    write_validated(detail, "income_trends_detail", detail_path, logger=logger)

    numeric = detail.assign(
        revenue=pd.to_numeric(detail["revenue"], errors="coerce"),
        net_income=pd.to_numeric(detail["net_income"], errors="coerce"),
    )
    # Build per-company index in local currency (base year per company = first available year = 100),
    # then take the median index across sample companies per sector / fiscal_year.
    # This avoids cross-currency summation (see report.md methodology note).
    indexed_parts: list[pd.DataFrame] = []
    for _key, grp in numeric.sort_values("fiscal_year").groupby(["sector", "ticker"]):
        grp = grp.dropna(subset=["revenue", "net_income"], how="all")
        if grp.empty:
            continue
        base_rev = grp["revenue"].dropna().iloc[0] if grp["revenue"].notna().any() else None
        base_ni = grp["net_income"].dropna().iloc[0] if grp["net_income"].notna().any() else None
        part = grp[["sector", "ticker", "fiscal_year"]].copy()
        part["revenue_index"] = grp["revenue"] / base_rev * 100 if base_rev else pd.NA
        part["net_income_index"] = grp["net_income"] / base_ni * 100 if base_ni else pd.NA
        indexed_parts.append(part)

    if indexed_parts:
        indexed = pd.concat(indexed_parts, ignore_index=True)
        sector_index = (
            indexed.groupby(["sector", "fiscal_year"], as_index=False)[["revenue_index", "net_income_index"]]
            .median()
            .sort_values(["sector", "fiscal_year"])
        )
    else:
        sector_index = pd.DataFrame(columns=["sector", "fiscal_year", "revenue_index", "net_income_index"])
    write_validated(sector_index, "income_trends_sector_index", index_path, logger=logger)
    archive_file(as_of, detail_path)
    archive_file(as_of, index_path)
    logger.info("Wrote %s", detail_path)
    logger.info("Wrote %s", index_path)


if __name__ == "__main__":
    main()

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass

import pandas as pd
import yfinance as yf
from _schemas import write_validated
from _util import ROOT, archive_file, configure_logging, load_config, retry_yf, setup_yfinance_cache

OUT_PATH = ROOT / "data" / "curated" / "fundamentals.csv"


@dataclass(frozen=True)
class Equity:
    sector: str
    ticker: str
    company: str
    market: str


def load_existing() -> pd.DataFrame | None:
    if not OUT_PATH.exists():
        return None
    frame = pd.read_csv(OUT_PATH)
    return frame if not frame.empty else None


def collect_equities(config: dict) -> list[Equity]:
    rows: list[Equity] = []
    seen: set[str] = set()
    for sector in config["sectors"]:
        sector_name = sector.get("name", sector["key"])
        for bucket in ("core_stocks", "sample_stocks"):
            for item in sector[bucket]:
                ticker = item["ticker"]
                if ticker in seen:
                    continue
                seen.add(ticker)
                rows.append(Equity(sector=sector_name, ticker=ticker, company=item["name"], market=item.get("market", "")))
    return rows


def first_value(frame: pd.DataFrame, labels: list[str]) -> float | None:
    if frame is None or frame.empty:
        return None
    for label in labels:
        if label in frame.index:
            values = frame.loc[label].dropna()
            if not values.empty:
                return float(values.iloc[0])
    return None


def as_pct(value: float | None) -> float | None:
    """yfinance returns ROE / margins as a fraction (0.23 = 23%). Convert to percent unconditionally."""
    if value is None:
        return None
    return round(float(value) * 100, 2)


def as_round(value: float | None, ndigits: int = 2) -> float | None:
    if value is None:
        return None
    try:
        return round(float(value), ndigits)
    except (TypeError, ValueError):
        return None


@retry_yf
def _yf_fetch(ticker_symbol: str) -> tuple[dict, pd.DataFrame]:
    ticker = yf.Ticker(ticker_symbol)
    return ticker.get_info(), ticker.balance_sheet


def build_row(eq: Equity, as_of: str) -> dict | None:
    try:
        info, balance = _yf_fetch(eq.ticker)
    except Exception:
        return None

    assets = first_value(balance, ["Total Assets", "TotalAssets"])
    liabilities = first_value(
        balance,
        ["Total Liabilities Net Minority Interest", "Total Liab", "Total Liabilities", "TotalLiabilitiesNetMinorityInterest"],
    )
    debt_to_asset = round(liabilities / assets * 100, 2) if assets and liabilities else None

    pe = info.get("trailingPE") or info.get("forwardPE")

    return {
        "sector": eq.sector,
        "ticker": eq.ticker,
        "company": eq.company,
        "market": eq.market,
        "fiscal_period": str(info.get("mostRecentQuarter", "")) or as_of,
        "revenue": info.get("totalRevenue"),
        "net_income": info.get("netIncomeToCommon"),
        "roe": as_pct(info.get("returnOnEquity")),
        "gross_margin": as_pct(info.get("grossMargins")),
        "debt_to_asset": debt_to_asset,
        "pe": as_round(pe),
        "pb": as_round(info.get("priceToBook")),
        "ev_ebitda": as_round(info.get("enterpriseToEbitda")),
        "ev_sales": as_round(info.get("enterpriseToRevenue")),
        "source_url": f"https://finance.yahoo.com/quote/{eq.ticker}",
        "source_date": as_of,
        "as_of": as_of,
    }


def main() -> None:
    config = load_config()
    logger = configure_logging("fetch_snapshot_metrics")
    as_of = str(config["as_of_date"])
    setup_yfinance_cache()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    existing = load_existing()
    equities = collect_equities(config)
    rows: list[dict] = []

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(build_row, eq, as_of): eq for eq in equities}
        for future in as_completed(futures):
            eq = futures[future]
            row = future.result()
            if row is None and existing is not None:
                previous = existing[existing["ticker"] == eq.ticker]
                if not previous.empty:
                    row = previous.iloc[0].to_dict()
                    row["source_date"] = as_of
                    row["as_of"] = as_of
            if row is not None:
                rows.append(row)

    write_validated(pd.DataFrame(rows), "fundamentals", OUT_PATH, logger=logger, na_rep="")
    archive_file(as_of, OUT_PATH)
    logger.info("Wrote %s", OUT_PATH)


if __name__ == "__main__":
    main()

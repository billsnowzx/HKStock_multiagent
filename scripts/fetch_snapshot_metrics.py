from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import yfinance as yf
import yaml


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "research_scope.yaml"
OUT_PATH = ROOT / "data" / "curated" / "fundamentals.csv"


@dataclass(frozen=True)
class Equity:
    sector: str
    ticker: str
    company: str
    market: str


def load_config() -> dict:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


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


def pct_or_none(value: float | None) -> float | None:
    if value is None:
        return None
    return round(value * 100, 2) if abs(value) <= 1 else round(value, 2)


def fmt_metric(info: dict) -> str:
    ebitda = info.get("enterpriseToEbitda")
    sales = info.get("enterpriseToRevenue")
    if ebitda:
        return f"EV/EBITDA {ebitda:.2f}x"
    if sales:
        return f"EV/Sales {sales:.2f}x"
    return ""


def build_row(eq: Equity, as_of: str) -> dict | None:
    try:
        ticker = yf.Ticker(eq.ticker)
        info = ticker.get_info()
        balance = ticker.balance_sheet
    except Exception:
        return None

    assets = first_value(balance, ["Total Assets", "TotalAssets"])
    liabilities = first_value(balance, ["Total Liabilities Net Minority Interest", "Total Liab", "Total Liabilities", "TotalLiabilitiesNetMinorityInterest"])
    debt_to_asset = round(liabilities / assets * 100, 2) if assets and liabilities else None

    return {
        "sector": eq.sector,
        "ticker": eq.ticker,
        "company": eq.company,
        "market": eq.market,
        "fiscal_period": str(info.get("mostRecentQuarter", "")) or as_of,
        "revenue": info.get("totalRevenue") if info.get("totalRevenue") is not None else "",
        "net_income": info.get("netIncomeToCommon") if info.get("netIncomeToCommon") is not None else "",
        "roe": pct_or_none(info.get("returnOnEquity")),
        "gross_margin": pct_or_none(info.get("grossMargins")),
        "debt_to_asset": debt_to_asset if debt_to_asset is not None else "",
        "pe": round(info["trailingPE"], 2) if info.get("trailingPE") else (round(info["forwardPE"], 2) if info.get("forwardPE") else ""),
        "ev_metric": fmt_metric(info),
        "pb": round(info["priceToBook"], 2) if info.get("priceToBook") else "",
        "source_url": f"https://finance.yahoo.com/quote/{eq.ticker}",
        "source_date": as_of,
        "as_of": as_of,
    }


def main() -> None:
    config = load_config()
    as_of = str(config["as_of_date"])
    cache_dir = ROOT / ".cache" / "yfinance"
    cache_dir.mkdir(parents=True, exist_ok=True)
    yf.set_tz_cache_location(str(cache_dir))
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

    pd.DataFrame(rows).to_csv(OUT_PATH, index=False, encoding="utf-8-sig")
    print(f"Wrote {OUT_PATH}")


if __name__ == "__main__":
    main()

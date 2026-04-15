from __future__ import annotations

import csv
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import pandas as pd
import yfinance as yf
import yaml


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "research_scope.yaml"


@dataclass(frozen=True)
class Instrument:
    ticker: str
    label: str
    group: str


def load_config(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def ensure_dirs() -> None:
    for directory in [
        ROOT / "data" / "raw",
        ROOT / "outputs" / "logs",
        ROOT / "outputs" / "tables",
    ]:
        directory.mkdir(parents=True, exist_ok=True)


def configure_logging() -> logging.Logger:
    ensure_dirs()
    logger = logging.getLogger("fetch_price_data")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    file_handler = logging.FileHandler(ROOT / "outputs" / "logs" / "fetch_price_data.log", encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)
    return logger


def collect_instruments(config: dict) -> list[Instrument]:
    instruments: list[Instrument] = []
    for item in config["macro"]["rates_fx"]:
        instruments.append(Instrument(item["ticker"], item["label"], "macro_rates_fx"))
    for item in config["macro"]["equity_indices"]:
        instruments.append(Instrument(item["ticker"], item["label"], "macro_equity_indices"))
    for sector in config["sectors"]:
        benchmark = sector["benchmark"]
        cross_check = sector["cross_check"]
        instruments.append(Instrument(benchmark["ticker"], benchmark["label"], f"{sector['key']}_benchmark"))
        instruments.append(Instrument(cross_check["ticker"], cross_check["label"], f"{sector['key']}_cross_check"))
        for stock in sector["core_stocks"]:
            instruments.append(Instrument(stock["ticker"], stock["name"], f"{sector['key']}_core"))
        for stock in sector["sample_stocks"]:
            instruments.append(Instrument(stock["ticker"], stock["name"], f"{sector['key']}_sample"))
    deduped: dict[str, Instrument] = {}
    for instrument in instruments:
        deduped[instrument.ticker] = instrument
    return list(deduped.values())


def load_existing_prices() -> pd.DataFrame | None:
    path = ROOT / "data" / "raw" / "prices_daily.csv"
    if not path.exists():
        return None
    frame = pd.read_csv(path, parse_dates=["Date"])
    if frame.empty:
        return None
    return frame.set_index("Date").sort_index()


def download_single(ticker: str, start_date: str, price_field: str) -> pd.DataFrame:
    history = yf.Ticker(ticker).history(start=start_date, auto_adjust=False, actions=False)
    if history.empty:
        return history
    field = price_field if price_field in history.columns else "Close"
    data = history[[field]].rename(columns={field: "close"})
    data.index = pd.to_datetime(data.index).tz_localize(None)
    return data


def download_latest(ticker: str, config: dict, logger: logging.Logger, start_date: str) -> tuple[str, pd.DataFrame]:
    fallback_map = config["data"].get("benchmark_fallbacks", {})
    candidates = [ticker] + fallback_map.get(ticker, [])
    for candidate in candidates:
        try:
            data = download_single(candidate, start_date=start_date, price_field=config["data"]["price_field"])
        except Exception as exc:
            logger.warning("Ticker %s failed with %s", candidate, exc)
            continue
        if not data.empty:
            if candidate != ticker:
                logger.warning("Ticker %s empty, replaced with fallback %s", ticker, candidate)
            return candidate, data
        logger.warning("Ticker %s returned empty data", candidate)
    return ticker, pd.DataFrame()


def validate_periods(series: pd.Series, periods: Iterable[str]) -> dict[str, bool]:
    lookback = {"1y": 252, "3y": 756}
    result: dict[str, bool] = {}
    clean = series.dropna()
    for period in periods:
        result[period] = len(clean) >= lookback[period]
    return result


def main() -> None:
    config = load_config(CONFIG_PATH)
    logger = configure_logging()

    cache_dir = ROOT / ".cache" / "yfinance"
    cache_dir.mkdir(parents=True, exist_ok=True)
    yf.set_tz_cache_location(str(cache_dir))

    instruments = collect_instruments(config)
    existing = load_existing_prices()
    frames: list[pd.DataFrame] = []
    metadata_rows: list[dict] = []
    validation_rows: list[dict] = []

    logger.info("Downloading %s unique tickers", len(instruments))

    last_date = existing.index.max() if existing is not None else None
    start_date = (last_date + pd.Timedelta(days=1)).strftime("%Y-%m-%d") if last_date is not None else config["data"]["start_date"]

    for instrument in instruments:
        actual_ticker, data = download_latest(instrument.ticker, config, logger, start_date=start_date)
        metadata_rows.append(
            {
                "requested_ticker": instrument.ticker,
                "actual_ticker": actual_ticker,
                "label": instrument.label,
                "group": instrument.group,
                "is_fallback": actual_ticker != instrument.ticker,
            }
        )

        if existing is not None and instrument.ticker in existing.columns:
            base = existing[[instrument.ticker]].rename(columns={instrument.ticker: "close"})
        else:
            base = pd.DataFrame(columns=["close"])

        if not data.empty:
            merged = pd.concat([base, data], axis=0)
            merged = merged[~merged.index.duplicated(keep="last")].sort_index()
        else:
            merged = base

        if merged.empty:
            logger.error("No data for %s", instrument.ticker)
            validation_rows.append(
                {
                    "ticker": instrument.ticker,
                    "label": instrument.label,
                    "actual_ticker": actual_ticker,
                    "has_data": False,
                    "1y": False,
                    "3y": False,
                }
            )
            continue

        renamed = merged.rename(columns={"close": instrument.ticker})
        frames.append(renamed)
        period_checks = validate_periods(renamed[instrument.ticker], config["data"]["periods"])
        validation_rows.append(
            {
                "ticker": instrument.ticker,
                "label": instrument.label,
                "actual_ticker": actual_ticker,
                "has_data": True,
                **period_checks,
            }
        )

    if not frames:
        raise RuntimeError("Price download failed for all tickers.")

    prices = pd.concat(frames, axis=1).sort_index()
    returns = prices.pct_change(fill_method=None)

    prices.to_csv(ROOT / "data" / "raw" / "prices_daily.csv", encoding="utf-8-sig")
    returns.to_csv(ROOT / "data" / "raw" / "returns_daily.csv", encoding="utf-8-sig")
    pd.DataFrame(metadata_rows).to_csv(ROOT / "data" / "raw" / "ticker_metadata.csv", index=False, encoding="utf-8-sig")
    validation_df = pd.DataFrame(validation_rows)
    validation_df.to_csv(ROOT / "outputs" / "tables" / "price_validation.csv", index=False, encoding="utf-8-sig")
    summary = {
        "rows": int(prices.shape[0]),
        "columns": int(prices.shape[1]),
        "min_date": prices.index.min().strftime("%Y-%m-%d"),
        "max_date": prices.index.max().strftime("%Y-%m-%d"),
        "missing_tickers": validation_df.loc[~validation_df["has_data"], "ticker"].tolist(),
    }
    (ROOT / "outputs" / "tables" / "price_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Saved price outputs through %s", summary["max_date"])


if __name__ == "__main__":
    main()

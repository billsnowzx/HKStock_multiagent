from __future__ import annotations

import json
import logging
from collections.abc import Iterable
from dataclasses import dataclass

import pandas as pd
from _providers import fetch_history
from _util import ROOT, archive_file, configure_logging, load_config, setup_yfinance_cache


@dataclass(frozen=True)
class Instrument:
    ticker: str
    label: str
    group: str


def ensure_dirs() -> None:
    for directory in [
        ROOT / "data" / "raw",
        ROOT / "outputs" / "tables",
    ]:
        directory.mkdir(parents=True, exist_ok=True)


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


def download_single(
    ticker: str, start_date: str, price_field: str, logger: logging.Logger
) -> tuple[pd.DataFrame, str | None, str | None]:
    history, provider = fetch_history(ticker, start_date, logger=logger)
    if history.empty:
        return history, None, provider
    field = price_field if price_field in history.columns else "Close"
    data = history[[field]].rename(columns={field: "close"})
    data.index = pd.to_datetime(data.index).tz_localize(None)
    return data, field, provider


def download_latest(
    ticker: str, config: dict, logger: logging.Logger, start_date: str
) -> tuple[str, pd.DataFrame, str | None, str | None]:
    fallback_map = config["data"].get("benchmark_fallbacks", {})
    requested_field = config["data"]["price_field"]
    candidates = [ticker] + fallback_map.get(ticker, [])
    for candidate in candidates:
        try:
            data, field_used, provider = download_single(
                candidate, start_date=start_date, price_field=requested_field, logger=logger
            )
        except Exception as exc:
            logger.warning("Ticker %s failed with %s", candidate, exc)
            continue
        if not data.empty:
            if candidate != ticker:
                logger.warning("Ticker %s empty, replaced with fallback %s", ticker, candidate)
            if field_used and field_used != requested_field:
                logger.warning(
                    "Ticker %s missing %s, falling back to %s", candidate, requested_field, field_used
                )
            return candidate, data, field_used, provider
        logger.warning("Ticker %s returned empty data", candidate)
    return ticker, pd.DataFrame(), None, None


def validate_periods(series: pd.Series, periods: Iterable[str], lookback: dict[str, int]) -> dict[str, bool]:
    result: dict[str, bool] = {}
    clean = series.dropna()
    for period in periods:
        result[period] = len(clean) >= lookback[period]
    return result


def main() -> None:
    ensure_dirs()
    config = load_config()
    logger = configure_logging("fetch_price_data")
    setup_yfinance_cache()

    instruments = collect_instruments(config)
    existing = load_existing_prices()
    frames: list[pd.DataFrame] = []
    metadata_rows: list[dict] = []
    validation_rows: list[dict] = []

    logger.info("Downloading %s unique tickers", len(instruments))

    default_start = config["data"]["start_date"]
    period_lookback = {"1y": config["trading_days"]["one_year"], "3y": config["trading_days"]["three_year"]}

    def per_ticker_start(ticker: str) -> str:
        if existing is None or ticker not in existing.columns:
            return default_start
        series = existing[ticker].dropna()
        if series.empty:
            return default_start
        return (series.index.max() + pd.Timedelta(days=1)).strftime("%Y-%m-%d")

    for instrument in instruments:
        ticker_start = per_ticker_start(instrument.ticker)
        actual_ticker, data, field_used, provider = download_latest(
            instrument.ticker, config, logger, start_date=ticker_start
        )
        metadata_rows.append(
            {
                "requested_ticker": instrument.ticker,
                "actual_ticker": actual_ticker,
                "label": instrument.label,
                "group": instrument.group,
                "is_fallback": actual_ticker != instrument.ticker,
                "price_field_used": field_used or "",
                "provider": provider or "",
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
        period_checks = validate_periods(renamed[instrument.ticker], config["data"]["periods"], period_lookback)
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

    prices_path = ROOT / "data" / "raw" / "prices_daily.csv"
    returns_path = ROOT / "data" / "raw" / "returns_daily.csv"
    metadata_path = ROOT / "data" / "raw" / "ticker_metadata.csv"
    validation_path = ROOT / "outputs" / "tables" / "price_validation.csv"
    summary_path = ROOT / "outputs" / "tables" / "price_summary.json"

    prices.to_csv(prices_path, encoding="utf-8-sig")
    returns.to_csv(returns_path, encoding="utf-8-sig")
    pd.DataFrame(metadata_rows).to_csv(metadata_path, index=False, encoding="utf-8-sig")
    validation_df = pd.DataFrame(validation_rows)
    validation_df.to_csv(validation_path, index=False, encoding="utf-8-sig")
    summary = {
        "rows": int(prices.shape[0]),
        "columns": int(prices.shape[1]),
        "min_date": prices.index.min().strftime("%Y-%m-%d"),
        "max_date": prices.index.max().strftime("%Y-%m-%d"),
        "missing_tickers": validation_df.loc[~validation_df["has_data"], "ticker"].tolist(),
    }
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    as_of = str(config["as_of_date"])
    for p in (prices_path, returns_path, metadata_path, validation_path, summary_path):
        archive_file(as_of, p)
    logger.info("Saved price outputs through %s", summary["max_date"])


if __name__ == "__main__":
    main()

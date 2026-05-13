"""Price-history providers with cross-source fallback.

Primary: yfinance.
Fallback (HK / A-share tickers only): AkShare.

Tickers handled by the AkShare fallback:
- ``\\d{4}\\.HK``      -> AkShare ``stock_hk_hist`` (symbol zero-padded to 5 chars)
- ``\\d{6}\\.SS|SZ``   -> AkShare ``stock_zh_a_hist`` (symbol = 6-digit code)
"""

from __future__ import annotations

import re
from typing import Literal

import akshare as ak
import pandas as pd
import yfinance as yf
from _util import retry_yf

HK_PATTERN = re.compile(r"^(\d{4})\.HK$")
A_SHARE_PATTERN = re.compile(r"^(\d{6})\.(SS|SZ)$")


Provider = Literal["yfinance", "akshare"]


@retry_yf
def _yf_history(ticker: str, start_date: str) -> pd.DataFrame:
    return yf.Ticker(ticker).history(start=start_date, auto_adjust=False, actions=False)


@retry_yf
def _ak_hk_history(code: str, start_date: str) -> pd.DataFrame:
    return ak.stock_hk_hist(
        symbol=code, period="daily", start_date=start_date.replace("-", ""), adjust="qfq"
    )


@retry_yf
def _ak_a_history(code: str, start_date: str) -> pd.DataFrame:
    return ak.stock_zh_a_hist(
        symbol=code, period="daily", start_date=start_date.replace("-", ""), adjust="qfq"
    )


def _normalize_ak(frame: pd.DataFrame) -> pd.DataFrame:
    """Convert AkShare's Chinese-headed daily frame into a yfinance-shaped frame."""
    if frame is None or frame.empty:
        return pd.DataFrame()
    rename = {"日期": "Date", "开盘": "Open", "收盘": "Close", "最高": "High", "最低": "Low", "成交量": "Volume"}
    out = frame.rename(columns=rename)
    out["Date"] = pd.to_datetime(out["Date"])
    out = out.set_index("Date").sort_index()
    # AkShare doesn't expose Adj Close; reuse Close so downstream code picks it.
    if "Close" in out.columns:
        out["Adj Close"] = out["Close"]
    return out


def fetch_history(ticker: str, start_date: str, logger=None) -> tuple[pd.DataFrame, Provider | None]:
    """Return (history_frame, provider_used). Empty frame + None if both sources fail."""
    try:
        frame = _yf_history(ticker, start_date)
        if frame is not None and not frame.empty:
            return frame, "yfinance"
    except Exception as exc:
        if logger is not None:
            logger.warning("yfinance failed for %s: %s", ticker, exc)

    hk = HK_PATTERN.match(ticker)
    a = A_SHARE_PATTERN.match(ticker)
    if not (hk or a):
        return pd.DataFrame(), None

    try:
        if hk:
            code = hk.group(1).zfill(5)
            raw = _ak_hk_history(code, start_date)
        else:
            code = a.group(1)
            raw = _ak_a_history(code, start_date)
        frame = _normalize_ak(raw)
        if not frame.empty:
            if logger is not None:
                logger.info("AkShare fallback used for %s", ticker)
            return frame, "akshare"
    except Exception as exc:
        if logger is not None:
            logger.warning("AkShare fallback failed for %s: %s", ticker, exc)

    return pd.DataFrame(), None

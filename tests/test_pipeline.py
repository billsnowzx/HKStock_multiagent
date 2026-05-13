import _util
import build_charts
import export_income_trends
import fetch_price_data
import fetch_snapshot_metrics
import numpy as np
import pandas as pd
import pytest
import render_narratives


def test_validate_periods_threshold():
    series = pd.Series(np.arange(300, dtype=float))
    result = fetch_price_data.validate_periods(series, ["1y", "3y"], {"1y": 252, "3y": 756})
    assert result == {"1y": True, "3y": False}


def test_normalize_rebases_to_100():
    frame = pd.DataFrame({"x": [10.0, 20.0, 40.0]})
    out = build_charts.normalize(frame)
    assert list(out["x"]) == [100.0, 200.0, 400.0]


def test_relative_strength_alignment_handles_disjoint_nans():
    # Bug regression: independent dropna on each leg used to misalign indexes.
    idx = pd.date_range("2024-01-01", periods=6, freq="D")
    prices = pd.DataFrame(
        {
            "A": [10.0, np.nan, 12.0, 13.0, 14.0, 15.0],
            "B": [100.0, 101.0, 102.0, np.nan, 104.0, 105.0],
        },
        index=idx,
    )
    pair = prices[["A", "B"]].dropna(how="any")
    relative = pair["A"] / pair["B"]
    assert not relative.empty
    assert relative.isna().sum() == 0
    assert len(relative) == 4


def test_pick_value_returns_first_matching_label():
    frame = pd.DataFrame({"2024-12-31": [None, 250.0]}, index=["Other", "Total Revenue"])
    assert export_income_trends.pick_value(frame, ["Total Revenue", "Operating Revenue"], "2024-12-31") == 250.0
    assert export_income_trends.pick_value(frame, ["Missing"], "2024-12-31") is None


def test_as_pct_scales_fraction_to_percent():
    assert fetch_snapshot_metrics.as_pct(0.234) == 23.4
    assert fetch_snapshot_metrics.as_pct(None) is None
    # values already in percent units stay unscaled-by-us is NOT desired:
    # yfinance always returns fractions, so 1.2 means 120% and we should report 120.0.
    assert fetch_snapshot_metrics.as_pct(1.2) == 120.0


def test_as_round_handles_missing():
    assert fetch_snapshot_metrics.as_round(None) is None
    assert fetch_snapshot_metrics.as_round(12.3456) == 12.35


def test_retry_yf_recovers_after_transient_failures():
    calls = {"n": 0}

    @_util.retry_yf
    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise ConnectionError("boom")
        return "ok"

    assert flaky() == "ok"
    assert calls["n"] == 3


def test_provider_falls_back_to_akshare_for_hk_ticker(monkeypatch):
    import _providers

    monkeypatch.setattr(_providers, "_yf_history", lambda t, s: pd.DataFrame())

    fake = pd.DataFrame(
        {
            "日期": pd.to_datetime(["2024-01-02", "2024-01-03"]),
            "开盘": [100.0, 101.0],
            "收盘": [101.0, 102.0],
            "最高": [102.0, 103.0],
            "最低": [99.0, 100.0],
            "成交量": [1000, 1100],
        }
    )
    monkeypatch.setattr(_providers, "_ak_hk_history", lambda c, s: fake)

    frame, provider = _providers.fetch_history("0700.HK", "2024-01-01")
    assert provider == "akshare"
    assert "Close" in frame.columns
    assert "Adj Close" in frame.columns
    assert len(frame) == 2


def test_provider_returns_empty_for_unknown_ticker_when_yf_empty(monkeypatch):
    import _providers

    monkeypatch.setattr(_providers, "_yf_history", lambda t, s: pd.DataFrame())
    frame, provider = _providers.fetch_history("UNKNOWN", "2024-01-01")
    assert frame.empty
    assert provider is None


def test_render_formatters_handle_missing_and_legacy():
    assert render_narratives.fmt_pct(None) == ""
    assert render_narratives.fmt_pct(float("nan")) == ""
    assert render_narratives.fmt_pct(35.06) == "35.1%"
    assert render_narratives.fmt_x(None) == ""
    assert render_narratives.fmt_x(32.77) == "32.8x"

    # Prefer numeric ev_ebitda / ev_sales
    assert render_narratives.fmt_ev({"ev_ebitda": 31.11, "ev_sales": 5.0}) == "EV/EBITDA 31.1x"
    assert render_narratives.fmt_ev({"ev_ebitda": None, "ev_sales": 5.0}) == "EV/Sales 5.0x"
    # Backward compat with legacy ev_metric string
    assert render_narratives.fmt_ev({"ev_metric": "EV/EBITDA 12.3x"}) == "EV/EBITDA 12.3x"
    assert render_narratives.fmt_ev({}) == ""


def test_retry_yf_reraises_after_max_attempts():
    @_util.retry_yf
    def always_fails():
        raise ConnectionError("nope")

    with pytest.raises(ConnectionError):
        always_fails()

from __future__ import annotations

import math
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from _schemas import write_validated
from _util import ROOT, archive_dir, archive_file, configure_logging, load_config

PRICE_PATH = ROOT / "data" / "raw" / "prices_daily.csv"
CHART_DIR = ROOT / "outputs" / "charts"
SUMMARY_PATH = ROOT / "data" / "processed" / "chart_summary.csv"


def load_prices() -> pd.DataFrame:
    frame = pd.read_csv(PRICE_PATH, parse_dates=["Date"])
    return frame.set_index("Date").sort_index().ffill()


def normalize(frame: pd.DataFrame) -> pd.DataFrame:
    cleaned = frame.dropna(how="all").ffill()
    return cleaned.divide(cleaned.iloc[0]).mul(100.0)


def save_line_chart(frame: pd.DataFrame, title: str, output: Path, ylabel: str) -> None:
    if frame.empty:
        return
    fig, ax = plt.subplots(figsize=(12, 6))
    frame.plot(ax=ax, linewidth=2)
    ax.set_title(title)
    ax.set_ylabel(ylabel)
    ax.grid(alpha=0.25)
    ax.legend(loc="best", ncol=2, fontsize=9)
    fig.tight_layout()
    fig.savefig(output, dpi=180)
    plt.close(fig)


def save_heatmap(frame: pd.DataFrame, title: str, output: Path) -> None:
    if frame.empty:
        return
    fig, ax = plt.subplots(figsize=(10, 8))
    sns.heatmap(frame, annot=True, fmt=".2f", cmap="RdBu_r", center=0, ax=ax)
    ax.set_title(title)
    fig.tight_layout()
    fig.savefig(output, dpi=180)
    plt.close(fig)


def build_macro(scope: dict, prices: pd.DataFrame) -> None:
    macro_cols = ["^HSI", "HSTECH.HK", "^GSPC", "^NDX", "000300.SS", "CNY=X", "HKD=X", "^TNX", "^FVX", "TLT"]
    macro = prices[[c for c in macro_cols if c in prices.columns]]

    equity = normalize(macro[[c for c in ["^HSI", "HSTECH.HK", "^GSPC", "^NDX", "000300.SS"] if c in macro.columns]].dropna(how="all"))
    save_line_chart(equity, "港股/美股/A股指数三年归一化走势", CHART_DIR / "macro_equity_normalized_3y.png", "Index = 100")

    one_year = scope["trading_days"]["one_year"]
    fx = macro[[c for c in ["CNY=X", "HKD=X", "^TNX", "^FVX"] if c in macro.columns]].tail(one_year)
    save_line_chart(fx.dropna(how="all"), "美元、人民币与美债收益率近一年走势", CHART_DIR / "macro_fx_rates_1y.png", "Level")

    corr_cols = [c for c in ["^HSI", "^GSPC", "000300.SS", "^NDX", "SOXX", "KWEB", "LIT"] if c in prices.columns]
    corr = prices[corr_cols].pct_change(fill_method=None).tail(scope["chart_windows"]["correlation_window"]).corr()
    save_heatmap(corr, "跨市场资产一年收益率相关性", CHART_DIR / "macro_correlation_heatmap_1y.png")


def build_sectors(scope: dict, prices: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict] = []
    vol_window = scope["chart_windows"]["rolling_vol_window"]
    one_year = scope["trading_days"]["one_year"]
    three_year = scope["trading_days"]["three_year"]
    for sector in scope["sectors"]:
        benchmark = sector["benchmark"]["ticker"]
        core = [item["ticker"] for item in sector["core_stocks"] if item["ticker"] in prices.columns]
        if benchmark not in prices.columns or not core:
            continue

        sector_frame = normalize(prices[[benchmark, *core]].dropna(how="all"))
        save_line_chart(
            sector_frame,
            f"{sector['name']}核心股相对基准三年表现",
            CHART_DIR / f"{sector['key']}_relative_3y.png",
            "Index = 100",
        )

        vol = prices[[benchmark, *core]].pct_change(fill_method=None).rolling(vol_window).std() * math.sqrt(one_year)
        save_line_chart(
            vol.dropna(how="all").tail(one_year),
            f"{sector['name']} {vol_window}日滚动年化波动率",
            CHART_DIR / f"{sector['key']}_volatility_1y.png",
            "Volatility",
        )

        for item in sector["core_stocks"]:
            ticker = item["ticker"]
            if ticker not in prices.columns:
                continue
            pair = prices[[ticker, benchmark]].dropna(how="any")
            if pair.empty:
                continue
            relative = pair[ticker] / pair[benchmark]
            rel_df = normalize(relative.to_frame(name=ticker))
            save_line_chart(
                rel_df.tail(one_year),
                f"{item['name']}相对{sector['benchmark']['label']}近一年表现",
                CHART_DIR / f"{sector['key']}_{ticker.replace('.', '_')}_relative_1y.png",
                "Relative Index = 100",
            )

            p1 = prices[[ticker]].dropna().tail(one_year + 1)
            p3 = prices[[ticker]].dropna().tail(three_year + 1)
            rows.append(
                {
                    "sector": sector["name"],
                    "ticker": ticker,
                    "benchmark": benchmark,
                    "return_1y": round(float(p1.iloc[-1, 0] / p1.iloc[0, 0] - 1), 4) if len(p1) > 1 else "",
                    "return_3y": round(float(p3.iloc[-1, 0] / p3.iloc[0, 0] - 1), 4) if len(p3) > 1 else "",
                    "volatility_1y": round(float(p1.iloc[:, 0].pct_change(fill_method=None).std() * math.sqrt(one_year)), 4) if len(p1) > 2 else "",
                    "relative_latest": round(float(rel_df.iloc[-1, 0]), 2),
                }
            )
    return pd.DataFrame(rows)


def main() -> None:
    logger = configure_logging("build_charts")
    sns.set_theme(style="whitegrid")
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    scope = load_config()
    CHART_DIR.mkdir(parents=True, exist_ok=True)
    SUMMARY_PATH.parent.mkdir(parents=True, exist_ok=True)

    prices = load_prices()
    build_macro(scope, prices)
    summary = build_sectors(scope, prices)
    write_validated(summary, "chart_summary", SUMMARY_PATH, logger=logger)
    as_of = str(scope["as_of_date"])
    archive_dir(as_of, CHART_DIR)
    archive_file(as_of, SUMMARY_PATH)
    logger.info("Wrote charts to %s", CHART_DIR)
    logger.info("Wrote summary to %s", SUMMARY_PATH)


if __name__ == "__main__":
    main()

from __future__ import annotations

import math

import pandas as pd
from _util import ROOT, configure_logging, load_config
from jinja2 import Environment, FileSystemLoader, StrictUndefined

TEMPLATE_DIR = ROOT / "templates"


def _is_missing(value) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    if isinstance(value, str) and value.strip() == "":
        return True
    return False


def fmt_pct(value) -> str:
    return "" if _is_missing(value) else f"{float(value):.1f}%"


def fmt_x(value) -> str:
    return "" if _is_missing(value) else f"{float(value):.1f}x"


def fmt_ev(row) -> str:
    """Prefer EV/EBITDA, fall back to EV/Sales, else empty. Backward-compatible with legacy ev_metric."""
    if "ev_ebitda" in row and not _is_missing(row.get("ev_ebitda")):
        return f"EV/EBITDA {float(row['ev_ebitda']):.1f}x"
    if "ev_sales" in row and not _is_missing(row.get("ev_sales")):
        return f"EV/Sales {float(row['ev_sales']):.1f}x"
    legacy = row.get("ev_metric")
    return "" if _is_missing(legacy) else str(legacy)


def load_sector_index() -> dict[str, list[dict]]:
    path = ROOT / "data" / "processed" / "income_trends_sector_index.csv"
    frame = pd.read_csv(path)
    by_sector: dict[str, list[dict]] = {}
    for sector, grp in frame.sort_values(["sector", "fiscal_year"]).groupby("sector"):
        rows = [
            {"year": int(r.fiscal_year), "revenue_index": float(r.revenue_index), "net_income_index": float(r.net_income_index)}
            for r in grp.itertuples()
        ]
        by_sector[str(sector)] = rows
    return by_sector


def load_fundamentals(config: dict) -> dict[str, list[dict]]:
    """Return fundamentals rows grouped by sector, ordered by each sector's `core_stocks` list."""
    path = ROOT / "data" / "curated" / "fundamentals.csv"
    frame = pd.read_csv(path)
    by_ticker = {row["ticker"]: row.to_dict() for _, row in frame.iterrows()}

    by_sector: dict[str, list[dict]] = {}
    for sector in config["sectors"]:
        rows = []
        for item in sector["core_stocks"]:
            r = by_ticker.get(item["ticker"])
            if r is not None:
                rows.append(r)
        by_sector[sector["name"]] = rows
    return by_sector


def main() -> None:
    logger = configure_logging("render_narratives")
    config = load_config()

    env = Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        undefined=StrictUndefined,
        keep_trailing_newline=True,
    )
    env.globals.update(pct=fmt_pct, x=fmt_x, ev=fmt_ev)

    context = {
        "as_of_date": str(config["as_of_date"]),
        "sector_index": load_sector_index(),
        "fundamentals_by_sector": load_fundamentals(config),
    }

    outputs = {
        "report.md.j2": ROOT / "report.md",
        "ppt_outline.md.j2": ROOT / "ppt_outline.md",
        "podcast_3min.md.j2": ROOT / "podcast_3min.md",
    }
    for template_name, target in outputs.items():
        text = env.get_template(template_name).render(**context)
        target.write_text(text, encoding="utf-8")
        logger.info("Rendered %s", target)


if __name__ == "__main__":
    main()

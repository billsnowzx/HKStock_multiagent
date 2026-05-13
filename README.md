# HK Stock Multiagent

This repository contains a Chinese research package for a Hong Kong-focused small and mid-cap financial / quant team.

## Project Brief

- [Original task and implementation plan](docs/original_task_and_plan.md)
- [Latest release bundle](deliveries/2026-04-15_2206/RELEASE.md)

## Deliverables

- `report.md` - macro, sector, and stock research report
- `ppt_outline.md` - slide-by-slide presentation outline
- `podcast_3min.md` - 3-minute spoken summary

## Data and Artifacts

- `config/research_scope.yaml` - single source of truth for tickers, sectors, and output paths
- `data/curated/fundamentals.csv` - audited snapshot metrics (numeric columns: `revenue`, `net_income`, `roe`, `gross_margin`, `debt_to_asset`, `pe`, `pb`, `ev_ebitda`, `ev_sales`; ROE / gross margin are percentages)
- `data/curated/references.csv` - source list and citations
- `data/processed/income_trends_sector_index.csv` - sector trend index
- `data/processed/chart_summary.csv` - return / volatility / relative performance summary
- `outputs/charts/` - generated charts

## Scripts

- `scripts/fetch_price_data.py` - downloads market data with fallback handling
- `scripts/fetch_snapshot_metrics.py` - builds fundamentals snapshot
- `scripts/export_income_trends.py` - exports sector revenue / profit trend tables
- `scripts/build_charts.py` - renders charts and chart summary tables

## Reproduce

```bash
pip install -r requirements.txt
python scripts/refresh_all.py
```

Or run steps individually:

```bash
python scripts/fetch_price_data.py
python scripts/fetch_snapshot_metrics.py
python scripts/export_income_trends.py
python scripts/build_charts.py
python scripts/render_narratives.py
```

Narratives (`report.md`, `ppt_outline.md`, `podcast_3min.md`) are generated from `templates/*.j2` against the curated CSVs — edit the templates, not the rendered files.

## Branch

- Default branch: `main`

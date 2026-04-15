# Release: 2026-04-15_2206

This folder is the dated release bundle for the refreshed HK stock research package generated on 2026-04-15.

## Highlights

- Macro view updated for the latest available market data and policy context.
- Sector ranking remains `AI semis > China internet AI > new energy storage`.
- Core stock set remains cross-market and alpha-oriented:
  - `NVDA`, `TSM`, `0981.HK`
  - `0700.HK`, `9988.HK`, `META`
  - `300750.SZ`, `1211.HK`, `TSLA`
- The bundle includes refreshed price data, chart outputs, snapshot fundamentals, and the written deliverables.

## Contents

- `report.md` - full macro, sector, and stock report
- `ppt_outline.md` - slide outline with chart placement
- `podcast_3min.md` - 3-minute spoken summary
- `refresh_summary.md` - one-page refresh summary
- `data/` - raw, curated, and processed CSV outputs
- `output/charts/` - rendered charts for the report
- `scripts/` - the reproducible data and chart pipeline
- `config/research_scope.yaml` - single source of truth for the run

## Data Snapshot

- Latest price date: 2026-04-15
- Fundamentals snapshot date: 2026-04-15
- Price universe: 36 unique tickers

## Notes

- `CNH=X` remains unavailable from Yahoo Finance.
- `^TNX` and `^FVX` are sparse in Yahoo Finance and are retained with fallback handling.
- This release is intended as a self-contained archive for sharing or internal review.

## Main Entry

- Start with [`refresh_summary.md`](refresh_summary.md) for a quick read.
- Open [`report.md`](report.md) for the full research pack.

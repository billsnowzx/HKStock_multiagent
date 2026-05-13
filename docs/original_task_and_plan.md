# Original Task and Execution Plan

## Original Task

Build a research package for a Hong Kong small and mid-cap financial / quant team with three outputs:

- A Markdown research report covering macro, sector, and stock views
- A PPT framework with slide-by-slide content and chart placement
- A 3-minute podcast / spoken-summary version

The requested research scope was:

- Macro: explain the 2025–2026 backdrop for global rates, USD, RMB, Hong Kong stocks, US stocks, and A shares
- Sector: select 2–3 high-alpha sectors and analyze business model, moat, 3-year revenue and profit trend, and valuation
- Stock: for each sector, pick 2–3 core stocks and analyze financial metrics, relative performance, valuation, and key risks

The tooling requirements were:

- Use web search for current filings, broker research, and macro policy sources
- Use Python to download price data and generate return, volatility, and correlation charts
- Produce the written report, PPT outline, and spoken summary

## Decisions Locked In

- Language: Simplified Chinese
- Style: alpha-first, not neutral commentary
- Stock universe: cross-market leaders across Hong Kong, US, and A-share listings
- Sector method: leader-sample aggregation rather than official industry statistics
- Source hierarchy: official/company/exchange/central bank first, then IMF/BIS/FRED, then broker research as support only

## Final Research Scope

The final package was structured around three sectors:

1. `AI算力/半导体`
2. `中国互联网平台与AI应用`
3. `新能源车与储能`

The representative stocks were:

- AI: `NVDA`, `TSM`, `0981.HK`
- Internet: `0700.HK`, `9988.HK`, `META`
- New energy: `300750.SZ`, `1211.HK`, `TSLA`

## Execution Plan

### 1. Ground the environment

- Inspect the workspace structure and determine whether the repository was already scaffolded
- Confirm available Python libraries for downloading data and rendering charts
- Identify whether the data pipeline would need to be built from scratch

### 2. Lock intent and scope

- Confirm the stock universe and sector selection style
- Decide whether the report should be neutral or alpha-oriented
- Choose the industry aggregation method for the 3-year trend analysis

### 3. Build the reusable pipeline

- Create a single YAML configuration file for tickers, benchmarks, output paths, and chart windows
- Implement a price download script with fallback handling
- Implement a chart-building script for cumulative returns, rolling volatility, and return correlation
- Implement a financial snapshot script for `ROE`, `gross margin`, `debt_to_asset`, `PE`, `EV metric`, and `PB`
- Export the industry trend tables

### 4. Research and curate sources

- Pull current macro policy and market context from official sources
- Pull the latest company filings and earnings releases for core stocks
- Record all references in an auditable CSV

### 5. Generate final deliverables

- Write the Markdown report with narrative, tables, and chart references
- Write the PPT outline with page-by-page content and chart placement
- Write the 3-minute spoken summary

## Output Structure

- `report.md`: main research report
- `ppt_outline.md`: presentation structure
- `podcast_3min.md`: spoken summary
- `config/research_scope.yaml`: single source of truth for the pipeline
- `scripts/*.py`: data collection and chart generation
- `data/curated/*.csv`: audited metrics and references
- `data/processed/*.csv`: derived trend tables and chart summaries
- `outputs/charts/*.png`: rendered charts

## Validation

- The price download step was run successfully with network access
- The snapshot metrics and industry trend exports were generated
- The chart pipeline completed and produced all expected PNG files
- The package was committed and pushed to GitHub on the `main` branch

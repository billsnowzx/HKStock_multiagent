# Improvement Roadmap

Audience: this file is written for an AI coding agent (Codex / Claude Code) executing one task at a time. Each task is **self-contained** — it states the files to change, the acceptance criteria, and the verification step. Do tasks in order within a phase; phases may be parallelized only where noted.

Repo entry points (do not assume — re-read on each task):
- Config: `config/research_scope.yaml`
- Scripts: `scripts/fetch_price_data.py`, `scripts/fetch_snapshot_metrics.py`, `scripts/export_income_trends.py`, `scripts/build_charts.py`, `scripts/render_narratives.py`, `scripts/refresh_all.py`
- Shared utilities: `scripts/_util.py`, `scripts/_schemas.py`, `scripts/_providers.py`
- Templates: `templates/*.j2`
- Outputs: `data/raw/`, `data/curated/`, `data/processed/`, `outputs/charts/`, `outputs/logs/`, `outputs/tables/`, `outputs/archive/<as_of>/`
- Narratives: `report.md`, `ppt_outline.md`, `podcast_3min.md` (generated — edit templates, not these)
- Snapshots: `deliveries/<date>/`

Conventions:
- All paths are relative to repo root.
- Never silently change a CSV schema — if a column type changes, update `README.md` in the same PR.
- Do not commit `.cache/`, `__pycache__/`, or large binary refreshes.

Status legend: ✅ done · 🔶 deferred (needs user confirmation) · ⬜ open

---

## Phase 0 — Safety net ✅

### T0.1 ✅ Dependency manifest
Created [requirements.txt](../requirements.txt) with pinned runtime + dev deps. README updated with `pip install -r requirements.txt`.

### T0.2 ✅ `.gitignore`
[.gitignore](../.gitignore) covers `.cache/`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, `.venv/`, `*.egg-info/`, OS noise.

### T0.3 ✅ Test harness
[tests/](../tests/) created with `conftest.py` adding `scripts/` to `sys.path`. `pytest -q` passes.

---

## Phase 1 — Correctness bugs ✅

### T1.1 ✅ `income_trends_sector_index.csv` methodology fix
[scripts/export_income_trends.py](../scripts/export_income_trends.py) reads paths from YAML and rewrote the sector aggregation as **median of per-company local-currency indices** (base year = 100), matching the methodology in `report.md`. The prior code summed revenues across CNY/USD/TWD as if same currency. Stale `_agg.csv` deleted.

### T1.2 ✅ Relative-strength alignment
[scripts/build_charts.py:102](../scripts/build_charts.py) — independent `dropna()` on each leg replaced with a joined `pair.dropna(how="any")` so divisions align on dates.

### T1.3 ✅ Price-field logging
[scripts/fetch_price_data.py](../scripts/fetch_price_data.py) — `download_single` returns the actual field used; `Adj Close` → `Close` fallback logs WARNING and writes `price_field_used` into `ticker_metadata.csv`.

### T1.4 ✅ Per-ticker incremental fetch
Same file — `per_ticker_start()` computes incremental start per ticker from its own last non-NaN date.

### T1.5 ✅ Numeric fundamentals schema
[scripts/fetch_snapshot_metrics.py](../scripts/fetch_snapshot_metrics.py) — `pct_or_none` heuristic replaced with explicit `as_pct`; `ev_metric` string column split into numeric `ev_ebitda` + `ev_sales`; NaN instead of `""` for missing numerics. README updated.

### T1.6 ✅ Unit tests
[tests/test_pipeline.py](../tests/test_pipeline.py) — covers `validate_periods`, `normalize`, relative-strength alignment regression, `pick_value`, `as_pct`, `as_round`.

---

## Phase 2 — Repo hygiene ✅

### T2.1 ✅ Dedupe `output/` vs `outputs/`
`output/charts/` moved to `outputs/charts/`. All references updated. `output/` directory removed.

### T2.2 ✅ Slim `deliveries/<date>/`
`deliveries/2026-04-15_2206/` mirrors of `config/`, `data/`, `scripts/`, `output/`, `outputs/` removed. Charts moved into a flat `deliveries/2026-04-15_2206/charts/`. Size 4.1M → 3.0M. (Git tagging of releases left to the user.)

### T2.3 ✅ Shared utils + centralized logging
[scripts/_util.py](../scripts/_util.py) holds `ROOT`, `load_config`, `configure_logging`, `setup_yfinance_cache`. All scripts import from it; `print()` replaced with logger calls. Each script writes to `outputs/logs/<script_stem>.log`.

---

## Phase 3 — Robustness ✅

### T3.1 ✅ Retries with backoff
`retry_yf` decorator in `_util.py` (4 attempts, exponential 1–20s, retries on `ConnectionError`/`TimeoutError`/`ValueError`/`OSError`). Wrapped yfinance calls in all three fetch scripts.

### T3.2 ✅ Date-stamped archive
`archive_file` / `archive_dir` in `_util.py` mirror every produced artifact under `outputs/archive/<as_of>/<original_path>`. Flat paths remain the "latest" view so narratives don't need to change.

### T3.3 ✅ Schema validation
[scripts/_schemas.py](../scripts/_schemas.py) defines `Schema` + `write_validated()`. Schemas declared for `fundamentals`, `income_trends_detail`, `income_trends_sector_index`, `chart_summary`. On failure: writes `<path>.rejected.csv`, logs ERROR, raises.

### T3.4 ✅ Trading-day constants
`config/research_scope.yaml` gained `trading_days: {one_year: 252, three_year: 756}`. Hardcoded 252/756 replaced with config reads. `validate_periods` now takes the lookback dict as a parameter.

---

## Phase 4 — Provider redundancy ✅ (AkShare only)

### T4.1 ✅ AkShare fallback
[scripts/_providers.py](../scripts/_providers.py) — `fetch_history(ticker, start_date)` tries yfinance first; for `\d{4}\.HK` or `\d{6}\.(SS|SZ)` it falls back to AkShare and normalizes the Chinese-headed frame to yfinance shape. `ticker_metadata.csv` gained a `provider` column. Tests monkeypatch the underlying provider calls to verify the fallback path.

Tushare was **not** added (would require a user-supplied token). Track as a follow-up if needed.

---

## Phase 5 — Narrative generation ✅

### T5.1 ✅ Jinja2 templates
- [templates/report.md.j2](../templates/report.md.j2): editorial prose preserved verbatim; income-index tables and per-sector fundamentals tables templated from CSVs.
- [templates/ppt_outline.md.j2](../templates/ppt_outline.md.j2): structural outline preserved; only the per-sector income-index inline values are templated.
- [templates/podcast_3min.md.j2](../templates/podcast_3min.md.j2): fully static prose (no CSV-derived numbers).
- [scripts/render_narratives.py](../scripts/render_narratives.py): loads config + CSVs, renders all three. `fmt_ev` formatter supports both new (`ev_ebitda`/`ev_sales`) and legacy (`ev_metric`) schema so it works pre- and post-fundamentals-refresh.

**Caveat**: the on-disk `fundamentals.csv` predates T1.5, so rendering today shows `1.0%` for NVDA ROE. Running `python scripts/fetch_snapshot_metrics.py` refreshes to the new schema and the renderer then produces correct percentages.

### T5.2 ✅ One-shot refresh
[scripts/refresh_all.py](../scripts/refresh_all.py) runs the five scripts sequentially, stops on first non-zero exit. README's Reproduce section points users to it.

---

## Phase 6 — CI ✅

### T6.1 ✅ Lint + test CI
[.github/workflows/ci.yml](../.github/workflows/ci.yml) — push to main + all PRs. Steps: checkout → Python 3.11 with pip cache → install requirements → `ruff check scripts tests` → `pytest -q`. [pyproject.toml](../pyproject.toml) holds ruff config (line-length 120, py311, `E/F/W/I/B/UP`, ignore `E501`).

### T6.2 ✅ Weekly scheduled refresh
[.github/workflows/refresh.yml](../.github/workflows/refresh.yml) — cron `0 22 * * 0` (Sunday 22:00 UTC = Monday 06:00 HKT) + manual `workflow_dispatch`. Runs `scripts/refresh_all.py`, opens a PR with the diff via `peter-evans/create-pull-request@v6`. Permissions scoped to `contents: write` + `pull-requests: write`.

**Operator note**: enable Actions in the repo settings. The first scheduled run may take several minutes (yfinance + AkShare cold start, full ticker universe). If runs flake on network, switch the schedule to less frequent or add a retry wrapper around the refresh step.

---

## Phase 7 — Structural rewrite 🔶 (gated)

### T7.1 🔶 True multi-agent orchestration
The repo name advertises "multiagent" but the code is sequential scripts. Possible designs:
- One agent per sector (parallel research, then a coordinator merges).
- Specialized agents per stage (macro → sector → stock-picker → editor) with handoff messages.
- LLM-backed editor that drafts narrative deltas instead of templated rendering.

**Do not start without explicit user go-ahead and a separate design doc.** Scope it as a new ADR covering:
- agent boundaries and message schema
- shared state / artifact handoff (filesystem? sqlite? in-memory queue?)
- retry / observability semantics
- backwards compatibility with the existing CSV/chart contracts

---

## Next steps (open / suggested)

These are **not yet planned** — they came up during execution and are worth queueing. Pick the ones that matter; ignore the rest.

### N1 ⬜ Run a full refresh to validate the post-fix pipeline end-to-end
Until this happens, `fundamentals.csv` is still in the pre-T1.5 schema and `report.md` renders with wrong-scale percentages. One-time: `python scripts/refresh_all.py`, inspect outputs, commit the refreshed CSVs + narratives.

### N2 ⬜ Currency-aware income trend reporting
The new sector-index methodology (T1.1) drops the FX problem but loses absolute scale. If absolute revenue/profit growth in a normalized currency (USD) is desired, add an FX-conversion step using `CNY=X`, `HKD=X`, `TWD=X` daily rates from prices_daily and reproduce the abs-USD aggregated frame as an additional artifact. Keep the index frame as the report's source of truth.

### N3 ⬜ Schema for `prices_daily.csv`
[scripts/_schemas.py](../scripts/_schemas.py) currently skips `prices_daily` because columns are dynamic. Worth adding a structural validator (e.g. "all ticker columns must have ≥ N non-NaN rows, Date index monotonic") to catch silent yfinance regressions.

### N4 ⬜ Add Tushare provider
Phase 4 stopped at AkShare. Tushare gives better A-share fundamentals + reliable HK delisting handling but needs `TUSHARE_TOKEN` in env. If pursued: thread the token through `scripts/_providers.py`, document the secret in `requirements.txt`/README, and add a CI skip when the token is absent.

### N5 ⬜ Snapshot diff in PRs
When the weekly refresh PR opens, surface a one-paragraph "what changed" summary (largest price moves, fundamentals revisions). Implementable as an additional step in `refresh.yml` that diffs `chart_summary.csv` and `fundamentals.csv` against `main` and posts a comment.

### N6 ⬜ Type-check the scripts
`mypy` or `pyright` would catch the kind of return-tuple-arity drift that hit `download_single` during Phase 4. Pin in `requirements.txt`, add a `ruff` companion step in CI.

### N7 ⬜ Cache yfinance responses across runs
yfinance calls dominate refresh time and rate-limit risk. A simple `requests_cache` layer (1-day TTL for `Ticker.history`, 6-hour for `get_info`) keyed off the cache dir already created would cut weekly-refresh duration and let CI smoke runs hit a real-shaped response without burning the network.

### N8 ⬜ Render `ppt_outline.md` to actual `.pptx`
The current outline is markdown only. A small `python-pptx` step in `render_narratives.py` (or a separate script) could produce a slide deck against a template, inserting chart PNGs as images. Useful if the deliverable audience expects slides rather than markdown.

### N9 ⬜ Property tests on the index methodology
[tests/test_pipeline.py](../tests/test_pipeline.py) covers formatters and alignment. The sector-index calculation (per-company local-currency index → median across companies) deserves a hypothesis-style test: random per-company series with random missing years, assert that the output index is monotonic-on-monotonic input, base year is always 100, and currency-of-input doesn't matter.

### N11 ⬜ Filter sparse-coverage fiscal years from sector index
Surfaced by the N1 refresh: AI sector now shows a `2026` row with `revenue_index=800.5, net_income_index=2748.8`. NVDA's FY26 ended in January 2026 while every other AI sample company hasn't reported FY26 yet — so the median over a single company is just that company. Two acceptable fixes:
- (a) In [scripts/export_income_trends.py](../scripts/export_income_trends.py), require at least `min_companies` (e.g. 3) reporting a given `fiscal_year` before emitting the row.
- (b) Keep the row but annotate `company_count` per `(sector, fiscal_year)` so the report can suppress/footnote it.
Either way, update [scripts/_schemas.py](../scripts/_schemas.py) and `report.md.j2` to consume the new shape.

### N12 ⬜ Replace `CNH=X` with a reliable offshore-CNY source
`CNH=X` returned empty from yfinance in the N1 refresh; it's been dropped from config as a temporary fix. Either restore via AkShare FX endpoint (`ak.currency_history_fx_spot_quote` or similar), or pick a different yfinance symbol that actually returns data. The macro FX chart loses the onshore/offshore CNY split until this lands.

### N10 ⬜ Decommission `deliveries/<date>/`
Now that everything lives in `outputs/archive/<as_of>/` and git history, the `deliveries/` folder is a manual snapshot ritual. Either automate it (`refresh.yml` writes a tagged release) or delete it entirely.

---

## Execution notes for the agent

- **One task per PR/commit.** Each `T*.*` and `N*` is sized to land independently.
- **Verify before claiming done.** Each task should state a Acceptance line — run it, paste the output in the PR body.
- **Never edit narratives by hand.** All `.md` deliverables come from templates; edit `templates/*.j2`.
- **Ask, don't guess, on:** Phase 7 (architectural change), N4 (new dependency + secret), N5 (CI behavior change), N8 (new deliverable format).

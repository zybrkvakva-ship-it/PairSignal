# Changelog

## 2.6

### Added

- Backtest performance cache with parameter-aware cache keys.
- Backtest elapsed-time reporting.
- Settings/config UX improvements:
  - config YAML preview
  - config export
  - config import
  - reset config to defaults
  - exchange editing
  - custom CCXT exchanges
- Local data management UI:
  - database size metrics
  - per-coin candle stats
  - stale/missing data visibility
  - refresh selected coin
  - delete selected coin data
- Backtest v2 improvements:
  - raw trades export
  - fee/slippage assumptions
  - optional overlapping-trade filtering
  - gross/net return reporting
- Docker packaging:
  - Dockerfile
  - docker-compose.yml
  - Streamlit config
  - Docker healthcheck
- Product polish:
  - first-run onboarding
  - empty states
  - clearer backtest limitations copy
  - settings tooltips

### Changed

- Ruff linting is now enabled in CI.
- `Makefile check` now runs lint, tests, and compile.
- Backtest UI now stores results by cache key.
- Signals tab includes improved backtest controls and exports.
- Settings tab now acts as a config and data-management console.

### Fixed

- Removed unused imports and duplicate RSI helpers.
- Formatted project with Ruff.
- Added explicit `strict=False` to non-strict `zip()` calls.
- Improved code style consistency across app, core modules, UI modules, and tests.

## 2.5

### Added

- Backtest v1 for historical ratio signals.
- Backtest result filters.
- Backtest summary metrics.
- Backtest CSV export.
- Modular UI tab renderers.
- Dedicated chart helpers.
- Dedicated coin metadata and icon helpers.

### Changed

- `app.py` is now an orchestration layer instead of a monolith.
- Charts tab moved to `portfolio_monitor.ui.charts_tab`.
- Overview, Signals, and Settings tabs moved to dedicated UI modules.
- Sidebar moved to `portfolio_monitor.ui.sidebar`.
- Coin metadata and CoinGecko helpers moved to `portfolio_monitor.coins`.

### Fixed

- Current price cache is base-currency aware.
- Historical data freshness now checks max candle timestamp, not only row count.
- Ratio OHLC calculation corrected.
- Selected-pair RSI is calculated directly from the selected ratio series.
- Flat RSI returns neutral value.

## 2.4

### Changed

- Extracted coin metadata and icon helpers from `app.py`.

## 2.3

### Changed

- Extracted reusable Streamlit UI helpers.

## 2.2

### Changed

- Extracted exchange fetching into `portfolio_monitor.exchanges`.
- Added structured exchange loading diagnostics.

## 2.1

### Fixed

- Ratio OHLC calculation.
- Inverse-pair RSI behavior.
- Latest candle date display.

## 2.0

Initial Streamlit dashboard version.

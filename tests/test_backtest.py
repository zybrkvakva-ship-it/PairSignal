import pytest

from portfolio_monitor.backtest import (
    BacktestRunConfig,
    BacktestSummary,
    BacktestTrade,
    SignalSide,
    apply_costs_to_return,
    backtest_overview_metrics,
    backtest_pair,
    backtest_summaries_to_csv,
    backtest_trades_to_csv,
    build_backtest_cache_key,
    build_ratio_close_series,
    directional_return,
    filter_backtest_summaries,
    filter_overlapping_trades,
    ohlcv_data_signature,
    percentile_rank,
    run_backtest_with_timing,
    selected_backtest_pairs,
    signal_side_from_percentile,
    summaries_to_rows,
    summarize_trades,
    summary_to_row,
    top_backtest_summaries,
    trade_to_row,
)


def make_ohlcv(close_values: list[int]) -> tuple[list, list, list, list, list]:
    count = len(close_values)
    return (
        list(range(count)),
        [1] * count,
        [1] * count,
        [1] * count,
        close_values,
    )


def test_build_ratio_close_series_returns_timestamps_and_ratios():
    ohlcv = {
        "A": ([100, 200], [10, 10], [12, 12], [8, 8], [5, 10]),
        "B": ([100, 200], [20, 20], [22, 22], [18, 18], [2, 4]),
    }

    ts, ratios = build_ratio_close_series("A", "B", ohlcv)

    assert ts == [100, 200]
    assert ratios == [2.5, 2.5]


def test_build_ratio_close_series_skips_non_positive():
    ohlcv = {
        "A": ([100, 200], [10, 10], [12, 12], [8, 8], [0, 10]),
        "B": ([100, 200], [20, 20], [22, 22], [18, 18], [2, 0]),
    }

    ts, ratios = build_ratio_close_series("A", "B", ohlcv)

    assert ts == []
    assert ratios == []


def test_build_ratio_close_series_returns_empty_for_missing():
    ts, ratios = build_ratio_close_series("A", "B", {})

    assert ts == []
    assert ratios == []


def test_percentile_rank_returns_fifty_for_empty():
    assert percentile_rank([], 42.0) == 50.0


def test_percentile_rank_typical():
    history = [10, 20, 30, 40, 50]
    assert percentile_rank(history, 30) == 60.0


def test_signal_side_from_percentile_oversold():
    assert signal_side_from_percentile(5, 10, 90) == SignalSide.OVERSOLD


def test_signal_side_from_percentile_overbought():
    assert signal_side_from_percentile(95, 10, 90) == SignalSide.OVERBOUGHT


def test_signal_side_from_percentile_none():
    assert signal_side_from_percentile(50, 10, 90) is None


def test_directional_return_oversold():
    result = directional_return(
        side=SignalSide.OVERSOLD,
        entry_ratio=2.0,
        exit_ratio=3.0,
    )
    assert result == 0.5


def test_directional_return_overbought():
    result = directional_return(
        side=SignalSide.OVERBOUGHT,
        entry_ratio=2.0,
        exit_ratio=1.0,
    )
    assert result == 0.5


def test_directional_return_zero_on_non_positive():
    assert (
        directional_return(
            side=SignalSide.OVERSOLD,
            entry_ratio=0,
            exit_ratio=3.0,
        )
        == 0.0
    )


def test_summarize_trades_returns_summary():
    trades = [
        BacktestTrade(
            pair="A/B",
            side=SignalSide.OVERSOLD,
            timestamp=100,
            horizon_days=7,
            percentile=5,
            entry_ratio=2.0,
            exit_ratio=3.0,
            gross_return=0.5,
            net_return=0.5,
        ),
    ]

    result = summarize_trades(
        pair="A/B",
        side=SignalSide.OVERSOLD,
        horizon_days=7,
        trades=trades,
    )

    assert result is not None
    assert result.count == 1
    assert result.win_rate == 100.0
    assert result.avg_return == 50.0


def test_summarize_trades_returns_none_for_empty():
    assert (
        summarize_trades(
            pair="A/B",
            side=SignalSide.OVERSOLD,
            horizon_days=7,
            trades=[],
        )
        is None
    )


def test_summary_to_row_oversold():
    summary = BacktestSummary(
        pair="ETH/SOL",
        side=SignalSide.OVERSOLD,
        horizon_days=7,
        count=10,
        win_rate=60.0,
        avg_return=5.0,
        median_return=3.0,
        best_return=20.0,
        worst_return=-10.0,
    )

    row = summary_to_row(summary)

    assert row["Пара"] == "ETH/SOL"
    assert "Покупка" in row["Сигнал"]
    assert row["Горизонт"] == "7д"
    assert row["Win rate"] == "60.0%"


def test_summary_to_row_overbought():
    summary = BacktestSummary(
        pair="ETH/SOL",
        side=SignalSide.OVERBOUGHT,
        horizon_days=14,
        count=5,
        win_rate=40.0,
        avg_return=2.0,
        median_return=1.5,
        best_return=10.0,
        worst_return=-5.0,
    )

    row = summary_to_row(summary)

    assert "Продажа" in row["Сигнал"]
    assert row["Горизонт"] == "14д"


def test_summaries_to_rows():
    s1 = BacktestSummary(
        pair="A/B",
        side=SignalSide.OVERSOLD,
        horizon_days=7,
        count=10,
        win_rate=60.0,
        avg_return=5.0,
        median_return=3.0,
        best_return=20.0,
        worst_return=-10.0,
    )
    s2 = BacktestSummary(
        pair="C/D",
        side=SignalSide.OVERBOUGHT,
        horizon_days=14,
        count=5,
        win_rate=40.0,
        avg_return=2.0,
        median_return=1.5,
        best_return=10.0,
        worst_return=-5.0,
    )

    rows = summaries_to_rows([s1, s2])

    assert len(rows) == 2
    assert rows[0]["Пара"] == "A/B"
    assert rows[1]["Пара"] == "C/D"


def test_top_backtest_summaries_sorts_by_win_rate():
    s1 = BacktestSummary(
        pair="A/B",
        side=SignalSide.OVERSOLD,
        horizon_days=7,
        count=10,
        win_rate=60.0,
        avg_return=5.0,
        median_return=3.0,
        best_return=20.0,
        worst_return=-10.0,
    )
    s2 = BacktestSummary(
        pair="C/D",
        side=SignalSide.OVERBOUGHT,
        horizon_days=14,
        count=5,
        win_rate=80.0,
        avg_return=2.0,
        median_return=1.0,
        best_return=10.0,
        worst_return=-5.0,
    )

    top = top_backtest_summaries([s1, s2], limit=1)

    assert len(top) == 1
    assert top[0].pair == "C/D"


def test_top_backtest_summaries_respects_limit():
    s1 = BacktestSummary(
        pair="A/B",
        side=SignalSide.OVERSOLD,
        horizon_days=7,
        count=10,
        win_rate=50.0,
        avg_return=1.0,
        median_return=0.5,
        best_return=5.0,
        worst_return=-3.0,
    )
    s2 = BacktestSummary(
        pair="C/D",
        side=SignalSide.OVERBOUGHT,
        horizon_days=14,
        count=5,
        win_rate=40.0,
        avg_return=2.0,
        median_return=1.0,
        best_return=10.0,
        worst_return=-5.0,
    )

    top = top_backtest_summaries([s1, s2], limit=1)

    assert len(top) == 1


def make_summary(
    pair="AAA/BBB",
    side=SignalSide.OVERSOLD,
    horizon_days=7,
    count=10,
    win_rate=60,
    median_return=1.0,
):
    return BacktestSummary(
        pair=pair,
        side=side,
        horizon_days=horizon_days,
        count=count,
        win_rate=win_rate,
        avg_return=median_return,
        median_return=median_return,
        best_return=median_return * 2,
        worst_return=-median_return,
    )


def test_filter_backtest_summaries_by_side():
    rows = [
        make_summary(side=SignalSide.OVERSOLD),
        make_summary(side=SignalSide.OVERBOUGHT),
    ]

    filtered = filter_backtest_summaries(
        rows,
        sides=[SignalSide.OVERSOLD],
    )

    assert len(filtered) == 1
    assert filtered[0].side == SignalSide.OVERSOLD


def test_filter_backtest_summaries_by_horizon():
    rows = [
        make_summary(horizon_days=7),
        make_summary(horizon_days=30),
    ]

    filtered = filter_backtest_summaries(
        rows,
        horizons=[30],
    )

    assert len(filtered) == 1
    assert filtered[0].horizon_days == 30


def test_filter_backtest_summaries_by_min_trades():
    rows = [
        make_summary(pair="LOW", count=3),
        make_summary(pair="HIGH", count=20),
    ]

    filtered = filter_backtest_summaries(
        rows,
        min_trades=10,
    )

    assert len(filtered) == 1
    assert filtered[0].pair == "HIGH"


def test_backtest_overview_metrics_empty():
    metrics = backtest_overview_metrics([])

    assert metrics["rows"] == 0
    assert metrics["pairs"] == 0
    assert metrics["best_win_rate"] is None
    assert metrics["best_median_return"] is None
    assert metrics["total_trades"] == 0


def test_backtest_overview_metrics_values():
    rows = [
        make_summary(pair="A/B", count=10, win_rate=50, median_return=1),
        make_summary(pair="C/D", count=20, win_rate=80, median_return=3),
        make_summary(pair="A/B", count=5, win_rate=70, median_return=2),
    ]

    metrics = backtest_overview_metrics(rows)

    assert metrics["rows"] == 3
    assert metrics["pairs"] == 2
    assert metrics["best_win_rate"] == 80
    assert metrics["best_median_return"] == 3
    assert metrics["total_trades"] == 35


def test_backtest_summaries_to_csv_empty():
    assert backtest_summaries_to_csv([]) == ""


def test_backtest_summaries_to_csv_contains_headers_and_values():
    csv_data = backtest_summaries_to_csv(
        [
            make_summary(
                pair="AAA/BBB",
                side=SignalSide.OVERSOLD,
                horizon_days=7,
                count=10,
                win_rate=60,
                median_return=1.23,
            )
        ]
    )

    assert "Пара" in csv_data
    assert "AAA/BBB" in csv_data
    assert "7д" in csv_data
    assert "60.0%" in csv_data


def test_backtest_pair_returns_empty_for_short_history():
    ohlcv = {
        "A": ([100], [10], [12], [8], [5]),
        "B": ([100], [20], [22], [18], [2]),
    }

    summaries = backtest_pair(
        c1="A",
        c2="B",
        ohlcv=ohlcv,
        lo_pct=10,
        hi_pct=90,
        min_history=60,
    )

    assert summaries == []


def test_selected_backtest_pairs_respects_max_pairs():
    results = [
        {"pair": "A/B"},
        {"pair": "C/D"},
        {"pair": "E/F"},
    ]

    assert selected_backtest_pairs(results, 2) == ["A/B", "C/D"]


def test_ohlcv_data_signature_contains_count_and_latest_ts():
    ohlcv = {
        "A": ([1, 2, 3], [1, 1, 1], [1, 1, 1], [1, 1, 1], [1, 1, 1]),
        "B": ([1, 4], [1, 1], [1, 1], [1, 1], [1, 1]),
    }

    signature = ohlcv_data_signature(
        ohlcv=ohlcv,
        pairs=["A/B"],
    )

    assert signature == [
        {"coin": "A", "count": 3, "latest_ts": 3},
        {"coin": "B", "count": 2, "latest_ts": 4},
    ]


def test_build_backtest_cache_key_is_stable_for_same_inputs():
    results = [{"pair": "A/B", "c1": "A", "c2": "B"}]
    ohlcv = {
        "A": make_ohlcv([1, 2, 3]),
        "B": make_ohlcv([1, 1, 1]),
    }
    config = BacktestRunConfig(
        lo_pct=10,
        hi_pct=90,
        horizons=(7, 14),
        lookback_days=365,
        min_history=60,
        max_pairs=10,
    )

    key1 = build_backtest_cache_key(
        results=results,
        ohlcv=ohlcv,
        config=config,
    )
    key2 = build_backtest_cache_key(
        results=results,
        ohlcv=ohlcv,
        config=config,
    )

    assert key1 == key2


def test_build_backtest_cache_key_changes_when_params_change():
    results = [{"pair": "A/B", "c1": "A", "c2": "B"}]
    ohlcv = {
        "A": make_ohlcv([1, 2, 3]),
        "B": make_ohlcv([1, 1, 1]),
    }

    config_a = BacktestRunConfig(
        lo_pct=10,
        hi_pct=90,
        horizons=(7,),
        lookback_days=365,
        min_history=60,
        max_pairs=10,
    )
    config_b = BacktestRunConfig(
        lo_pct=5,
        hi_pct=90,
        horizons=(7,),
        lookback_days=365,
        min_history=60,
        max_pairs=10,
    )

    key_a = build_backtest_cache_key(
        results=results,
        ohlcv=ohlcv,
        config=config_a,
    )
    key_b = build_backtest_cache_key(
        results=results,
        ohlcv=ohlcv,
        config=config_b,
    )

    assert key_a != key_b


def test_build_backtest_cache_key_changes_when_data_changes():
    results = [{"pair": "A/B", "c1": "A", "c2": "B"}]
    config = BacktestRunConfig(
        lo_pct=10,
        hi_pct=90,
        horizons=(7,),
        lookback_days=365,
        min_history=60,
        max_pairs=10,
    )

    ohlcv_a = {
        "A": make_ohlcv([1, 2, 3]),
        "B": make_ohlcv([1, 1, 1]),
    }
    ohlcv_b = {
        "A": make_ohlcv([1, 2, 3, 4]),
        "B": make_ohlcv([1, 1, 1, 1]),
    }

    key_a = build_backtest_cache_key(
        results=results,
        ohlcv=ohlcv_a,
        config=config,
    )
    key_b = build_backtest_cache_key(
        results=results,
        ohlcv=ohlcv_b,
        config=config,
    )

    assert key_a != key_b


def test_run_backtest_with_timing_returns_elapsed_seconds():
    results = [{"pair": "A/B", "c1": "A", "c2": "B"}]
    ohlcv = {
        "A": make_ohlcv([1] * 100),
        "B": make_ohlcv([1] * 100),
    }
    config = BacktestRunConfig(
        lo_pct=10,
        hi_pct=90,
        horizons=(7,),
        lookback_days=365,
        min_history=60,
        max_pairs=10,
    )

    summaries, elapsed = run_backtest_with_timing(
        results=results,
        ohlcv=ohlcv,
        config=config,
    )

    assert isinstance(summaries, list)
    assert elapsed >= 0


def test_apply_costs_to_return():
    result = apply_costs_to_return(
        gross_return=0.10,
        fee_bps=10,
        slippage_bps=5,
    )
    assert result == pytest.approx(0.0985)


def test_filter_overlapping_trades_removes_overlap():
    trades = [
        BacktestTrade(
            pair="A/B",
            side=SignalSide.OVERSOLD,
            timestamp=100,
            horizon_days=7,
            percentile=5,
            entry_ratio=2.0,
            exit_ratio=3.0,
            exit_timestamp=100 + 7 * 86400,
            gross_return=0.5,
            net_return=0.5,
        ),
        BacktestTrade(
            pair="A/B",
            side=SignalSide.OVERSOLD,
            timestamp=100 + 3 * 86400,
            horizon_days=7,
            percentile=5,
            entry_ratio=2.0,
            exit_ratio=3.0,
            exit_timestamp=(100 + 3 * 86400) + 7 * 86400,
            gross_return=0.5,
            net_return=0.5,
        ),
    ]

    filtered = filter_overlapping_trades(trades)

    assert len(filtered) == 1
    assert filtered[0].timestamp == 100


def test_summarize_trades_uses_net_return():
    trades = [
        BacktestTrade(
            pair="A/B",
            side=SignalSide.OVERSOLD,
            timestamp=100,
            horizon_days=7,
            percentile=5,
            entry_ratio=2.0,
            exit_ratio=3.0,
            gross_return=0.5,
            net_return=0.4,
        ),
    ]

    result = summarize_trades(
        pair="A/B",
        side=SignalSide.OVERSOLD,
        horizon_days=7,
        trades=trades,
    )

    assert result is not None
    assert result.avg_return == 40.0


def test_trade_to_row():
    trade = BacktestTrade(
        pair="ETH/SOL",
        side=SignalSide.OVERSOLD,
        timestamp=1000,
        horizon_days=7,
        percentile=5.0,
        entry_ratio=2.0,
        exit_ratio=3.0,
        exit_timestamp=1000 + 7 * 86400,
        gross_return=0.5,
        net_return=0.48,
    )

    row = trade_to_row(trade)

    assert row["Пара"] == "ETH/SOL"
    assert "Покупка" in row["Сигнал"]
    assert row["Вход (timestamp)"] == 1000
    assert row["Валовый доход"] == "50.00%"
    assert row["Чистый доход"] == "48.00%"


def test_backtest_trades_to_csv():
    trades = [
        BacktestTrade(
            pair="A/B",
            side=SignalSide.OVERSOLD,
            timestamp=100,
            horizon_days=7,
            percentile=5,
            entry_ratio=2.0,
            exit_ratio=3.0,
            gross_return=0.5,
            net_return=0.5,
        ),
    ]

    csv_data = backtest_trades_to_csv(trades)

    assert "Пара" in csv_data
    assert "A/B" in csv_data
    assert "Валовый доход" in csv_data
    assert "50.00%" in csv_data

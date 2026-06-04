import numpy as np
import pytest

from portfolio_monitor.analysis import (
    _filter_ratio_outliers,
    _rsi,
    _rsi_series,
    analyze_all,
    analyze_pair,
    get_ohlcv_ratio,
)

# ── RSI tests ──


def test_rsi_returns_none_for_short_series():
    series = np.array([1, 2, 3])
    assert _rsi(series, period=14) is None


def test_rsi_uptrend_is_100():
    series = np.array([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15])
    assert _rsi(series, period=14) == 100.0


def test_rsi_downtrend_is_0():
    series = np.array([15, 14, 13, 12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1])
    assert _rsi(series, period=14) == 0.0


def test_rsi_flat_is_50():
    series = np.array([10] * 15)
    assert _rsi(series, period=14) == 50.0


def test_rsi_series_length_matches_input():
    series = np.array([1, 2, 3, 2, 4, 5, 4, 6, 7, 8, 7, 9, 10, 11, 12])
    rsi = _rsi_series(series, period=14)
    assert rsi is not None
    assert len(rsi) == len(series)


# ── get_ohlcv_ratio tests ──


def test_get_ohlcv_ratio_returns_empty_for_missing_coin():
    ohlcv = {"AAA": ([1000], [10], [12], [9], [11])}
    dates, opens, highs, lows, closes = get_ohlcv_ratio("AAA", "MISSING", ohlcv)
    assert len(dates) == 0


def test_get_ohlcv_ratio_uses_common_timestamps():
    ohlcv = {
        "AAA": (
            [1000, 2000, 3000],
            [10, 20, 30],
            [12, 24, 36],
            [9, 18, 27],
            [11, 22, 33],
        ),
        "BBB": (
            [1000, 2000, 3000],
            [2, 4, 6],
            [3, 5, 8],
            [1, 2, 4],
            [2, 4, 6],
        ),
    }
    dates, opens, highs, lows, closes = get_ohlcv_ratio("AAA", "BBB", ohlcv)
    assert len(dates) == 3
    assert opens[0] == pytest.approx(5.0)
    assert closes[0] == pytest.approx(5.5)
    assert highs[0] >= max(opens[0], closes[0])
    assert lows[0] <= min(opens[0], closes[0])


def test_get_ohlcv_ratio_high_is_h1_over_l2():
    ohlcv = {
        "AAA": ([1000, 2000], [10, 20], [20, 40], [5, 10], [15, 30]),
        "BBB": ([1000, 2000], [2, 4], [4, 8], [1, 2], [3, 6]),
    }
    dates, opens, highs, lows, closes = get_ohlcv_ratio("AAA", "BBB", ohlcv)
    assert len(dates) == 2
    assert highs[0] == pytest.approx(20.0 / 1.0)
    assert lows[0] == pytest.approx(5.0 / 4.0)


def test_get_ohlcv_ratio_skips_null_values():
    ohlcv = {
        "AAA": (
            [1000, 2000, 3000],
            [10, None, 30],
            [12, None, 36],
            [9, None, 27],
            [11, None, 33],
        ),
        "BBB": (
            [1000, 2000, 3000],
            [2, 4, 6],
            [3, 5, 8],
            [1, 2, 4],
            [2, 4, 6],
        ),
    }
    dates, opens, highs, lows, closes = get_ohlcv_ratio("AAA", "BBB", ohlcv)
    assert len(dates) == 2


# ── analyze_pair tests ──


def test_analyze_pair_returns_result():
    histories = {
        "AAA": list(np.linspace(10, 20, 100)),
        "BBB": list(np.linspace(10, 10, 100)),
    }
    prices = {"AAA": 25, "BBB": 10}
    result = analyze_pair("AAA", "BBB", prices, histories, lo_pct=10, hi_pct=90)
    assert result is not None
    assert result["pair"] == "AAA/BBB"
    assert result["score"] in {"oversold", "overbought", "neutral"}
    assert 0 <= result["perc"] <= 100


def test_analyze_pair_returns_none_for_short_history():
    histories = {"AAA": [1, 2, 3], "BBB": [4, 5, 6]}
    prices = {"AAA": 10, "BBB": 10}
    result = analyze_pair("AAA", "BBB", prices, histories, lo_pct=10, hi_pct=90)
    assert result is None


def test_analyze_pair_returns_none_when_price_missing():
    histories = {
        "AAA": list(np.linspace(10, 20, 100)),
        "BBB": list(np.linspace(10, 10, 100)),
    }
    prices = {"AAA": 25}
    result = analyze_pair("AAA", "BBB", prices, histories, lo_pct=10, hi_pct=90)
    assert result is None


# ── _filter_ratio_outliers tests ──


def test_filter_ratio_outliers_removes_outliers():
    from datetime import datetime

    dates = [
        datetime(2024, 1, 1),
        datetime(2024, 1, 2),
        datetime(2024, 1, 3),
        datetime(2024, 1, 4),
        datetime(2024, 1, 5),
    ]
    opens = [1.0, 1.1, 1.05, 1.08, 100.0]
    highs = [1.2, 1.3, 1.25, 1.28, 150.0]
    lows = [0.9, 1.0, 0.95, 0.98, 50.0]
    closes = [1.0, 1.1, 1.05, 1.08, 120.0]

    result = _filter_ratio_outliers(dates, opens, highs, lows, closes)
    assert len(result[0]) < len(dates)


# ── analyze_all tests ──


def test_analyze_all_returns_multiple_pairs():
    config = {
        "coins": ["AAA", "BBB", "CCC"],
        "considered": [],
        "oversold_percentile": 10,
        "overbought_percentile": 90,
    }
    prices = {"AAA": 100, "BBB": 50, "CCC": 25}
    histories = {
        "AAA": list(np.linspace(100, 200, 100)),
        "BBB": list(np.linspace(50, 50, 100)),
        "CCC": list(np.linspace(25, 12.5, 100)),
    }
    results = analyze_all(config, prices, histories)
    assert len(results) == 3

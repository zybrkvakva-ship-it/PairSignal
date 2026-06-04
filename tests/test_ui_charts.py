from portfolio_monitor.ui.charts import (
    find_pair_result,
    get_selected_pair_metrics,
    metric_value,
    pair_metrics_from_result,
    percentile_value,
    rsi_value,
    selected_pair_rsi,
)


def sample_result():
    return {
        "pair": "ETH/SOL",
        "c1": "ETH",
        "c2": "SOL",
        "current": 20.0,
        "median": 15.0,
        "lo": 10.0,
        "hi": 30.0,
        "perc": 80.0,
        "rsi": 60.0,
    }


def test_find_pair_result_direct():
    result, is_inverse = find_pair_result([sample_result()], "ETH", "SOL")

    assert result["pair"] == "ETH/SOL"
    assert is_inverse is False


def test_find_pair_result_inverse():
    result, is_inverse = find_pair_result([sample_result()], "SOL", "ETH")

    assert result["pair"] == "ETH/SOL"
    assert is_inverse is True


def test_find_pair_result_missing():
    result, is_inverse = find_pair_result([sample_result()], "BTC", "SOL")

    assert result is None
    assert is_inverse is False


def test_pair_metrics_from_direct_result_uses_selected_rsi():
    metrics = pair_metrics_from_result(
        sample_result(),
        selected_c1="ETH",
        selected_c2="SOL",
        is_inverse=False,
        selected_rsi=55.0,
    )

    assert metrics.pair == "ETH/SOL"
    assert metrics.current == 20.0
    assert metrics.perc == 80.0
    assert metrics.rsi == 55.0


def test_pair_metrics_from_inverse_result_inverts_values():
    metrics = pair_metrics_from_result(
        sample_result(),
        selected_c1="SOL",
        selected_c2="ETH",
        is_inverse=True,
        selected_rsi=45.0,
    )

    assert metrics.pair == "SOL/ETH"
    assert metrics.current == 1 / 20.0
    assert metrics.median == 1 / 15.0
    assert metrics.lo == 1 / 30.0
    assert metrics.hi == 1 / 10.0
    assert metrics.perc == 20.0
    assert metrics.rsi == 45.0


def test_get_selected_pair_metrics_returns_none_when_missing():
    assert (
        get_selected_pair_metrics(
            [sample_result()],
            c1="BTC",
            c2="SOL",
            closes_ratio=[1, 2, 3],
        )
        is None
    )


def test_selected_pair_rsi_returns_none_for_short_series():
    assert selected_pair_rsi([1, 2, 3]) is None


def test_selected_pair_rsi_returns_value_for_long_series():
    series = list(range(1, 30))

    assert selected_pair_rsi(series) == 100.0


def test_metric_value_formats_none_and_float():
    assert metric_value(None) == "—"
    assert metric_value(1.23456) == "1.2346"


def test_rsi_value_formats_none_and_float():
    assert rsi_value(None) == "—"
    assert rsi_value(55.55) == "55.5"


def test_percentile_value_formats_none_and_float():
    assert percentile_value(None) == "—"
    assert percentile_value(12.345) == "12.3%"

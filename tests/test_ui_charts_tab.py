from portfolio_monitor.ui.charts_tab import (
    all_tokens_from_results,
    default_chart_pair,
    normalize_chart_pair_selection,
    related_pair_results,
    related_signal_html,
)


def sample_results():
    return [
        {"pair": "ETH/SOL", "c1": "ETH", "c2": "SOL", "perc": 80},
        {"pair": "BTC/ETH", "c1": "BTC", "c2": "ETH", "perc": 95},
        {"pair": "SOL/BNB", "c1": "SOL", "c2": "BNB", "perc": 5},
        {"pair": "ARB/OP", "c1": "ARB", "c2": "OP", "perc": 50},
    ]


def test_all_tokens_from_results_sorted_unique():
    assert all_tokens_from_results(sample_results()) == [
        "ARB",
        "BNB",
        "BTC",
        "ETH",
        "OP",
        "SOL",
    ]


def test_default_chart_pair_empty():
    assert default_chart_pair([]) == ("", "")


def test_default_chart_pair_single_token():
    assert default_chart_pair(["ETH"]) == ("ETH", "ETH")


def test_default_chart_pair_two_tokens():
    assert default_chart_pair(["BTC", "ETH"]) == ("BTC", "ETH")


def test_normalize_chart_pair_selection_keeps_valid_pair():
    c1, c2 = normalize_chart_pair_selection(
        all_tokens=["BTC", "ETH", "SOL"],
        current_c1="ETH",
        current_c2="SOL",
    )

    assert (c1, c2) == ("ETH", "SOL")


def test_normalize_chart_pair_selection_replaces_invalid_c1():
    c1, c2 = normalize_chart_pair_selection(
        all_tokens=["BTC", "ETH", "SOL"],
        current_c1="NOPE",
        current_c2="SOL",
    )

    assert c1 == "BTC"
    assert c2 in {"ETH", "SOL"}
    assert c2 != c1


def test_normalize_chart_pair_selection_replaces_same_c2():
    c1, c2 = normalize_chart_pair_selection(
        all_tokens=["BTC", "ETH", "SOL"],
        current_c1="ETH",
        current_c2="ETH",
    )

    assert c1 == "ETH"
    assert c2 != "ETH"


def test_related_pair_results_excludes_selected_and_inverse():
    results = [
        {"pair": "ETH/SOL", "c1": "ETH", "c2": "SOL", "perc": 80},
        {"pair": "SOL/ETH", "c1": "SOL", "c2": "ETH", "perc": 20},
        {"pair": "BTC/ETH", "c1": "BTC", "c2": "ETH", "perc": 95},
        {"pair": "SOL/BNB", "c1": "SOL", "c2": "BNB", "perc": 5},
        {"pair": "ARB/OP", "c1": "ARB", "c2": "OP", "perc": 50},
    ]

    related = related_pair_results(
        results=results,
        c1="ETH",
        c2="SOL",
        selected_pair="ETH/SOL",
    )

    assert [row["pair"] for row in related] == ["BTC/ETH", "SOL/BNB"]


def test_related_signal_html_oversold():
    html = related_signal_html(
        percentile=5,
        oversold_percentile=10,
        overbought_percentile=90,
    )

    assert "Перепродано" in html


def test_related_signal_html_overbought():
    html = related_signal_html(
        percentile=95,
        oversold_percentile=10,
        overbought_percentile=90,
    )

    assert "Перекуплено" in html


def test_related_signal_html_neutral():
    html = related_signal_html(
        percentile=50,
        oversold_percentile=10,
        overbought_percentile=90,
    )

    assert "50%" in html

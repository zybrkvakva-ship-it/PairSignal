from portfolio_monitor.ui.overview_tab import split_buy_sell_signals


def rows():
    return [
        {"pair": "A/B", "c1": "A", "c2": "B", "perc": 5},
        {"pair": "C/D", "c1": "C", "c2": "D", "perc": 95},
        {"pair": "E/F", "c1": "E", "c2": "F", "perc": 50},
        {"pair": "G/H", "c1": "G", "c2": "H", "perc": 1},
        {"pair": "I/J", "c1": "I", "c2": "J", "perc": 99},
    ]


def test_split_buy_sell_signals():
    buy, sell = split_buy_sell_signals(
        rows(),
        lo_pct=10,
        hi_pct=90,
    )

    assert [row["pair"] for row in buy] == ["G/H", "A/B"]
    assert [row["pair"] for row in sell] == ["I/J", "C/D"]


def test_split_buy_sell_signals_with_filter_token():
    buy, sell = split_buy_sell_signals(
        rows(),
        lo_pct=10,
        hi_pct=90,
        filter_tokens=["A", "I"],
    )

    assert [row["pair"] for row in buy] == ["A/B"]
    assert [row["pair"] for row in sell] == ["I/J"]


def test_split_buy_sell_signals_returns_empty_when_no_matches():
    buy, sell = split_buy_sell_signals(
        rows(),
        lo_pct=0,
        hi_pct=100,
    )

    assert buy == []
    assert sell == []

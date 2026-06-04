from portfolio_monitor.ui.signals import (
    SignalKind,
    enrich_signal_strengths,
    get_signal_kind,
    get_signal_strength,
    partition_by_strength,
    signal_badge_html,
)


def test_get_signal_kind_oversold():
    assert get_signal_kind(5, 10, 90) == SignalKind.OVERSOLD


def test_get_signal_kind_overbought():
    assert get_signal_kind(95, 10, 90) == SignalKind.OVERBOUGHT


def test_get_signal_kind_neutral():
    assert get_signal_kind(50, 10, 90) == SignalKind.NEUTRAL


def test_get_signal_strength_is_bounded():
    assert 1 <= get_signal_strength(0, 10, 90) <= 5
    assert 1 <= get_signal_strength(100, 10, 90) <= 5
    assert 1 <= get_signal_strength(50, 10, 90) <= 5


def test_enrich_signal_strengths_does_not_mutate_original():
    rows = [
        {"pair": "ETH/SOL", "perc": 5},
    ]

    enriched = enrich_signal_strengths(rows, 10, 90)

    assert "_n" not in rows[0]
    assert "_n" in enriched[0]


def test_partition_by_strength():
    rows = [
        {"pair": "A/B", "_n": 5},
        {"pair": "C/D", "_n": 2},
    ]

    strong, weak = partition_by_strength(rows)

    assert strong == [{"pair": "A/B", "_n": 5}]
    assert weak == [{"pair": "C/D", "_n": 2}]


def test_signal_badge_html_contains_expected_label():
    oversold = signal_badge_html(5, 10, 90)
    overbought = signal_badge_html(95, 10, 90)
    neutral = signal_badge_html(50, 10, 90)

    assert "ПЕРЕПРОДАНО" in oversold
    assert "ПЕРЕКУПЛЕНО" in overbought
    assert "норма" in neutral

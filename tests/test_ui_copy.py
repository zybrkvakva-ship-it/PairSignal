from portfolio_monitor.ui.copy import (
    BACKTEST_LIMITATIONS,
    empty_state_text,
    signal_explanation,
)


def test_signal_explanation_known_score():
    assert "нижней" in signal_explanation("oversold")


def test_signal_explanation_unknown_score_falls_back_to_neutral():
    assert signal_explanation("unknown") == signal_explanation("neutral")


def test_empty_state_results():
    title, body = empty_state_text("results")

    assert "нет" in title.lower()
    assert "исторические данные" in body.lower()


def test_empty_state_chart():
    title, body = empty_state_text("chart")

    assert "графика" in title.lower()
    assert "пару" in body.lower()


def test_backtest_limitations_mentions_not_guarantee():
    text = BACKTEST_LIMITATIONS.lower()

    assert "не является" in text
    assert "доходности" in text

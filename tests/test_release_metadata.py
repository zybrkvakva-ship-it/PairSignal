from portfolio_monitor.ui.disclaimer import DISCLAIMER_TEXT


def test_disclaimer_mentions_not_financial_advice_context():
    text = DISCLAIMER_TEXT.lower()

    assert "не финансовый совет" in text
    assert "риски" in text

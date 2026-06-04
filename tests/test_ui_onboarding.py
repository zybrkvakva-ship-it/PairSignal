from portfolio_monitor.ui.onboarding import should_show_onboarding


def test_should_show_onboarding_when_no_results():
    assert should_show_onboarding(results=[], coins=["BTC", "ETH"])


def test_should_show_onboarding_when_one_coin():
    assert should_show_onboarding(results=[{"pair": "BTC/ETH"}], coins=["BTC"])


def test_should_not_show_onboarding_when_results_and_multiple_coins():
    assert not should_show_onboarding(
        results=[{"pair": "BTC/ETH"}],
        coins=["BTC", "ETH"],
    )

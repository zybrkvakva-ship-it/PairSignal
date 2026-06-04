from portfolio_monitor.ui.sidebar import (
    action_link_html,
    build_coin_card_html,
    build_considered_action_links,
    build_portfolio_action_links,
    chunk_pairs,
    price_label,
)


def test_price_label_formats_positive_price():
    assert price_label(1234.5) == "$1234.5"


def test_price_label_returns_dash_for_none():
    assert price_label(None) == "—"


def test_price_label_returns_dash_for_zero():
    assert price_label(0) == "—"


def test_chunk_pairs_even_count():
    assert chunk_pairs(["A", "B", "C", "D"]) == [["A", "B"], ["C", "D"]]


def test_chunk_pairs_odd_count():
    assert chunk_pairs(["A", "B", "C"]) == [["A", "B"], ["C"]]


def test_action_link_html_contains_query_param_and_symbol():
    html = action_link_html(
        query_param="delete",
        symbol="ETH",
        title="Удалить",
        label="❌",
        color="#ef4444",
    )

    assert "?delete=ETH" in html
    assert "Удалить" in html
    assert "❌" in html


def test_considered_action_links_include_expected_actions():
    html = build_considered_action_links("SOL")

    assert "?to_portfolio=SOL" in html
    assert "?delete_considered=SOL" in html
    assert "💼" in html
    assert "❌" in html


def test_portfolio_action_links_include_expected_actions():
    html = build_portfolio_action_links("BTC")

    assert "?add_fav=BTC" in html
    assert "?delete=BTC" in html
    assert "⭐" in html
    assert "❌" in html


def test_build_coin_card_html_escapes_text_fields():
    html = build_coin_card_html(
        symbol="ETH",
        price=3000,
        icon_html="<img>",
        coin_name="<Ethereum>",
        coin_url="https://example.com?a=1&b=2",
        action_links="<a>action</a>",
    )

    assert "<img>" in html
    assert "&lt;Ethereum&gt;" in html
    assert "https://example.com?a=1&amp;b=2" in html
    assert "$3000" in html

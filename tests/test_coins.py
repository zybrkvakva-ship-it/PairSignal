from unittest.mock import patch

from portfolio_monitor.coins import (
    CDN_SYMBOLS,
    CG_IDS,
    cg_name,
    cg_search,
    cg_url,
    coin_list_md,
    ensure_cg_icons,
    fallback_icon_svg_url,
    icon_html,
    icon_md,
    icon_src,
    preload_missing_cg_icons,
)


def test_fallback_icon_svg_url_returns_data_uri():
    url = fallback_icon_svg_url("ABC", 18)
    assert url.startswith("data:image/svg+xml,")
    import urllib.parse

    decoded = urllib.parse.unquote(url)
    assert "A" in decoded


def test_fallback_icon_svg_url_honours_size():
    url = fallback_icon_svg_url("ABC", 32)
    import urllib.parse

    decoded = urllib.parse.unquote(url)
    assert 'width="32"' in decoded
    assert 'height="32"' in decoded


def test_icon_src_uses_cg_url_when_available():
    cg = {"BTC": "https://example.com/btc.svg"}
    src = icon_src("BTC", 18, cg)
    assert src == "https://example.com/btc.svg"


def test_icon_src_uses_cdn_for_known_symbol():
    src = icon_src("SOL", 18)
    assert "cdn.jsdelivr.net" in src
    assert "sol.svg" in src


def test_icon_src_fallback_to_svg_for_unknown():
    sym = "ZZZ"
    assert sym.lower() not in CDN_SYMBOLS
    src = icon_src(sym, 18)
    assert src.startswith("data:image/svg+xml,")


def test_icon_html_wraps_src_in_img_tag():
    html = icon_html("ETH", 18)
    assert html.startswith("<img")
    assert 'width="18"' in html
    assert 'height="18"' in html


def test_icon_md_contains_symbol():
    md = icon_md("BTC", 18)
    assert "BTC" in md
    assert md.endswith("BTC")


def test_coin_list_md_returns_multiline():
    coins = ["BTC", "ETH", "SOL"]
    md = coin_list_md(coins)
    assert md.count("  \n") == 2
    assert "BTC" in md
    assert "ETH" in md
    assert "SOL" in md


def test_cg_name_returns_from_lookup():
    assert cg_name("ETH") == "Ethereum"
    assert cg_name("SOL") == "Solana"


def test_cg_name_returns_uppercased_for_unknown():
    with patch("portfolio_monitor.coins.cg_search", return_value=None):
        assert cg_name("UNKNOWN") == "UNKNOWN"


def test_cg_url_returns_from_lookup():
    url = cg_url("ETH")
    assert "coingecko.com" in url
    assert CG_IDS["ETH"] in url


def test_cg_url_returns_search_fallback_for_unknown():
    with patch("portfolio_monitor.coins.cg_search", return_value=None):
        url = cg_url("UNKNOWN")
        assert "search?query=UNKNOWN" in url


def test_cg_search_respects_cache():
    cache = {}
    with patch("requests.get") as mock_get:
        mock_get.return_value.json.return_value = {
            "coins": [{"id": "bitcoin", "name": "Bitcoin", "large": "https://example.com/btc.png"}]
        }
        mock_get.return_value.raise_for_status.return_value = None
        result = cg_search("btc", cache)
        assert result is not None
        assert result["id"] == "bitcoin"
        assert cache.get("BTC") == result


def test_cg_search_returns_none_on_exception():
    with patch("requests.get", side_effect=Exception("timeout")):
        assert cg_search("BTC") is None


def test_ensure_cg_icons_does_nothing_when_no_missing():
    icons = {"BTC": "https://example.com/btc.png"}
    ensure_cg_icons(["BTC"], icons)
    assert icons == {"BTC": "https://example.com/btc.png"}


def test_ensure_cg_icons_fetches_missing():
    icons: dict[str, str] = {}
    with patch("portfolio_monitor.coins.cg_search") as mock_search:
        mock_search.return_value = {
            "id": "bitcoin",
            "name": "Bitcoin",
            "large": "https://example.com/btc.png",
        }
        ensure_cg_icons(["BTC"], icons)
        assert icons.get("BTC") == "https://example.com/btc.png"


def test_ensure_cg_icons_loads_from_db():
    import sqlite3

    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE coin_icons (symbol TEXT, url TEXT)")
    conn.execute(
        "INSERT INTO coin_icons (symbol, url) VALUES ('BTC', 'https://example.com/btc.png')"
    )
    conn.commit()

    icons: dict[str, str] = {}
    ensure_cg_icons(["BTC"], icons, conn)
    assert icons.get("BTC") == "https://example.com/btc.png"


def test_preload_missing_cg_icons_skips_when_no_pending():
    icons = {"BTC": "https://example.com/btc.png"}
    placeholder = _MockPlaceholder()
    preload_missing_cg_icons(["BTC"], icons, status_placeholder=placeholder)
    assert placeholder.calls == []


def test_preload_missing_cg_icons_updates_status():
    icons: dict[str, str] = {}
    placeholder = _MockPlaceholder()
    with patch("portfolio_monitor.coins.cg_search") as mock_search:
        mock_search.return_value = {
            "id": "btc",
            "name": "Bitcoin",
            "large": "https://example.com/btc.png",
        }
        with patch("portfolio_monitor.coins.time.sleep"):
            preload_missing_cg_icons(["BTC"], icons, status_placeholder=placeholder)
    assert len(placeholder.calls) >= 2
    assert "Загрузка иконок" in placeholder.calls[0]
    assert icons.get("BTC") == "https://example.com/btc.png"


def test_preload_missing_cg_icons_skips_if_status_is_none():
    icons: dict[str, str] = {}
    with patch("portfolio_monitor.coins.cg_search") as mock_search:
        mock_search.return_value = {
            "id": "btc",
            "name": "Bitcoin",
            "large": "https://example.com/btc.png",
        }
        with patch("portfolio_monitor.coins.time.sleep"):
            preload_missing_cg_icons(["BTC"], icons, status_placeholder=None)
    assert icons == {}


class _MockPlaceholder:
    def __init__(self):
        self.calls = []

    def markdown(self, text):
        self.calls.append(text)

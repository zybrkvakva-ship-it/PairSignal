import pytest

from portfolio_monitor.config import (
    DEFAULT_CONFIG,
    config_from_yaml,
    config_to_yaml,
    default_config,
    normalize_config,
    validate_config,
)


def test_default_config_returns_copy():
    a = default_config()
    b = default_config()

    a["coins"].append("TEST")

    assert "TEST" not in b["coins"]
    assert "TEST" not in DEFAULT_CONFIG["coins"]


def test_normalize_config_merges_defaults():
    config = normalize_config(
        {
            "coins": ["eth", "ETH", " sol "],
            "considered": ["arb", "ARB"],
            "base_currency": " usdt ",
            "exchanges": ["BINANCE", " bitget "],
        }
    )

    assert config["coins"] == ["ETH", "SOL"]
    assert config["considered"] == ["ARB"]
    assert config["base_currency"] == "USDT"
    assert config["exchanges"] == ["binance", "bitget"]
    assert "oversold_percentile" in config


def test_validate_config_rejects_empty_exchanges():
    config = normalize_config({"exchanges": []})
    config["exchanges"] = []

    result = validate_config(config)

    assert not result.is_valid
    assert result.errors


def test_validate_config_warns_on_unknown_exchange():
    config = normalize_config({"exchanges": ["binance", "unknownx"]})

    result = validate_config(config)

    assert result.is_valid
    assert result.warnings


def test_validate_config_rejects_bad_percentiles():
    config = normalize_config(
        {
            "oversold_percentile": 90,
            "overbought_percentile": 10,
        }
    )

    result = validate_config(config)

    assert not result.is_valid


def test_config_yaml_roundtrip():
    config = normalize_config(
        {
            "coins": ["ETH", "SOL"],
            "considered": ["ARB"],
            "base_currency": "USDT",
            "exchanges": ["binance"],
        }
    )

    raw = config_to_yaml(config)
    loaded = config_from_yaml(raw)

    assert loaded == config


def test_config_from_yaml_rejects_non_mapping():
    with pytest.raises(ValueError):
        config_from_yaml("- just\n- a\n- list")


def test_config_from_yaml_rejects_invalid_config():
    raw = """
exchanges: []
base_currency: USDT
oversold_percentile: 90
overbought_percentile: 10
"""

    with pytest.raises(ValueError):
        config_from_yaml(raw)

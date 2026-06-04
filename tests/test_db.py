import sqlite3
import time

import pytest

from portfolio_monitor.db import (
    get_cached_current_price,
    get_global_latest_history_date,
    get_history_age_days,
    is_history_stale,
    migrate_current_prices_schema,
    store_prices,
    upsert_current_price,
)


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.execute(
        """CREATE TABLE IF NOT EXISTS prices (
               symbol    TEXT NOT NULL,
               timestamp INTEGER NOT NULL,
               open      REAL,
               high      REAL,
               low       REAL,
               close     REAL,
               volume    REAL,
               PRIMARY KEY (symbol, timestamp)
           )"""
    )
    yield c
    c.close()


# ── Migration tests ──


def test_migrate_creates_table_if_not_exists(conn):
    migrate_current_prices_schema(conn)

    columns = {
        row[1]: row[2] for row in conn.execute("PRAGMA table_info(current_prices)").fetchall()
    }

    assert "symbol" in columns
    assert "base_currency" in columns
    assert "price" in columns
    assert "updated_at" in columns


def test_migrate_handles_old_schema(conn):
    conn.execute(
        """CREATE TABLE current_prices (
               symbol TEXT PRIMARY KEY,
               price REAL,
               updated_at REAL
           )"""
    )
    conn.execute(
        "INSERT INTO current_prices (symbol, price, updated_at) VALUES (?, ?, ?)",
        ("BTC", 50000.0, time.time()),
    )

    migrate_current_prices_schema(conn)

    row = conn.execute(
        "SELECT symbol, base_currency, price FROM current_prices WHERE symbol = ?",
        ("BTC",),
    ).fetchone()
    assert row is not None
    assert row[1] == "USDT"
    assert row[2] == 50000.0


def test_migrate_preserves_base_currency_if_present(conn):
    conn.execute(
        """CREATE TABLE current_prices (
               symbol TEXT,
               base_currency TEXT,
               price REAL,
               updated_at REAL,
               PRIMARY KEY (symbol, base_currency)
           )"""
    )
    conn.execute(
        "INSERT INTO current_prices VALUES (?, ?, ?, ?)",
        ("ETH", "BTC", 0.05, time.time()),
    )

    migrate_current_prices_schema(conn)

    row = conn.execute(
        "SELECT symbol, base_currency, price FROM current_prices WHERE symbol = ?",
        ("ETH",),
    ).fetchone()
    assert row is not None
    assert row[0] == "ETH"
    assert row[1] == "BTC"
    assert row[2] == 0.05


def test_migrate_idempotent(conn):
    migrate_current_prices_schema(conn)
    migrate_current_prices_schema(conn)

    columns = {row[1] for row in conn.execute("PRAGMA table_info(current_prices)").fetchall()}
    assert "base_currency" in columns


# ── Current price cache tests ──


def test_get_cached_current_price_returns_price(conn):
    migrate_current_prices_schema(conn)
    upsert_current_price(conn, "BTC", "USDT", 50000.0, updated_at=time.time())

    price = get_cached_current_price(conn, "BTC", "USDT")
    assert price == 50000.0


def test_get_cached_current_price_returns_none_for_missing(conn):
    migrate_current_prices_schema(conn)
    price = get_cached_current_price(conn, "NONEXIST", "USDT")
    assert price is None


def test_get_cached_current_price_returns_none_when_expired(conn):
    migrate_current_prices_schema(conn)
    old_ts = time.time() - 4000  # older than default 3600s
    upsert_current_price(conn, "BTC", "USDT", 50000.0, updated_at=old_ts)

    price = get_cached_current_price(conn, "BTC", "USDT")
    assert price is None


# ── History freshness tests ──


def test_is_history_stale_returns_true_for_empty(conn):
    assert is_history_stale(conn, "BTC/USDT", min_candles=10, max_age_days=2)


def test_is_history_stale_returns_false_with_recent_data(conn):
    migrate_current_prices_schema(conn)
    now_ms = int(time.time() * 1000)
    store_prices(
        conn,
        "BTC/USDT",
        [(now_ms - i * 86400_000, 100, 110, 90, 105, 1000) for i in range(20, -1, -1)],
    )
    assert not is_history_stale(conn, "BTC/USDT", min_candles=10, max_age_days=2)


def test_is_history_stale_returns_true_when_too_few_candles(conn):
    migrate_current_prices_schema(conn)
    now_ms = int(time.time() * 1000)
    store_prices(conn, "BTC/USDT", [(now_ms, 100, 110, 90, 105, 1000)])
    assert is_history_stale(conn, "BTC/USDT", min_candles=100, max_age_days=2)


def test_is_history_stale_returns_true_when_data_old(conn):
    migrate_current_prices_schema(conn)
    old_ts = int(time.time() * 1000) - 5 * 86400_000
    store_prices(
        conn,
        "BTC/USDT",
        [(old_ts - i * 86400_000, 100, 110, 90, 105, 1000) for i in range(200)],
    )
    assert is_history_stale(conn, "BTC/USDT", min_candles=10, max_age_days=2)


# ── Global latest history date tests ──


def test_get_global_latest_history_date_returns_none_when_empty(conn):
    migrate_current_prices_schema(conn)
    assert get_global_latest_history_date(conn, ["BTC"], "USDT") is None


def test_get_global_latest_history_date_returns_min_dates(conn):
    migrate_current_prices_schema(conn)
    base_ts = int(time.time() * 1000)
    for coin, offset in [("BTC", 0), ("ETH", -86400_000)]:
        store_prices(
            conn,
            f"{coin}/USDT",
            [(base_ts + offset, 100, 110, 90, 105, 1000)],
        )

    dt = get_global_latest_history_date(conn, ["BTC", "ETH"], "USDT")
    assert dt is not None
    expected_ts = (base_ts - 86400_000) // 1000
    assert int(dt.timestamp()) == expected_ts


# ── get_history_age_days tests ──


def test_get_history_age_days_returns_none_for_none():
    assert get_history_age_days(None) is None


def test_get_history_age_days_returns_non_negative():
    from datetime import datetime

    dt = datetime.now()
    assert get_history_age_days(dt) == 0

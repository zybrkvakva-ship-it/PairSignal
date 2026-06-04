import sqlite3
from datetime import datetime

from portfolio_monitor.db import (
    coin_history_stats_to_row,
    delete_coin_data,
    format_bytes,
    get_all_coin_history_stats,
    get_coin_history_stats,
    ts_to_date_label,
)


def make_conn():
    conn = sqlite3.connect(":memory:")

    conn.execute(
        """
        CREATE TABLE prices (
            symbol TEXT NOT NULL,
            timestamp INTEGER NOT NULL,
            open REAL,
            high REAL,
            low REAL,
            close REAL,
            volume REAL,
            PRIMARY KEY (symbol, timestamp)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE current_prices (
            symbol TEXT NOT NULL,
            base_currency TEXT NOT NULL,
            price REAL NOT NULL,
            updated_at REAL NOT NULL,
            PRIMARY KEY (symbol, base_currency)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE coin_icons (
            symbol TEXT PRIMARY KEY,
            url TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def insert_candle(conn, symbol, ts):
    conn.execute(
        """
        INSERT INTO prices
        (symbol, timestamp, open, high, low, close, volume)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (symbol, ts, 1, 1, 1, 1, 1),
    )


def test_format_bytes():
    assert format_bytes(0) == "0 B"
    assert format_bytes(100) == "100 B"
    assert format_bytes(1024) == "1.0 KB"
    assert format_bytes(1024 * 1024) == "1.0 MB"


def test_ts_to_date_label_none():
    assert ts_to_date_label(None) == "—"


def test_ts_to_date_label_formats_date():
    ts = int(datetime(2024, 1, 2).timestamp() * 1000)

    assert ts_to_date_label(ts) == "2024-01-02"


def test_get_coin_history_stats_missing():
    conn = make_conn()

    stats = get_coin_history_stats(
        conn,
        coin="ETH",
        base_currency="USDT",
        min_candles=1,
        max_age_days=2,
    )

    assert stats.coin == "ETH"
    assert stats.symbol == "ETH/USDT"
    assert stats.candles == 0
    assert stats.first_ts is None
    assert stats.latest_ts is None
    assert stats.is_stale


def test_get_coin_history_stats_values():
    conn = make_conn()

    insert_candle(conn, "ETH/USDT", 1000)
    insert_candle(conn, "ETH/USDT", 2000)
    conn.commit()

    stats = get_coin_history_stats(
        conn,
        coin="ETH",
        base_currency="USDT",
        min_candles=1,
        max_age_days=10_000,
    )

    assert stats.candles == 2
    assert stats.first_ts == 1000
    assert stats.latest_ts == 2000


def test_get_all_coin_history_stats():
    conn = make_conn()

    insert_candle(conn, "ETH/USDT", 1000)
    insert_candle(conn, "SOL/USDT", 2000)
    conn.commit()

    stats = get_all_coin_history_stats(
        conn,
        coins=["ETH", "SOL"],
        base_currency="USDT",
        min_candles=1,
        max_age_days=10_000,
    )

    assert [row.coin for row in stats] == ["ETH", "SOL"]


def test_coin_history_stats_to_row():
    conn = make_conn()

    insert_candle(conn, "ETH/USDT", 1000)
    conn.commit()

    stats = get_coin_history_stats(
        conn,
        coin="ETH",
        base_currency="USDT",
        min_candles=1,
        max_age_days=10_000,
    )

    row = coin_history_stats_to_row(stats)

    assert row["Монета"] == "ETH"
    assert row["Пара"] == "ETH/USDT"
    assert row["Свечей"] == 1
    assert row["Статус"] in {"ok", "stale"}


def test_delete_coin_data_deletes_history_and_current_price():
    conn = make_conn()

    insert_candle(conn, "ETH/USDT", 1000)
    conn.execute(
        """
        INSERT INTO current_prices
        (symbol, base_currency, price, updated_at)
        VALUES (?, ?, ?, ?)
        """,
        ("ETH", "USDT", 3000, 123),
    )
    conn.commit()

    deleted = delete_coin_data(
        conn,
        coin="ETH",
        base_currency="USDT",
    )

    assert deleted == {
        "history_rows": 1,
        "current_price_rows": 1,
    }

    assert conn.execute("SELECT COUNT(*) FROM prices").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM current_prices").fetchone()[0] == 0

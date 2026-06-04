import sqlite3

from portfolio_monitor.db import count_cached
from portfolio_monitor.exchanges import (
    FetchStatus,
    classify_exchange_exception,
    fetch_all_histories,
    fetch_current_price_with_diagnostics,
    fetch_current_prices,
    fetch_history_from_exchange,
)
from portfolio_monitor.paths import DAY_MS


def make_prices_table(conn):
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS prices (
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
    conn.commit()


class MockExchange:
    def __init__(
        self,
        now_ms=100 * DAY_MS,
        candles=None,
        ticker_price=None,
        ohlcv_error=None,
        ticker_error=None,
    ):
        self.now_ms = now_ms
        self.candles = candles if candles is not None else []
        self.ticker_price = ticker_price
        self.ohlcv_error = ohlcv_error
        self.ticker_error = ticker_error
        self.ohlcv_calls = []
        self.ticker_calls = []

    def milliseconds(self):
        return self.now_ms

    def fetch_ohlcv(self, symbol, timeframe="1d", since=None, limit=None):
        self.ohlcv_calls.append(
            {
                "symbol": symbol,
                "timeframe": timeframe,
                "since": since,
                "limit": limit,
            }
        )

        if self.ohlcv_error:
            raise self.ohlcv_error

        if since is None:
            return self.candles

        return [row for row in self.candles if row[0] >= since]

    def fetch_ticker(self, symbol):
        self.ticker_calls.append(symbol)

        if self.ticker_error:
            raise self.ticker_error

        return {"last": self.ticker_price}


def candle(ts, close=1.0):
    return [ts, close, close, close, close, 100.0]


def test_classify_not_listed_exception():
    exc = Exception("binance does not have market symbol ABC/USDT")

    status, message = classify_exchange_exception(exc)

    assert status == FetchStatus.NOT_LISTED
    assert "ABC/USDT" in message


def test_fetch_history_from_exchange_stores_candles():
    conn = sqlite3.connect(":memory:")
    make_prices_table(conn)

    now = 100 * DAY_MS
    candles = [
        candle(now - 2 * DAY_MS, 10),
        candle(now - DAY_MS, 11),
    ]

    exchange = MockExchange(now_ms=now, candles=candles)

    result = fetch_history_from_exchange(
        exchange=exchange,
        conn=conn,
        symbol="ETH/USDT",
        days=10,
        exchange_name="mock",
        force=True,
    )

    assert result.status == FetchStatus.OK
    assert result.fetched_count == 2
    assert count_cached(conn, "ETH/USDT") == 2


def test_fetch_history_from_exchange_returns_empty_response():
    conn = sqlite3.connect(":memory:")
    make_prices_table(conn)

    exchange = MockExchange(now_ms=100 * DAY_MS, candles=[])

    result = fetch_history_from_exchange(
        exchange=exchange,
        conn=conn,
        symbol="ETH/USDT",
        days=10,
        exchange_name="mock",
        force=True,
    )

    assert result.status == FetchStatus.EMPTY_RESPONSE
    assert result.cached_after == 0


def test_fetch_history_from_exchange_returns_cache_hit_when_fresh():
    conn = sqlite3.connect(":memory:")
    make_prices_table(conn)

    now = 100 * DAY_MS

    rows = [("BTC/USDT", now - i * DAY_MS, 1, 1, 1, 1, 1) for i in range(120)]

    conn.executemany(
        """
        INSERT INTO prices
        (symbol, timestamp, open, high, low, close, volume)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()

    exchange = MockExchange(now_ms=now, candles=[])

    result = fetch_history_from_exchange(
        exchange=exchange,
        conn=conn,
        symbol="BTC/USDT",
        days=100,
        exchange_name="mock",
        force=False,
        min_candles=100,
        max_age_days=2,
    )

    assert result.status == FetchStatus.CACHE_HIT
    assert len(exchange.ohlcv_calls) == 0


def test_fetch_all_histories_falls_back_to_second_exchange():
    conn = sqlite3.connect(":memory:")
    make_prices_table(conn)

    now = 100 * DAY_MS

    bad_exchange = MockExchange(
        now_ms=now,
        ohlcv_error=Exception("binance does not have market symbol ABC/USDT"),
    )
    good_exchange = MockExchange(
        now_ms=now,
        candles=[
            candle(now - 2 * DAY_MS, 1),
            candle(now - DAY_MS, 2),
        ],
    )

    config = {
        "coins": ["ABC"],
        "considered": [],
        "base_currency": "USDT",
    }

    result = fetch_all_histories(
        config=config,
        conn=conn,
        exchanges={
            "bad": bad_exchange,
            "good": good_exchange,
        },
        lookback=10,
        exchange_order=["bad", "good"],
        force=True,
        coins=["ABC"],
    )

    statuses = [attempt.status for attempt in result.attempts]

    assert statuses == [FetchStatus.NOT_LISTED, FetchStatus.OK]
    assert count_cached(conn, "ABC/USDT") == 2


def test_fetch_current_prices_returns_first_valid_price():
    exchanges = {
        "empty": MockExchange(ticker_price=None),
        "good": MockExchange(ticker_price=3000.0),
    }

    result = fetch_current_prices(
        exchanges=exchanges,
        coins=["ETH"],
        base="USDT",
        exchange_order=["empty", "good"],
    )

    assert result == {"ETH": 3000.0}


def test_fetch_current_price_with_diagnostics_success():
    exchanges = {
        "mock": MockExchange(ticker_price=150.0),
    }

    result = fetch_current_price_with_diagnostics(
        exchanges=exchanges,
        coin="SOL",
        base="USDT",
        exchange_order=["mock"],
    )

    assert result.status == FetchStatus.OK
    assert result.price == 150.0
    assert result.exchange == "mock"


def test_fetch_current_price_with_diagnostics_not_listed():
    exchanges = {
        "mock": MockExchange(ticker_error=Exception("mock does not have market symbol NOPE/USDT")),
    }

    result = fetch_current_price_with_diagnostics(
        exchanges=exchanges,
        coin="NOPE",
        base="USDT",
        exchange_order=["mock"],
    )

    assert result.status == FetchStatus.NOT_LISTED
    assert result.price is None

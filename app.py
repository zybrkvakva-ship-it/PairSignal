#!/usr/bin/env python3
"""
Portfolio Ratio Monitor — веб-дашборд.

Версия: 2.0

Запуск:
  streamlit run app.py
"""

from __future__ import annotations

VERSION = "2.0"

import sqlite3
import time
import urllib.parse
from datetime import datetime
from pathlib import Path

import ccxt
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import requests
import streamlit as st
import yaml

# ────────────────────────────────────────────────────────────────
# Config
# ────────────────────────────────────────────────────────────────

DEFAULT_CONFIG: dict = {
    "exchanges": ["binance", "bitget"],
    "coins": ["BTC", "ETH", "SOL", "BNB"],
    "considered": [],
    "base_currency": "USDT",
    "lookback_days": 365,
    "oversold_percentile": 10,
    "overbought_percentile": 90,
}

_ROOT = Path(__file__).resolve().parent
DATA_DIR = _ROOT / "data"
CONFIG_PATH = DATA_DIR / "config.yaml"
DB_PATH = DATA_DIR / "prices.db"
DAY_MS = 86_400_000
MAX_WINDOW = 1095


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        CONFIG_PATH.write_text(yaml.dump(DEFAULT_CONFIG, default_flow_style=False))
        print(f"Created default config at {CONFIG_PATH}")
        print("Edit it with your coins and run again.")
        exit(0)
    return yaml.safe_load(CONFIG_PATH.read_text())


def add_coin(symbol: str) -> bool:
    config = load_config()
    symbol = symbol.upper().strip()
    if symbol in config["coins"]:
        return False
    config["coins"].append(symbol)
    CONFIG_PATH.write_text(yaml.dump(config, default_flow_style=False))
    return True


def remove_coin(symbol: str) -> bool:
    config = load_config()
    symbol = symbol.upper().strip()
    if symbol not in config["coins"]:
        return False
    config["coins"].remove(symbol)
    CONFIG_PATH.write_text(yaml.dump(config, default_flow_style=False))
    return True


def add_considered(symbol: str) -> bool:
    config = load_config()
    symbol = symbol.upper().strip()
    considered = config.setdefault("considered", [])
    if symbol in considered:
        return False
    considered.append(symbol)
    CONFIG_PATH.write_text(yaml.dump(config, default_flow_style=False))
    return True


def remove_considered(symbol: str) -> bool:
    config = load_config()
    symbol = symbol.upper().strip()
    considered = config.get("considered", [])
    if symbol not in considered:
        return False
    considered.remove(symbol)
    CONFIG_PATH.write_text(yaml.dump(config, default_flow_style=False))
    return True


def to_portfolio(symbol: str) -> bool:
    config = load_config()
    symbol = symbol.upper().strip()
    considered = config.get("considered", [])
    if symbol not in considered:
        return False
    if symbol not in config["coins"]:
        config["coins"].append(symbol)
    considered.remove(symbol)
    CONFIG_PATH.write_text(yaml.dump(config, default_flow_style=False))
    return True


def get_exchange(name: str = "binance") -> ccxt.Exchange:
    ex_class = getattr(ccxt, name, None)
    if ex_class is None:
        raise ValueError(f"Unknown exchange: {name}")
    return ex_class({"enableRateLimit": True})


# ────────────────────────────────────────────────────────────────
# Database
# ────────────────────────────────────────────────────────────────


def init_db() -> sqlite3.Connection:
    DATA_DIR.mkdir(exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.execute(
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
    conn.execute(
        """CREATE TABLE IF NOT EXISTS current_prices (
               symbol TEXT PRIMARY KEY,
               price  REAL NOT NULL,
               updated_at REAL NOT NULL
           )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS coin_icons (
               symbol TEXT PRIMARY KEY,
               url TEXT NOT NULL
           )"""
    )
    # Migration: add columns if they don't exist (old schema had only close)
    for col in ["open", "high", "low", "volume"]:
        try:
            conn.execute(f"ALTER TABLE prices ADD COLUMN {col} REAL")
        except sqlite3.OperationalError:
            pass
    conn.commit()
    return conn


def store_prices(conn: sqlite3.Connection, symbol: str, ohlcv: list) -> None:
    conn.executemany(
        "INSERT OR REPLACE INTO prices "
        "(symbol, timestamp, open, high, low, close, volume) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(symbol, ts, o, h, l, c, v) for ts, o, h, l, c, v in ohlcv],
    )
    conn.commit()


def count_cached(conn: sqlite3.Connection, symbol: str) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM prices WHERE symbol = ?", (symbol,)
    ).fetchone()
    return row[0] if row else 0


def load_histories_with_dates(
    conn: sqlite3.Connection, coins: list[str], base: str
) -> tuple:
    closes: dict[str, list[float]] = {}
    timestamps: dict[str, list[int]] = {}
    for coin in coins:
        symbol = f"{coin}/{base}"
        rows = conn.execute(
            "SELECT timestamp, close FROM prices WHERE symbol = ? ORDER BY timestamp",
            (symbol,),
        ).fetchall()
        if rows:
            ts, vals = zip(*rows)
            filtered = [(t, v) for t, v in zip(ts, vals) if v is not None]
            if filtered:
                timestamps[coin], closes[coin] = zip(*filtered)
    return closes, timestamps


def load_ohlcv(
    conn: sqlite3.Connection, coins: list[str], base: str
) -> dict:
    ohlcv = {}
    for coin in coins:
        symbol = f"{coin}/{base}"
        rows = conn.execute(
            "SELECT timestamp, open, high, low, close FROM prices WHERE symbol = ? ORDER BY timestamp",
            (symbol,),
        ).fetchall()
        if rows:
            ts, op, hi, lo, cl = zip(*rows)
            ohlcv[coin] = (list(ts), list(op), list(hi), list(lo), list(cl))
    return ohlcv


def fetch_history(
    exchange: ccxt.Exchange,
    conn: sqlite3.Connection,
    symbol: str,
    days: int,
    ex_name: str = "binance",
) -> None:
    now = exchange.milliseconds()
    since = now - days * DAY_MS

    max_row = conn.execute(
        "SELECT MAX(timestamp) FROM prices WHERE symbol = ?", (symbol,)
    ).fetchone()
    min_row = conn.execute(
        "SELECT MIN(timestamp) FROM prices WHERE symbol = ?", (symbol,)
    ).fetchone()

    if max_row and max_row[0] and min_row and min_row[0]:
        if min_row[0] > since + DAY_MS:
            print(f"  [db] {symbol}: очищаю устаревшие данные (мин={min_row[0]} > запрос={since})")
            conn.execute("DELETE FROM prices WHERE symbol = ?", (symbol,))
            conn.commit()
        else:
            since = max(since, max_row[0] + DAY_MS)

    if since >= now:
        print(f"  [db] {symbol}: данных достаточно, {ex_name} не трогаю")
        return
    print(f"  [{ex_name}] {symbol}: запрашиваю OHLCV за {days} дней...")
    all_candles: list = []
    while since < now:
        candles = exchange.fetch_ohlcv(symbol, "1d", since=since, limit=1000)
        if not candles:
            break
        all_candles.extend(candles)
        since = candles[-1][0] + DAY_MS
    if not all_candles:
        print(f"  [{ex_name}] {symbol}: пустой ответ, пробую без since...")
        candles = exchange.fetch_ohlcv(symbol, "1d", limit=1000)
        if candles:
            all_candles.extend(candles)
    if all_candles:
        store_prices(conn, symbol, all_candles)


def _load_update(msg: str, pct: float = 0) -> None:
    s = st.session_state.get("_load_status")
    p = st.session_state.get("_load_progress")
    if s is not None:
        s.markdown(msg)
    if p is not None:
        p.progress(min(pct, 1.0))


def fetch_all_histories(
    config: dict,
    conn: sqlite3.Connection,
    exchanges: dict[str, ccxt.Exchange],
    lookback: int,
    exchange_order: list[str],
    force: bool = False,
    log=lambda msg: None,
    coins: list[str] | None = None,
) -> None:
    if coins is None:
        coins = config["coins"]
    base = config["base_currency"]
    print(f"[core] fetch_all_histories: {len(coins)} монет, окно={lookback}д, force={force}")
    n = len(coins)
    for i, coin in enumerate(coins):
        symbol = f"{coin}/{base}"
        _load_update(f"⏳ {symbol} — проверка кэша…", (i + 0.5) / n)
        fetched = False
        for ex_name in exchange_order:
            ex = exchanges[ex_name]
            try:
                cached = count_cached(conn, symbol)
                if cached > 0:
                    print(f"  {symbol}: {cached} свечей в SQLite")
                if cached < max(lookback * 0.8, 10) or force:
                    _load_update(f"📥 {symbol} — загрузка с {ex_name}…", (i + 0.5) / n)
                    log(f"Fetching {symbol} ({lookback}d) from {ex_name}...")
                    fetch_history(ex, conn, symbol, lookback, ex_name)
                    new_cached = count_cached(conn, symbol)
                    if new_cached <= cached:
                        print(f"  {symbol}: {ex_name} не дал данных, пробую след...")
                        continue
                fetched = True
                final_cached = count_cached(conn, symbol)
                _load_update(f"✅ {symbol} — {max(final_cached, 1)} свечей", (i + 1) / n)
                break
            except Exception as exc:
                err = str(exc)
                if "does not have market symbol" in err or "not found" in err.lower():
                    print(f"  {symbol}: нет на {ex_name}, пробую след...")
                    continue
                _load_update(f"⚠️ {symbol} ошибка на {ex_name}: {exc}", (i + 0.5) / n)
                log(f"Error {symbol} on {ex_name}: {exc}")
                print(f"  [err] {symbol} ({ex_name}): {exc}")
                continue
        if not fetched:
            _load_update(f"❌ {symbol} — нет ни на одной бирже", (i + 1) / n)
            log(f"Error {symbol}: не найден ни на одной бирже")
            print(f"  [err] {symbol}: нет ни на одной бирже из {exchange_order}")


def fetch_one_coin(coin: str) -> None:
    config = load_config()
    conn = init_db()
    ex_order = config.get("exchanges", ["binance"])
    exchanges = {name: get_exchange(name) for name in ex_order}
    base = config["base_currency"]
    symbol = f"{coin}/{base}"
    for ex_name in ex_order:
        try:
            fetch_history(exchanges[ex_name], conn, symbol, MAX_WINDOW, ex_name)
            rows = conn.execute("SELECT COUNT(*) FROM prices WHERE symbol=?", (symbol,)).fetchone()[0]
            if rows > 0:
                break
        except Exception as e:
            print(f"  [fetch_one_coin] {symbol} on {ex_name}: {e}")
            continue
    now = time.time()
    for ex_name in ex_order:
        try:
            ticker = exchanges[ex_name].fetch_ticker(symbol)
            price = ticker["last"]
            if price and price > 0:
                conn.execute(
                    "INSERT OR REPLACE INTO current_prices (symbol, price, updated_at) VALUES (?, ?, ?)",
                    (coin, price, now),
                )
                conn.commit()
                break
        except Exception as e:
            print(f"  [fetch_one_coin] price {symbol} on {ex_name}: {e}")
            continue
    conn.close()


def do_load(force: bool) -> None:
    """Load data: fetch from exchanges, write to SQLite."""
    config = load_config()
    conn = init_db()
    exchange_order = config.get("exchanges", ["binance"])
    exchanges = {name: get_exchange(name) for name in exchange_order}
    coins = list(dict.fromkeys(
        config["coins"] + config.get("considered", [])
    ))
    base = config["base_currency"]
    fetch_all_histories(config, conn, exchanges, MAX_WINDOW, exchange_order, force, coins=coins)
    conn.close()


def _migrate_null_ohlc(config: dict) -> None:
    conn = init_db()
    base = config["base_currency"]
    for coin in config["coins"] + config.get("considered", []):
        symbol = f"{coin}/{base}"
        nulls = conn.execute(
            "SELECT COUNT(*) FROM prices WHERE symbol = ? AND open IS NULL",
            (symbol,),
        ).fetchone()[0]
        if nulls:
            print(f"  [migrate] {symbol}: удаляю {nulls} строк без OHLC")
            conn.execute("DELETE FROM prices WHERE symbol = ? AND open IS NULL", (symbol,))
    conn.commit()
    conn.close()


def _needs_fetch() -> bool:
    config = load_config()
    conn = init_db()
    coins = config["coins"] + config.get("considered", [])
    base = config["base_currency"]
    total = 0
    for coin in coins:
        total += count_cached(conn, f"{coin}/{base}")
    conn.close()
    return total < len(coins) * 100


def load_current_prices(
    conn: sqlite3.Connection, _exchanges, _exchange_order, _coins_tuple, _base
) -> tuple:
    """Returns (prices_dict, was_live)."""
    now = time.time()
    coins = list(_coins_tuple)
    result: dict = {}
    need_fetch: list = []
    for coin in coins:
        row = conn.execute(
            "SELECT price, updated_at FROM current_prices WHERE symbol=?",
            (coin,),
        ).fetchone()
        if row and (now - row[1]) < 3600:
            result[coin] = row[0]
        else:
            need_fetch.append(coin)
    live_updated = False
    if need_fetch:
        fresh = fetch_current_prices(_exchanges, need_fetch, _base, _exchange_order)
        if fresh:
            live_updated = True
            for coin, price in fresh.items():
                result[coin] = price
                conn.execute(
                    "INSERT OR REPLACE INTO current_prices (symbol, price, updated_at) VALUES (?, ?, ?)",
                    (coin, price, now),
                )
            conn.commit()
    return result, live_updated


def fetch_current_prices(exchanges, coins, base, exchange_order) -> dict:
    result = {}
    for coin in coins:
        symbol = f"{coin}/{base}"
        for ex_name in exchange_order:
            ex = exchanges.get(ex_name)
            if not ex:
                continue
            try:
                ticker = ex.fetch_ticker(symbol)
                price = ticker.get("last")
                if price and price > 0:
                    result[coin] = price
                    break
            except Exception:
                continue
    return result




def get_ohlcv_ratio(
    c1: str, c2: str, ohlcv: dict
) -> tuple:
    """Return (dates, open_ratios, high_ratios, low_ratios, close_ratios)."""
    d1 = ohlcv.get(c1)
    d2 = ohlcv.get(c2)
    if not d1 or not d2:
        return [], [], [], [], []
    t1, o1, h1, l1, c1_vals = d1
    t2, o2, h2, l2, c2_vals = d2
    ts1 = dict(zip(t1, range(len(t1))))
    ts2 = dict(zip(t2, range(len(t2))))
    common = sorted(set(t1) & set(t2))
    if len(common) < 2:
        return [], [], [], [], []
    dates = [datetime.fromtimestamp(ts / 1000) for ts in common]
    opens = []
    highs = []
    lows = []
    closes = []
    for ts in common:
        i, j = ts1[ts], ts2[ts]
        if not (o2[j] and h2[j] and l2[j] and c2_vals[j]):
            continue
        opens.append(o1[i] / o2[j])
        highs.append(h1[i] / h2[j])
        lows.append(l1[i] / l2[j])
        closes.append(c1_vals[i] / c2_vals[j])
    o_arr = np.array(opens)
    h_arr = np.array(highs)
    l_arr = np.array(lows)
    c_arr = np.array(closes)

    def _mask(arr):
        q1, q3 = np.percentile(arr, [25, 75])
        iqr = q3 - q1
        if iqr == 0:
            return np.ones(len(arr), dtype=bool)
        return (arr >= q1 - 1.5 * iqr) & (arr <= q3 + 1.5 * iqr)

    mask = _mask(o_arr) & _mask(h_arr) & _mask(l_arr) & _mask(c_arr)
    dates = [d for d, m in zip(dates, mask) if m]
    opens = [o for o, m in zip(opens, mask) if m]
    highs = [h for h, m in zip(highs, mask) if m]
    lows = [l for l, m in zip(lows, mask) if m]
    closes = [c for c, m in zip(closes, mask) if m]
    return dates, opens, highs, lows, closes


# ────────────────────────────────────────────────────────────────
# Plotly chart
# ────────────────────────────────────────────────────────────────


def make_candle_chart(
    dates: list,
    opens: list,
    highs: list,
    lows: list,
    closes: list,
    lo: float,
    hi: float,
    median: float,
    current: float,
    c1: str,
    c2: str,
) -> go.Figure:
    r_min, r_max = min(lows), max(highs)
    y_pad = (r_max - r_min) * 0.05 or r_min * 0.02

    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True,
        row_heights=[0.7, 0.3], vertical_spacing=0.04,
    )

    # Candlesticks
    fig.add_trace(
        go.Candlestick(
            x=dates, open=opens, high=highs, low=lows, close=closes,
            name=f"{c1}/{c2}",
            increasing_line_color="#22c55e",
            decreasing_line_color="#ef4444",
        ),
        row=1, col=1,
    )

    # Median line
    fig.add_hline(
        y=median, line_dash="dot", line_color="#94a3b8", opacity=0.6,
        annotation_text="Медиана",
        row=1,
    )

    # Overbought zone
    fig.add_hrect(
        y0=hi, y1=r_max + y_pad, fillcolor="red", opacity=0.08,
        line_width=0,
        annotation_text=f"Перекуплено (hi {hi:.4f})",
        annotation_position="top left",
        row=1,
    )
    fig.add_hline(
        y=hi, line_dash="dash", line_color="#ef4444", opacity=0.7,
        annotation_text=f"Hi({st.session_state.get('hi_pct', 90)}%)",
        row=1,
    )

    # Oversold zone
    fig.add_hrect(
        y0=r_min - y_pad, y1=lo, fillcolor="green", opacity=0.08,
        line_width=0,
        annotation_text=f"Перепродано (lo {lo:.4f})",
        annotation_position="bottom left",
        row=1,
    )
    fig.add_hline(
        y=lo, line_dash="dash", line_color="#22c55e", opacity=0.7,
        annotation_text=f"Lo({st.session_state.get('lo_pct', 10)}%)",
        row=1,
    )

    # Current ratio marker
    if dates:
        fig.add_trace(
            go.Scatter(
                x=[dates[-1]],
                y=[current],
                mode="markers",
                marker=dict(size=10, color="#fbbf24", symbol="star"),
                name=f"{current:.4f}",
            ),
            row=1, col=1,
        )

    # ── RSI subchart ──
    closes_arr = np.array(closes, dtype=float)
    rsi_vals = _rsi_series(closes_arr)
    if rsi_vals is not None:
        fig.add_trace(
            go.Scatter(
                x=dates, y=rsi_vals,
                mode="lines",
                line=dict(color="#a78bfa", width=1.5),
                name=f"RSI(14)",
            ),
            row=2, col=1,
        )
        # Overbought zone (70-100)
        fig.add_hrect(
            y0=70, y1=100, fillcolor="red", opacity=0.08,
            line_width=0, row=2,
        )
        # Oversold zone (0-30)
        fig.add_hrect(
            y0=0, y1=30, fillcolor="green", opacity=0.08,
            line_width=0, row=2,
        )
        # Overbought line
        fig.add_hline(
            y=70, line_dash="dash", line_color="#ef4444", opacity=0.5,
            row=2,
        )
        # Oversold line
        fig.add_hline(
            y=30, line_dash="dash", line_color="#22c55e", opacity=0.5,
            row=2,
        )
        # Middle line
        fig.add_hline(
            y=50, line_dash="dot", line_color="#6b7280", opacity=0.3,
            row=2,
        )
        # Current RSI marker
        if not np.isnan(rsi_vals[-1]):
            fig.add_trace(
                go.Scatter(
                    x=[dates[-1]],
                    y=[rsi_vals[-1]],
                    mode="markers",
                    marker=dict(size=8, color="#fbbf24", symbol="star"),
                    name=f"RSI {rsi_vals[-1]:.1f}",
                ),
                row=2, col=1,
            )

    fig.update_layout(
        title=f"{c1} / {c2}",
        xaxis_rangeslider_visible=False,
        xaxis_title="",
        yaxis_title=f"{c1}/{c2}",
        yaxis2_title="RSI",
        template="plotly_dark",
        hovermode="x unified",
        height=600,
        margin=dict(l=40, r=16, t=50, b=20),
        font=dict(color="#f6f6f5"),
        paper_bgcolor="#020101",
        plot_bgcolor="#020101",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )

    # RSI y-axis range
    fig.update_yaxes(range=[0, 100], row=2, col=1)

    return fig


# ────────────────────────────────────────────────────────────────
# Token icons
# ────────────────────────────────────────────────────────────────

ICON_BASE = "https://cdn.jsdelivr.net/gh/spothq/cryptocurrency-icons@master/svg/color"

_CDN_SYMBOLS = {"btc", "eth", "sol", "bnb", "avax", "dot", "link", "atom", "usdt", "usdc", "dai", "matic", "uni", "xrp", "ada", "doge", "trx", "ltc"}

ICON_COLORS = {
    "BTC": "#f7931a", "ETH": "#627eea", "SOL": "#9945ff", "BNB": "#f0b90b",
    "ARB": "#2d374b", "OP": "#ff0420", "AVAX": "#e84142", "DOT": "#e6007a",
    "LINK": "#375bd2", "ATOM": "#2e3148", "USDT": "#26a17b", "USDC": "#2775ca",
    "DAI": "#f5ac37", "MATIC": "#8247e5", "UNI": "#ff007a", "APE": "#024d8c",
    "BTC.B": "#f7931a", "ADA": "#0033ad", "XRP": "#23292f",
    "JUP": "#3b82f6", "LINEA": "#121212", "EIGEN": "#5c6bc0", "STRK": "#0c0c0c",
    "MET": "#f59e0b", "ZK": "#2563eb", "GWEI": "#06b6d4", "XCH": "#22c55e",
    "NOT": "#f97316", "PYTH": "#6366f1", "MEME": "#ec4899", "TIA": "#8b5cf6",
    "APT": "#22c55e", "S": "#f59e0b", "AZTEC": "#8b5cf6", "W": "#3b82f6",
    "ALT": "#6366f1", "XAI": "#ef4444", "SKR": "#14b8a6",
}

FALLBACK_COLORS = ["#6b7280", "#8b5cf6", "#ec4899", "#f59e0b", "#22c55e", "#3b82f6"]

def _icon_svg_url(symbol: str, size: int) -> str:
    letter = symbol[0].upper()
    color = ICON_COLORS.get(symbol.upper(), FALLBACK_COLORS[hash(symbol) % len(FALLBACK_COLORS)])
    w, h = size, size
    font_sz = max(size // 2, 9)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
        f'<circle cx="{w//2}" cy="{h//2}" r="{w//2}" fill="{color}"/>'
        f'<text x="{w//2}" y="{h//2}" text-anchor="middle" dy=".35em" '
        f'font-size="{font_sz}" fill="white" font-weight="bold">{letter}</text></svg>'
    )
    return f"data:image/svg+xml,{urllib.parse.quote(svg)}"


def icon(symbol: str, size: int = 18) -> str:
    cg_url = st.session_state.get("_cg_icons", {}).get(symbol.upper())
    if cg_url:
        src = cg_url
    elif symbol.lower() in _CDN_SYMBOLS:
        src = f"{ICON_BASE}/{symbol.lower()}.svg"
    else:
        src = _icon_svg_url(symbol, size)
    return (
        f'<img src="{src}" '
        f'width="{size}" height="{size}" '
        f'style="vertical-align: middle; margin-right: 4px; display: inline-block;">'
    )


def icon_md(symbol: str, size: int = 18) -> str:
    return f"{icon(symbol, size)}{symbol}"


def coin_list_md(coins: list[str]) -> str:
    return "  \n".join(icon_md(c, 22) for c in coins)


CG_IDS: dict[str, str] = {
    "ETH": "ethereum",
    "SOL": "solana",
    "ARB": "arbitrum",
    "OP": "optimism",
    "DOT": "polkadot",
    "ATOM": "cosmos",
    "JUP": "jupiter-exchange-solana",
    "LINEA": "linea",
    "EIGEN": "eigenlayer",
    "STRK": "starknet",
    "MET": "meteora",
    "ZK": "zksync",
    "GWEI": "ethgas-2",
    "XCH": "chia",
    "NOT": "notcoin",
    "PYTH": "pyth-network",
    "TIA": "celestia",
    "APT": "aptos",
    "S": "sonic-3",
    "AZTEC": "aztec",
    "W": "wormhole",
    "ALT": "altlayer",
    "SKR": "seeker",
    "MEME": "memecoin-2",
}

CG_NAMES: dict[str, str] = {
    "ETH": "Ethereum",
    "SOL": "Solana",
    "ARB": "Arbitrum",
    "OP": "Optimism",
    "DOT": "Polkadot",
    "ATOM": "Cosmos",
    "JUP": "Jupiter",
    "LINEA": "Linea",
    "EIGEN": "EigenLayer",
    "STRK": "Starknet",
    "MET": "Meteora",
    "ZK": "zkSync",
    "GWEI": "Gas",
    "XCH": "Chia",
    "NOT": "Notcoin",
    "PYTH": "Pyth Network",
    "TIA": "Celestia",
    "APT": "Aptos",
    "S": "Sonic",
    "AZTEC": "Aztec",
    "W": "Wormhole",
    "ALT": "AltLayer",
    "SKR": "Seeker",
    "MEME": "Memecoin",
}


def _cg_search(symbol):
    sym = symbol.upper()
    cache = st.session_state.setdefault("_cg_search_cache", {})
    if sym in cache:
        return cache[sym]
    try:
        r = requests.get(
            f"https://api.coingecko.com/api/v3/search?query={sym}",
            timeout=10,
        )
        r.raise_for_status()
        coins = r.json().get("coins", [])
        if coins:
            entry = {
                "id": coins[0]["id"],
                "name": coins[0]["name"],
                "large": coins[0].get("large", ""),
            }
            cache[sym] = entry
            return entry
    except Exception:
        pass
    return None


def _cg_name(symbol: str) -> str:
    up = symbol.upper()
    hit = CG_NAMES.get(up)
    if hit:
        return hit
    s = _cg_search(symbol)
    return s["name"] if s else up


def _cg_url(symbol: str) -> str:
    cg_id = CG_IDS.get(symbol.upper())
    if cg_id:
        return f"https://www.coingecko.com/en/coins/{cg_id}"
    s = _cg_search(symbol)
    if s:
        return f"https://www.coingecko.com/en/coins/{s['id']}"
    return f"https://www.coingecko.com/en/search?query={symbol}"


def _ensure_cg_icons(coins: list[str], conn: sqlite3.Connection | None = None) -> None:
    cached = st.session_state.setdefault("_cg_icons", {})
    if conn:
        rows = conn.execute("SELECT symbol, url FROM coin_icons").fetchall()
        for sym, url in rows:
            cached.setdefault(sym.upper(), url)
    missing = [c for c in coins if c.upper() not in cached]
    if not missing:
        return
    cu = missing[0].upper()
    query = CG_NAMES.get(cu, cu)
    s = _cg_search(query)
    if s and s.get("large"):
        cached[cu] = s["large"]
        if conn:
            try:
                conn.execute(
                    "INSERT OR REPLACE INTO coin_icons (symbol, url) VALUES (?, ?)",
                    (cu, s["large"]),
                )
                conn.commit()
            except Exception:
                pass


# ────────────────────────────────────────────────────────────────
# Analysis
# ────────────────────────────────────────────────────────────────

def _rsi(series: np.ndarray, period: int = 14) -> float | None:
    if len(series) < period + 1:
        return None
    deltas = np.diff(series)
    gains = np.where(deltas > 0, deltas, 0)
    losses = np.where(deltas < 0, -deltas, 0)
    avg_gain = np.mean(gains[:period])
    avg_loss = np.mean(losses[:period])
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    rsi = 100 - 100 / (1 + rs)
    # wilder smoothing for remaining
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        if avg_loss == 0:
            return 100.0
        rs = avg_gain / avg_loss
        rsi = 100 - 100 / (1 + rs)
    return rsi


def _rsi_series(series: np.ndarray, period: int = 14) -> np.ndarray | None:
    if len(series) < period + 1:
        return None
    deltas = np.diff(series)
    gains = np.where(deltas > 0, deltas, 0)
    losses = np.where(deltas < 0, -deltas, 0)
    avg_gain = np.mean(gains[:period])
    avg_loss = np.mean(losses[:period])
    rsi_arr = np.full(len(series), np.nan)
    if avg_loss == 0:
        rsi_arr[period:] = 100.0
        return rsi_arr
    rs = avg_gain / avg_loss
    rsi_arr[period] = 100 - 100 / (1 + rs)
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        if avg_loss == 0:
            rsi_arr[i + 1:] = 100.0
            return rsi_arr
        rs = avg_gain / avg_loss
        rsi_arr[i + 1] = 100 - 100 / (1 + rs)
    return rsi_arr


def analyze_pair(
    c1: str,
    c2: str,
    usd_prices: dict,
    histories: dict,
    lo_pct: int,
    hi_pct: int,
    timestamps: dict | None = None,
) -> dict | None:
    pair = f"{c1}/{c2}"
    h1 = histories.get(c1)
    h2 = histories.get(c2)
    p1 = usd_prices.get(c1)
    p2 = usd_prices.get(c2)
    if h1 is None or h2 is None or len(h1) < 30 or len(h2) < 30:
        return None
    if timestamps:
        t1, t2 = timestamps.get(c1), timestamps.get(c2)
        if t1 and t2:
            map1 = dict(zip(t1, h1))
            map2 = dict(zip(t2, h2))
            common = sorted(set(t1) & set(t2))
            if len(common) < 30:
                return None
            ratios = []
            for ts in common:
                v2 = map2.get(ts)
                if v2:
                    ratios.append(map1[ts] / v2)
            if len(ratios) < 30:
                return None
            hist_ratio = np.array(ratios)
            q1, q3 = np.percentile(hist_ratio, [25, 75])
            iqr = q3 - q1
            if iqr > 0:
                mask = (hist_ratio >= q1 - 1.5 * iqr) & (hist_ratio <= q3 + 1.5 * iqr)
                hist_ratio = hist_ratio[mask]
            if len(hist_ratio) < 30:
                return None
    else:
        n = min(len(h1), len(h2))
        if n < 30:
            return None
        ratios = []
        for i in range(n):
            if h2[i]:
                ratios.append(h1[i] / h2[i])
        if len(ratios) < 30:
            return None
        hist_ratio = np.array(ratios)
        q1, q3 = np.percentile(hist_ratio, [25, 75])
        iqr = q3 - q1
        if iqr > 0:
            mask = (hist_ratio >= q1 - 1.5 * iqr) & (hist_ratio <= q3 + 1.5 * iqr)
            hist_ratio = hist_ratio[mask]
        if len(hist_ratio) < 30:
            return None

    curr_usd = p1 / p2 if p2 else 0
    if curr_usd == 0:
        return None

    rsi_val = _rsi(np.append(hist_ratio, curr_usd))

    lo_val, med_val, hi_val = np.percentile(hist_ratio, [lo_pct, 50, hi_pct])
    curr_ratio = curr_usd
    perc = float(np.sum(hist_ratio <= curr_ratio) / len(hist_ratio) * 100)
    z = (curr_ratio - np.mean(hist_ratio)) / np.std(hist_ratio) if np.std(hist_ratio) > 0 else 0

    if perc <= lo_pct:
        score = "oversold"
    elif perc >= hi_pct:
        score = "overbought"
    else:
        score = "neutral"

    return {
        "pair": pair, "c1": c1, "c2": c2,
        "current": curr_ratio, "median": med_val,
        "lo": lo_val, "hi": hi_val, "perc": perc, "z": z, "rsi": rsi_val, "score": score,
    }


def analyze_all(config, usd_prices, histories, timestamps=None):
    coins = list(dict.fromkeys(config["coins"] + config.get("considered", [])))
    lo_pct = config["oversold_percentile"]
    hi_pct = config["overbought_percentile"]
    results = []
    for i, c1 in enumerate(coins):
        for c2 in coins[i + 1:]:
            r = analyze_pair(c1, c2, usd_prices, histories, lo_pct, hi_pct, timestamps)
            if r:
                results.append(r)
    return results


# ────────────────────────────────────────────────────────────────
# UI
# ────────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Portfolio Ratio Monitor",
    page_icon="📊",
    layout="wide",
)

_BOOT_LOADER = st.empty()
with _BOOT_LOADER:
    st.markdown("### ⏳ Загрузка данных…")

st.markdown(
    """<style>
@font-face {
    font-family: "PP Mori";
    src: url("https://framerusercontent.com/assets/EHeAzD6gM8HDt9NQftiBgWSV3A.woff2") format("woff2");
    font-weight: 400;
    font-style: normal;
    font-display: swap;
}
@font-face {
    font-family: "PP Mori";
    src: url("https://framerusercontent.com/assets/1Oorn08rGlWrjFZaFMZdBCqg.woff2") format("woff2");
    font-weight: 600;
    font-style: normal;
    font-display: swap;
}
* { font-family:"PP Mori","Inter",-apple-system,BlinkMacSystemFont,sans-serif!important; }
.stApp { background-color:#020101!important; }
section[data-testid="stSidebar"] { background-color:#101618!important; }
div[data-testid="stMetric"] { background:#101618; border-radius:16px; padding:12px 16px; border:1px solid #1a1f22; }
div[data-testid="stMetric"] label { color:#99b3be!important; font-size:13px!important; text-transform:uppercase; letter-spacing:1px; }
div[data-testid="stMetric"] div[data-testid="stMetricValue"] { color:#f6f6f5!important; }
div[data-testid="stSelectbox"] > div { background:#101618!important; border:1px solid #1a1f22!important; border-radius:59px!important; }
div[data-testid="stSelectbox"] > div:hover { border-color:#cfe6e4!important; }
div[data-testid="stSelectbox"] label { color:#99b3be!important; font-size:13px!important; font-weight:400!important; text-transform:uppercase; letter-spacing:1px; }
div[data-testid="stMultiSelect"] > div { background:#101618!important; border:1px solid #1a1f22!important; border-radius:59px!important; }
div[data-testid="stMultiSelect"] > div:hover { border-color:#cfe6e4!important; }
div[data-testid="stTextInput"] > div { background:#101618!important; border:1px solid #1a1f22!important; border-radius:59px!important; }
div[data-testid="stTextInput"] > div:hover { border-color:#cfe6e4!important; }
div[data-testid="stTextInput"] input { color:#f6f6f5!important; }
div[data-testid="stNumberInput"] > div { background:#101618!important; border:1px solid #1a1f22!important; border-radius:59px!important; }
div[data-testid="stNumberInput"] > div:hover { border-color:#cfe6e4!important; }
div[data-testid="stNumberInput"] input { color:#f6f6f5!important; }
div[data-testid="stButton"] button { border-radius:59px!important; transition:all .2s!important; font-weight:400!important; }
div[data-testid="stButton"] button[kind="secondary"] { background:#101618!important; border:1px solid #cfe6e4!important; color:#cfe6e4!important; }
div[data-testid="stButton"] button[kind="secondary"]:hover { background:#cfe6e4!important; color:#010101!important; border-color:#cfe6e4!important; }
div[data-testid="stButton"] button[kind="primary"] { background:#cfe6e4!important; color:#010101!important; border:1px solid #cfe6e4!important; }
div[data-testid="stButton"] button[kind="primary"]:hover { opacity:.85; }
div[data-testid="stDataFrame"] { background:#101618!important; border-radius:16px!important; border:1px solid #1a1f22!important; }
.stTabs { background:#101618; border-radius:59px; padding:4px; display:inline-flex; }
.stTabs button { border-radius:59px!important; padding:6px 18px!important; background:transparent!important; color:#99b3be!important; font-size:13px!important; text-transform:uppercase!important; letter-spacing:1px!important; }
.stTabs button[aria-selected="true"] { background:#cfe6e4!important; color:#010101!important; }
.stSubheader { color:#f6f6f5!important; font-weight:400!important; letter-spacing:-.5px; }
.stCaption { color:#99b3be!important; }
div[data-testid="stMarkdown"] p, div[data-testid="stMarkdown"] li { color:#99b3be; }
h1, h2, h3 { font-weight:400!important; letter-spacing:-.5px; }
footer { display:none; }
#MainMenu { display:none; }
</style>""",
    unsafe_allow_html=True,
)


def main() -> None:
    _BOOT_LOADER.empty()
    load_box = st.empty()
    with load_box:
        st.markdown("### ⏳ Загрузка данных…")

    config = load_config()
    st.session_state["lo_pct"] = config["oversold_percentile"]
    st.session_state["hi_pct"] = config["overbought_percentile"]

    chart_param = st.query_params.get("chart")
    if chart_param and not st.session_state.get("_chart_loaded"):
        chart_param = urllib.parse.unquote(chart_param)
        parts = chart_param.split("/")
        if len(parts) == 2:
            st.session_state._chart_c1 = parts[0]
            st.session_state._chart_c2 = parts[1]
        st.session_state._active_tab = 1
        st.session_state._chart_loaded = True
    tab_param = st.query_params.get("tab")
    if tab_param is not None:
        try:
            tab_i = int(tab_param)
        except (ValueError, TypeError):
            tab_i = 0
        if tab_i != st.session_state.get("_active_tab", 0):
            st.session_state._active_tab = tab_i
    delete_param = st.query_params.get("delete")
    if delete_param:
        delete_param = urllib.parse.unquote(delete_param).upper().strip()
        if delete_param in config["coins"]:
            remove_coin(delete_param)
            st.session_state._force = True
        st.query_params.pop("delete")
        st.rerun()
    dc = st.query_params.get("delete_considered")
    if dc:
        dc = urllib.parse.unquote(dc).upper().strip()
        if dc in config.get("considered", []):
            remove_considered(dc)
        st.query_params.pop("delete_considered")
        st.rerun()
    af = st.query_params.get("add_fav")
    if af:
        af = urllib.parse.unquote(af).upper().strip()
        add_considered(af)
        st.query_params.pop("add_fav")
        st.rerun()
    tp = st.query_params.get("to_portfolio")
    if tp:
        tp = urllib.parse.unquote(tp).upper().strip()
        to_portfolio(tp)
        st.query_params.pop("to_portfolio")
        st.rerun()

    # ── Data loading ──
    force = st.session_state.pop("_force", False)
    st.session_state["_live_history"] = False
    st.session_state["_live_prices"] = False
    _migrate_null_ohlc(config)
    if force or _needs_fetch():
        with load_box:
            st.markdown("""<style>
@keyframes pulse-dot { 0%,100%{opacity:.3} 50%{opacity:1} }
.dot { animation:pulse-dot 1.2s infinite; font-size:1.5rem; }
.dot:nth-child(2) { animation-delay:.2s; }
.dot:nth-child(3) { animation-delay:.4s; }
</style>""", unsafe_allow_html=True)
            cols = st.columns([1, 2, 1])
            with cols[1]:
                st.markdown("### ⏳ Загрузка данных")
                st.session_state._load_progress = st.progress(0)
                st.session_state._load_status = st.empty()
                st.session_state._load_status.markdown(
                    "Подготовка…<span class='dot'>.</span><span class='dot'>.</span>"
                    "<span class='dot'>.</span>",
                    unsafe_allow_html=True,
                )
        do_load(force)
        st.session_state["_live_history"] = True
        config = load_config()
        coins = config["coins"]
        considered = config.get("considered", [])
        _tracked = list(dict.fromkeys(coins + considered))
        _icon_conn = init_db()
        try:
            cached = st.session_state.setdefault("_cg_icons", {})
            db_rows = _icon_conn.execute("SELECT symbol, url FROM coin_icons").fetchall()
            for sym, url in db_rows:
                cached.setdefault(sym.upper(), url)
            pending = [c for c in _tracked if c.upper() not in cached]
            if pending and st.session_state.get("_load_status"):
                st.session_state._load_status.markdown(
                    f"Загрузка иконок (0/{len(pending)})…"
                )
                for i, c in enumerate(pending):
                    cu = c.upper()
                    query = CG_NAMES.get(cu, cu)
                    st.session_state._load_status.markdown(
                        f"Загрузка иконки {cu} ({i+1}/{len(pending)})…"
                    )
                    s = _cg_search(query)
                    if s and s.get("large"):
                        cached[cu] = s["large"]
                        try:
                            _icon_conn.execute(
                                "INSERT OR REPLACE INTO coin_icons (symbol, url) VALUES (?, ?)",
                                (cu, s["large"]),
                            )
                            _icon_conn.commit()
                        except Exception:
                            pass
                    time.sleep(3)
        finally:
            _icon_conn.close()
        load_box.empty()
        st.session_state.pop("_load_status", None)
        st.session_state.pop("_load_progress", None)
    else:
        load_box.empty()

    conn = init_db()
    try:
        exchange_order = config.get("exchanges", ["binance"])
        exchanges = {name: get_exchange(name) for name in exchange_order}
        coins = config["coins"]
        considered = config.get("considered", [])
        _tracked = list(dict.fromkeys(coins + considered))
        _ensure_cg_icons(_tracked, conn)
        base = config["base_currency"]
        closes, timestamps = load_histories_with_dates(conn, _tracked, base)
        ohlcv = load_ohlcv(conn, _tracked, base)
        usd_prices, prices_live = load_current_prices(conn, exchanges, exchange_order, tuple(_tracked), base)
    finally:
        conn.close()
    if prices_live:
        st.session_state["_live_prices"] = True
    results = analyze_all(config, usd_prices, closes, timestamps)

    # ── Sidebar ──
    with st.sidebar:
        st.title("📊 Portfolio Monitor")
        st.caption(f"Отслеживается {len(coins)} монет")

        if st.button("🔄 Обновить данные", type="primary", use_container_width=True):
            st.session_state._force = True
            st.rerun()

        history_label = "🟢 Online" if st.session_state.get("_live_history") else "💾 Кэш"
        prices_label = "🟢 Online" if st.session_state.get("_live_prices") else "💾 Кэш"
        st.caption(f"📈 История: {history_label}  |  💰 Цены: {prices_label}")

        st.divider()
        st.subheader("⭐ Избранное")
        for i in range(0, len(considered), 2):
            row = considered[i:i + 2]
            cols = st.columns(2)
            for j, c in enumerate(row):
                with cols[j]:
                    p = usd_prices.get(c)
                    ps = f"${p:g}" if p else "—"
                    st.markdown(
                        f"<div style='font-size:13px;line-height:1.5'>"
                        f"<div>{icon(c, 16)} "
                        f"<a href='{_cg_url(c)}' "
                        f"target='_blank' style='color:inherit;text-decoration:none'><b>{c}</b></a>"
                        f"<a href='?to_portfolio={c}' target='_top' title='В портфель' "
                        f"style='color:#22c55e;text-decoration:none;"
                        f"margin-left:4px;font-size:11px'>💼</a>"
                        f"<a href='?delete_considered={c}' target='_top' title='Убрать' "
                        f"style='color:#ef4444;text-decoration:none;"
                        f"margin-left:2px;font-size:11px'>❌</a></div>"
                        f"<div style='color:#94a3b8;font-size:11px;padding-left:20px'>"
                        f"{_cg_name(c)} <span style='color:#64748b'>{ps}</span></div>"
                        f"</div>",
                        unsafe_allow_html=True,
                    )

        if st.session_state.pop("_clear_new_considered", False):
            st.session_state.pop("new_considered", None)

        new_c = st.text_input("Добавить в избранное", placeholder="например INJ", label_visibility="collapsed", key="new_considered")
        if st.button("⭐ Добавить", use_container_width=True):
            sym = new_c.strip().upper()
            if sym:
                added = add_considered(sym)
                if added:
                    st.session_state._clear_new_considered = True
                    fetch_one_coin(sym)
                    st.rerun()
                else:
                    st.caption(f"{sym} уже в списке")

        st.divider()
        st.subheader("💼 Монеты портфеля")
        for i in range(0, len(coins), 2):
            row = coins[i:i + 2]
            cols = st.columns(2)
            for j, c in enumerate(row):
                with cols[j]:
                    p = usd_prices.get(c)
                    ps = f"${p:g}" if p else "—"
                    st.markdown(
                        f"<div style='font-size:13px;line-height:1.5'>"
                        f"<div>{icon(c, 16)} "
                        f"<a href='{_cg_url(c)}' "
                        f"target='_blank' style='color:inherit;text-decoration:none'><b>{c}</b></a>"
                        f"<a href='?add_fav={c}' target='_top' title='В избранное' "
                        f"style='color:#fbbf24;text-decoration:none;"
                        f"margin-left:4px;font-size:11px'>⭐</a>"
                        f"<a href='?delete={c}' target='_top' title='Удалить' "
                        f"style='color:#ef4444;text-decoration:none;"
                        f"margin-left:2px;font-size:11px'>❌</a></div>"
                        f"<div style='color:#94a3b8;font-size:11px;padding-left:20px'>"
                        f"{_cg_name(c)} <span style='color:#64748b'>{ps}</span></div>"
                        f"</div>",
                        unsafe_allow_html=True,
                    )

        if st.session_state.pop("_clear_new_coin", False):
            st.session_state.pop("new_coin", None)

        new_coin = st.text_input("Добавить монету", placeholder="например INJ", label_visibility="collapsed", key="new_coin")
        if st.button("➕ Добавить", use_container_width=True, type="primary"):
            sym = new_coin.strip().upper()
            if sym:
                added = add_coin(sym)
                if added:
                    st.session_state._clear_new_coin = True
                    fetch_one_coin(sym)
                    st.rerun()
                else:
                    st.caption(f"{sym} уже в списке")

        st.divider()
        st.caption(f"📦 Portfolio Monitor v{VERSION}")

    TAB_NAMES = ["📈 Обзор", "📉 Графики", "🔔 Сигналы", "⚙️ Настройки"]
    if "_active_tab" not in st.session_state:
        st.session_state._active_tab = 0

    # ── Tab bar ──
    TAB_ACCENTS = ["#22c55e", "#a78bfa", "#f59e0b", "#94a3b8"]
    active_i = st.session_state._active_tab
    tabs = ""
    for i, (label, accent) in enumerate(zip(TAB_NAMES, TAB_ACCENTS)):
        on = i == active_i
        tabs += (
            f'<a href="?tab={i}" target="_top" style="flex:1;text-decoration:none">'
            f'<button type="button" style="--a:{accent};'
            f'background:{"#cfe6e4" if on else "transparent"};'
            f'color:{"#010101" if on else "#99b3be"};'
            f'width:100%;padding:10px 0;font-size:14px;font-weight:400;'
            f'letter-spacing:0.5px;border:none;border-radius:59px;'
            f'cursor:pointer;transition:all 0.15s">'
            f'{label}</button></a>'
        )
    st.markdown(
        f'<div style="display:flex;gap:4px;background:#101618;border-radius:59px;padding:4px">'
        f'<style>.tb a button:hover{{'
        f'background:#cfe6e4!important;color:#010101!important;}}'
        f'</style><div class="tb" style="display:flex;flex:1">{tabs}</div></div>',
        unsafe_allow_html=True,
    )

    # ────────────────────────────────────────────────────────────
    # Tab: Overview
    # ────────────────────────────────────────────────────────────
    if st.session_state._active_tab == 0:
        st.subheader("Сигналы на свап")

        def _sig_cards(signals, is_buy: bool) -> None:
            for row_idx in range(0, len(signals), 2):
                row = signals[row_idx:row_idx + 2]
                cols = st.columns(2)
                for ci, r in enumerate(row):
                    with cols[ci]:
                        pair = r["pair"]
                        c1 = r["c1"]
                        c2 = r["c2"]
                        n = r["_n"]
                        if is_buy:
                            bg = [
                                "linear-gradient(135deg, #7dc9c2, #e6f5f4)",
                                "linear-gradient(135deg, #52b7ae, #cfe6e4)",
                                "linear-gradient(135deg, #3a9e91, #a8dbd7)",
                                "linear-gradient(135deg, #2a857a, #7dc9c2)",
                                "linear-gradient(135deg, #166b60, #52b7ae)",
                            ][n - 1]
                            fg = "#0d3331"
                            arrow = "←"
                            dot_color = ["#7dc9c2", "#52b7ae", "#3a9e91", "#2a857a", "#1a6c62"][n - 1]
                        else:
                            bg = [
                                "linear-gradient(135deg, #f87171, #fef3c7)",
                                "linear-gradient(135deg, #ef4444, #fde68a)",
                                "linear-gradient(135deg, #dc2626, #fcd34d)",
                                "linear-gradient(135deg, #b91c1c, #fbbf24)",
                                "linear-gradient(135deg, #991b1b, #f59e0b)",
                            ][n - 1]
                            fg = "#4a1a1a"
                            arrow = "→"
                            dot_color = ["#d9b3ff", "#bf80ff", "#a64dff", "#8c1aff", "#7300e6"][n - 1]
                        dots = "".join(f'<span style="color:{dot_color}">●</span>' for _ in range(n)) + "".join("○" for _ in range(5 - n))
                        st.markdown(
                              f'<a href="?chart={urllib.parse.quote(pair)}" target="_top"'
                              f' style="background:{bg};color:{fg};text-decoration:none;'
                              f'width:100%;padding:9px 14px;border-radius:8px;'
                              f'font-size:14px;cursor:pointer;text-align:left;'
                              f'font-family:inherit;display:flex;align-items:center;gap:4px">'
                              f'{icon(c1, 16)} {c1} {arrow} {icon(c2, 16)} {c2}  {dots}</a>',
                             unsafe_allow_html=True,
                         )

        if considered:
            watch_results = [r for r in results
                             if r["c1"] in considered or r["c2"] in considered]
            if watch_results:
                lo_pct = st.session_state.get("lo_pct", 10)
                hi_pct = st.session_state.get("hi_pct", 90)
                for r in watch_results:
                    r["_n"] = max(1, round((1 - r["perc"] / lo_pct) * 5)) if r["perc"] <= lo_pct else (
                        max(1, round((r["perc"] - hi_pct) / (100 - hi_pct) * 5)) if r["perc"] >= hi_pct else 1
                    )
                st.subheader("⭐ Избранное")
                w_buy = sorted(
                    (r for r in watch_results if r["perc"] <= lo_pct),
                    key=lambda x: x["perc"],
                )
                w_sell = sorted(
                    (r for r in watch_results if r["perc"] >= hi_pct),
                    key=lambda x: -x["perc"],
                )
                w_buy_col, w_sell_col = st.columns(2)
                with w_buy_col:
                    st.markdown("###### Покупка")
                    if w_buy:
                        _sig_cards(w_buy, True)
                    else:
                        st.caption("Нет сигналов")
                with w_sell_col:
                    st.markdown("###### Продажа")
                    if w_sell:
                        _sig_cards(w_sell, False)
                    else:
                        st.caption("Нет сигналов")
                st.divider()

        all_tokens = sorted(set(
            t for r in results for t in [r["c1"], r["c2"]]
        ))

        filter_tokens = st.multiselect(
            "Фильтр по токенам", all_tokens,
            key="chart_token_filter", placeholder="Все токены",
            label_visibility="collapsed",
        )

        buy_signals = sorted(
            (r for r in results if r["perc"] <= config["oversold_percentile"]
             and (not filter_tokens or r["c1"] in filter_tokens or r["c2"] in filter_tokens)),
            key=lambda x: x["perc"],
        )
        sell_signals = sorted(
            (r for r in results if r["perc"] >= config["overbought_percentile"]
             and (not filter_tokens or r["c1"] in filter_tokens or r["c2"] in filter_tokens)),
            key=lambda x: -x["perc"],
        )

        lo_pct = st.session_state.get("lo_pct", 10)
        hi_pct = st.session_state.get("hi_pct", 90)
        for r in buy_signals:
            r["_n"] = max(1, round((1 - r["perc"] / lo_pct) * 5))
        for r in sell_signals:
            r["_n"] = max(1, round((r["perc"] - hi_pct) / (100 - hi_pct) * 5))

        def _partition(signals):
            clean = [r for r in signals if r["_n"] >= 4]
            emerging = [r for r in signals if r["_n"] <= 3]
            return clean, emerging

        buy_clean, buy_emerging = _partition(buy_signals)
        sell_clean, sell_emerging = _partition(sell_signals)

        if buy_clean or sell_clean:
            st.subheader("⚡ Сильные сигналы")
            buy_col, sell_col = st.columns(2)
            with buy_col:
                st.markdown("###### Покупка")
                if buy_clean:
                    _sig_cards(buy_clean, True)
                else:
                    st.caption("Нет чистых сигналов")
            with sell_col:
                st.markdown("###### Продажа")
                if sell_clean:
                    _sig_cards(sell_clean, False)
                else:
                    st.caption("Нет чистых сигналов")
        if buy_emerging or sell_emerging:
            st.subheader("🌱 Слабые сигналы")
            buy_col, sell_col = st.columns(2)
            with buy_col:
                st.markdown("###### Покупка")
                if buy_emerging:
                    _sig_cards(buy_emerging, True)
                else:
                    st.caption("Нет сигналов")
            with sell_col:
                st.markdown("###### Продажа")
                if sell_emerging:
                    _sig_cards(sell_emerging, False)
                else:
                    st.caption("Нет сигналов")

        st.divider()
        st.subheader("Быстрая статистика")
        oversold = sum(1 for r in results if r["perc"] <= config["oversold_percentile"])
        overbought = sum(1 for r in results if r["perc"] >= config["overbought_percentile"])
        col_a, col_b, col_c = st.columns(3)
        col_a.metric("Пар отслеживается", len(results))
        col_b.metric("Перепродано", oversold, delta_color="inverse")
        col_c.metric("Перекуплено", overbought, delta_color="inverse")

    # ────────────────────────────────────────────────────────────
    # Tab: Charts
    # ────────────────────────────────────────────────────────────
    elif st.session_state._active_tab == 1:
        all_tokens = sorted(set(
            t for r in results for t in [r["c1"], r["c2"]]
        ))
        if not all_tokens:
            st.warning("Недостаточно данных для графиков. Возможно данные ещё загружаются.")
        else:
            pairs = [r["pair"] for r in results]
            default_c1 = all_tokens[0]
            default_c2 = all_tokens[1] if len(all_tokens) > 1 else all_tokens[0]
            if "_chart_c1" not in st.session_state or st.session_state._chart_c1 not in all_tokens:
                st.session_state._chart_c1 = default_c1
            if "_chart_c2" not in st.session_state or st.session_state._chart_c2 not in all_tokens or st.session_state._chart_c2 == st.session_state._chart_c1:
                st.session_state._chart_c2 = next((t for t in all_tokens if t != st.session_state._chart_c1), default_c1)
            st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
            c1_col, mid_col, c2_col = st.columns([0.4, 0.2, 0.4])
            with mid_col:
                _c1 = st.session_state.get("_chart_c1", all_tokens[0] if all_tokens else "")
                _c2 = st.session_state.get("_chart_c2", all_tokens[-1] if all_tokens else "")
                cols = st.columns([0.3, 0.4, 0.3])
                with cols[0]:
                    st.markdown(f"<div style='text-align:right'>{icon(_c1, 40)}</div>", unsafe_allow_html=True)
                with cols[1]:
                    if st.button("⇄", key="reverse_btn", help="Поменять местами", use_container_width=True):
                        c1v = st.session_state.get("_chart_c1")
                        c2v = st.session_state.get("_chart_c2")
                        if c1v and c2v:
                            st.session_state._chart_c1 = c2v
                            st.session_state._chart_c2 = c1v
                        st.rerun()
                with cols[2]:
                    st.markdown(f"<div style='text-align:left'>{icon(_c2, 40)}</div>", unsafe_allow_html=True)
                st.markdown(
                    """<style>
div[data-testid="stButton"]:has([key="reverse_btn"]) button {
    font-size: 1.5rem;
    background: #101618;
    border: 1px solid #1a1f22;
    border-radius: 8px;
    padding: 4px 12px;
    transition: all 0.15s;
    width: 100%;
}
div[data-testid="stButton"]:has([key="reverse_btn"]) button:hover {
    background: #1a1f22;
    border-color: #fbbf24;
    box-shadow: 0 0 12px rgba(251,191,36,0.3);
}
</style>""",
                    unsafe_allow_html=True,
                )
            with c1_col:
                c1 = st.selectbox("Токен 1", all_tokens, key="_chart_c1", label_visibility="collapsed")
            with c2_col:
                others = [t for t in all_tokens if t != c1]
                if st.session_state._chart_c2 not in others:
                    st.session_state._chart_c2 = others[0] if others else c1
                c2 = st.selectbox("Токен 2", others, key="_chart_c2", label_visibility="collapsed")

            selected = f"{c1}/{c2}"

            dates, opens, highs, lows, closes_ratio = get_ohlcv_ratio(c1, c2, ohlcv)

            if len(dates) > 1:
                r = next((x for x in results if x["pair"] == selected), None)
                if not r:
                    r = next((x for x in results if x["pair"] == f"{c2}/{c1}"), None)
                if r:
                    if r["pair"] == selected:
                        lo, hi, median, current, perc, rsi = r["lo"], r["hi"], r["median"], r["current"], r["perc"], r["rsi"]
                    else:
                        lo = 1/r["hi"] if r["hi"] else 0
                        hi = 1/r["lo"] if r["lo"] else 0
                        median = 1/r["median"] if r["median"] else 0
                        current = 1/r["current"] if r["current"] else 0
                        perc = 100-r["perc"]
                        rsi = 100-r["rsi"] if r["rsi"] is not None else None

                    fig = make_candle_chart(
                        dates, opens, highs, lows, closes_ratio, lo, hi, median, current, c1, c2
                    )
                    st.plotly_chart(fig, use_container_width=True, key=f"chart_{c1}_{c2}")

                    col1, col2, col3, col4, col5, col6 = st.columns(6)
                    col1.metric("Текущее", f"{current:.4f}")
                    col2.metric("Медиана", f"{median:.4f}")
                    col3.metric(f"Lo ({config['oversold_percentile']}%)", f"{lo:.4f}")
                    col4.metric(f"Hi ({config['overbought_percentile']}%)", f"{hi:.4f}")
                    col5.metric("Перцентиль", f"{perc:.1f}%")
                    col6.metric("RSI(14)", f"{rsi:.1f}" if rsi else "—")

                    st.divider()
                    st.markdown(
                        f"### Сигналы для {icon(c1, 22)} {c1} / {icon(c2, 22)} {c2}",
                        unsafe_allow_html=True,
                    )

                    signal_col1, signal_col2 = st.columns([1, 2])

                    with signal_col1:
                        if perc <= config["oversold_percentile"]:
                            title_color = "#0d3331"
                            bg_grad = "linear-gradient(135deg, #166b60, #7dc9c2)"
                            title = f"ПОКУПКА {icon(c1, 18)} {c1} ← ПРОДАЖА {icon(c2, 18)} {c2}"
                            desc = (
                                f"{c1} недооценена относительно {c2}"
                                f" — процентиль {perc:.0f}%, RSI {rsi:.1f}."
                                f" Исторически это хорошая зона для входа в {c1}."
                            )
                        elif perc >= config["overbought_percentile"]:
                            title_color = "#2d0d4d"
                            bg_grad = "linear-gradient(135deg, #dc2626, #f97316)"
                            title = f"ПРОДАЖА {icon(c1, 18)} {c1} → ПОКУПКА {icon(c2, 18)} {c2}"
                            desc = (
                                f"{c1} переоценена относительно {c2}"
                                f" — процентиль {perc:.0f}%, RSI {rsi:.1f}."
                                f" Рассмотри фиксацию {c1} в пользу {c2}."
                            )
                        else:
                            title_color = "#f6f6f5"
                            bg_grad = "linear-gradient(135deg, #4a4f52, #020101)"
                            title = f"Нет сигнала — {icon(c1, 18)} {c1} / {icon(c2, 18)} {c2} в нейтральной зоне"
                            desc = f"Процентиль {perc:.0f}%, RSI {rsi:.1f} — между {config['oversold_percentile']}% и {config['overbought_percentile']}%."

                        st.markdown(
                            f'<div style="background:{bg_grad};color:{title_color};'
                            f'padding:10px 14px;border-radius:8px 8px 0 0;font-size:16px">'
                            f"<b>{title}</b>"
                            f"</div>"
                            f'<div style="background:#101618;color:#99b3be;'
                            f'padding:8px 14px;border-radius:0 0 8px 8px;font-size:14px;'
                            f'line-height:1.5">{desc}</div>',
                            unsafe_allow_html=True,
                        )

                    with signal_col2:
                        related = [
                            x for x in results
                            if (x["c1"] in (c1, c2) or x["c2"] in (c1, c2))
                            and x["pair"] != selected
                            and x["pair"] != f"{c2}/{c1}"
                        ]
                        if related:
                            rel_c1 = sorted(
                                [r for r in related if r["c1"] == c1 or r["c2"] == c1],
                                key=lambda x: abs(x["perc"] - 50), reverse=True
                            )
                            rel_c2 = sorted(
                                [r for r in related if r["c1"] == c2 or r["c2"] == c2],
                                key=lambda x: abs(x["perc"] - 50), reverse=True
                            )
                            cols = st.columns(2)
                            with cols[0]:
                                if rel_c1:
                                    st.markdown(
                                        f"### {icon(c1, 22)} {c1}",
                                        unsafe_allow_html=True,
                                    )
                                    for rel in rel_c1[:6]:
                                        rc1, rc2 = rel["pair"].split("/")
                                        if rel["perc"] <= config["oversold_percentile"]:
                                            sig_text = f'<span style="color:#52b7ae">⬤</span> Перепродано'
                                        elif rel["perc"] >= config["overbought_percentile"]:
                                            sig_text = f'<span style="color:#f59e0b">⬤</span> Перекуплено'
                                        else:
                                            sig_text = f'<span style="color:#373c3e">⬤</span> {rel["perc"]:.0f}%'
                                        st.markdown(
                                            f"{icon(rc1, 14)} {rc1}/{icon(rc2, 14)} {rc2} "
                                            f"{sig_text} _({rel['perc']:.0f}%)_",
                                            unsafe_allow_html=True,
                                        )
                            with cols[1]:
                                if rel_c2:
                                    st.markdown(
                                        f"### {icon(c2, 22)} {c2}",
                                        unsafe_allow_html=True,
                                    )
                                    for rel in rel_c2[:6]:
                                        rc1, rc2 = rel["pair"].split("/")
                                        if rel["perc"] <= config["oversold_percentile"]:
                                            sig_text = f'<span style="color:#52b7ae">⬤</span> Перепродано'
                                        elif rel["perc"] >= config["overbought_percentile"]:
                                            sig_text = f'<span style="color:#f59e0b">⬤</span> Перекуплено'
                                        else:
                                            sig_text = f'<span style="color:#373c3e">⬤</span> {rel["perc"]:.0f}%'
                                        st.markdown(
                                            f"{icon(rc1, 14)} {rc1}/{icon(rc2, 14)} {rc2} "
                                            f"{sig_text} _({rel['perc']:.0f}%)_",
                                            unsafe_allow_html=True,
                                        )

                else:
                    st.info("Нет данных анализа для этой пары.")
            else:
                st.warning("Недостаточно истории для графика.")

    # ────────────────────────────────────────────────────────────
    # Tab: Signals
    # ────────────────────────────────────────────────────────────
    elif st.session_state._active_tab == 2:
        if considered:
            watch_results = [r for r in results
                             if r["c1"] in considered or r["c2"] in considered]
            if watch_results:
                st.subheader("⭐ Избранное")
                table_rows = ""
                for r in sorted(watch_results, key=lambda x: x["pair"]):
                    c1, c2 = r["pair"].split("/")
                    if r["perc"] <= config["oversold_percentile"]:
                        sig_badge = (
                            '<span style="background:linear-gradient(135deg, #166b60, #7dc9c2);color:#0d3331;'
                            'padding:2px 10px;border-radius:10px;font-size:12px;'
                            'font-weight:600">ПЕРЕПРОДАНО</span>'
                        )
                    elif r["perc"] >= config["overbought_percentile"]:
                        sig_badge = (
                            '<span style="background:linear-gradient(135deg, #dc2626, #f97316);color:#4a1a1a;'
                            'padding:2px 10px;border-radius:10px;font-size:12px;'
                            'font-weight:600">ПЕРЕКУПЛЕНО</span>'
                        )
                    else:
                        sig_badge = (
                            '<span style="background:#373c3e;color:#99b3be;'
                            'padding:2px 10px;border-radius:10px;font-size:12px;'
                            'font-weight:600">норма</span>'
                        )
                    table_rows += (
                        f"<tr>"
                        f"<td style='padding:6px 12px;white-space:nowrap'>"
                        f"{icon(c1, 16)} {c1} / {icon(c2, 16)} {c2}</td>"
                        f"<td style='padding:6px 12px;text-align:right'>{r['current']:.4f}</td>"
                        f"<td style='padding:6px 12px;text-align:right'>{r['median']:.4f}</td>"
                        f"<td style='padding:6px 12px;text-align:right'>{r['lo']:.4f}</td>"
                        f"<td style='padding:6px 12px;text-align:right'>{r['hi']:.4f}</td>"
                        f"<td style='padding:6px 12px;text-align:right'>{r['perc']:.1f}</td>"
                        f"<td style='padding:6px 12px;text-align:right'>{r['rsi']:.1f}</td>"
                        f"<td style='padding:6px 12px'>{sig_badge}</td>"
                        f"</tr>"
                    )
                st.markdown(
                    f'<div style="overflow-x:auto">'
                    f'<table style="width:100%;border-collapse:collapse;font-size:14px">'
                    f'<thead><tr style="border-bottom:2px solid #1a1f22">'
                    f'<th style="padding:8px 12px;text-align:left;font-weight:600;color:#99b3be">Пара</th>'
                    f'<th style="padding:8px 12px;text-align:right;font-weight:600;color:#99b3be">Текущее</th>'
                    f'<th style="padding:8px 12px;text-align:right;font-weight:600;color:#99b3be">Медиана</th>'
                    f'<th style="padding:8px 12px;text-align:right;font-weight:600;color:#99b3be">Lo({config["oversold_percentile"]}%)</th>'
                    f'<th style="padding:8px 12px;text-align:right;font-weight:600;color:#99b3be">Hi({config["overbought_percentile"]}%)</th>'
                    f'<th style="padding:8px 12px;text-align:right;font-weight:600;color:#99b3be">%</th>'
                    f'<th style="padding:8px 12px;text-align:right;font-weight:600;color:#99b3be">RSI</th>'
                    f'<th style="padding:8px 12px;text-align:left;font-weight:600;color:#99b3be">Сигнал</th>'
                    f'</tr></thead>'
                    f'<tbody>{table_rows}</tbody>'
                    f'</table></div>',
                    unsafe_allow_html=True,
                )
                st.divider()

        st.subheader("Все пары")

        sorted_results = sorted(results, key=lambda x: x["pair"])
        if sorted_results:
            table_rows = ""
            for r in sorted_results:
                c1, c2 = r["pair"].split("/")
                if r["perc"] <= config["oversold_percentile"]:
                    sig_badge = (
                        '<span style="background:linear-gradient(135deg, #166b60, #7dc9c2);color:#0d3331;'
                        'padding:2px 10px;border-radius:10px;font-size:12px;'
                        'font-weight:600">ПЕРЕПРОДАНО</span>'
                    )
                elif r["perc"] >= config["overbought_percentile"]:
                    sig_badge = (
                        '<span style="background:linear-gradient(135deg, #dc2626, #f97316);color:#4a1a1a;'
                        'padding:2px 10px;border-radius:10px;font-size:12px;'
                        'font-weight:600">ПЕРЕКУПЛЕНО</span>'
                    )

        st.subheader("Все пары")

        sorted_results = sorted(results, key=lambda x: x["pair"])
        if sorted_results:
            table_rows = ""
            for r in sorted_results:
                c1, c2 = r["pair"].split("/")
                if r["perc"] <= config["oversold_percentile"]:
                    sig_badge = (
                        '<span style="background:linear-gradient(135deg, #166b60, #7dc9c2);color:#0d3331;'
                        'padding:2px 10px;border-radius:10px;font-size:12px;'
                        'font-weight:600">ПЕРЕПРОДАНО</span>'
                    )
                elif r["perc"] >= config["overbought_percentile"]:
                    sig_badge = (
                        '<span style="background:linear-gradient(135deg, #dc2626, #f97316);color:#4a1a1a;'
                        'padding:2px 10px;border-radius:10px;font-size:12px;'
                        'font-weight:600">ПЕРЕКУПЛЕНО</span>'
                    )
                else:
                    sig_badge = (
                        '<span style="background:#373c3e;color:#99b3be;'
                        'padding:2px 10px;border-radius:10px;font-size:12px;'
                        'font-weight:600">норма</span>'
                    )

                table_rows += (
                    f"<tr>"
                    f"<td style='padding:6px 12px;white-space:nowrap'>"
                    f"{icon(c1, 16)} {c1} / {icon(c2, 16)} {c2}</td>"
                    f"<td style='padding:6px 12px;text-align:right'>{r['current']:.4f}</td>"
                    f"<td style='padding:6px 12px;text-align:right'>{r['median']:.4f}</td>"
                    f"<td style='padding:6px 12px;text-align:right'>{r['lo']:.4f}</td>"
                    f"<td style='padding:6px 12px;text-align:right'>{r['hi']:.4f}</td>"
                    f"<td style='padding:6px 12px;text-align:right'>{r['perc']:.1f}</td>"
                    f"<td style='padding:6px 12px;text-align:right'>{r['rsi']:.1f}</td>"
                    f"<td style='padding:6px 12px'>{sig_badge}</td>"
                    f"</tr>"
                )

            html_table = f"""
            <div style="overflow-x:auto">
            <table style="width:100%;border-collapse:collapse;font-size:14px">
                <thead>
                    <tr style="border-bottom:2px solid #1a1f22">
                        <th style="padding:8px 12px;text-align:left;font-weight:600;color:#99b3be">Пара</th>
                        <th style="padding:8px 12px;text-align:right;font-weight:600;color:#99b3be">Текущее</th>
                        <th style="padding:8px 12px;text-align:right;font-weight:600;color:#99b3be">Медиана</th>
                        <th style="padding:8px 12px;text-align:right;font-weight:600;color:#99b3be">Lo({config['oversold_percentile']}%)</th>
                        <th style="padding:8px 12px;text-align:right;font-weight:600;color:#99b3be">Hi({config['overbought_percentile']}%)</th>
                        <th style="padding:8px 12px;text-align:right;font-weight:600;color:#99b3be">%</th>
                        <th style="padding:8px 12px;text-align:right;font-weight:600;color:#99b3be">RSI</th>
                        <th style="padding:8px 12px;text-align:left;font-weight:600;color:#99b3be">Сигнал</th>
                    </tr>
                </thead>
                <tbody>
                    {table_rows}
                </tbody>
            </table>
            </div>
            """
            st.markdown(html_table, unsafe_allow_html=True)

    # ────────────────────────────────────────────────────────────
    # Tab: Settings
    # ────────────────────────────────────────────────────────────
    elif st.session_state._active_tab == 3:
        st.subheader("Конфигурация")

        cfg = load_config()
        col1, col2 = st.columns(2)
        with col1:
            st.markdown(
                f"**Монеты**  \n{coin_list_md(coins)}",
                unsafe_allow_html=True,
            )
            lo = st.number_input(
                "Перцентиль перепроданности",
                value=cfg["oversold_percentile"],
                min_value=1,
                max_value=50,
                key="cfg_lo",
            )
            hi = st.number_input(
                "Перцентиль перекупленности",
                value=cfg["overbought_percentile"],
                min_value=50,
                max_value=99,
                key="cfg_hi",
            )
        with col2:
            bc = st.text_input("Базовая валюта", value=cfg["base_currency"], key="cfg_bc")
            st.number_input(
                "Дней истории (устарело — всегда макс)",
                value=cfg.get("lookback_days", 365),
                disabled=True,
            )

        if st.button("💾 Сохранить настройки"):
            cfg["oversold_percentile"] = lo
            cfg["overbought_percentile"] = hi
            cfg["base_currency"] = bc.strip().upper()
            CONFIG_PATH.write_text(yaml.dump(cfg, default_flow_style=False))
            st.success("Настройки сохранены. Перезагружаю данные...")
            st.session_state._force = True
            st.rerun()

        if st.button("⚡ Полный сброс данных"):
            st.session_state._force = True
            st.rerun()

        st.caption("Монеты добавляй/удаляй в боковой панели.")


if __name__ == "__main__":
    main()

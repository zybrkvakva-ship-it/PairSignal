from __future__ import annotations

import sqlite3
import urllib.parse

import streamlit as st

from portfolio_monitor.analysis import analyze_all
from portfolio_monitor.coins import (
    cg_name,
    cg_url,
    coin_list_md,
    ensure_cg_icons,
    icon_html,
    preload_missing_cg_icons,
)
from portfolio_monitor.config import (
    add_coin,
    add_considered,
    load_config,
    remove_coin,
    remove_considered,
    save_config,
    to_portfolio,
)
from portfolio_monitor.db import (
    get_cached_current_price,
    get_global_latest_history_date,
    get_history_age_days,
    init_db,
    is_history_stale,
    load_histories_with_dates,
    load_ohlcv,
    reset_data_cache,
    upsert_current_price,
)
from portfolio_monitor.exchanges import (
    build_exchanges,
    fetch_all_histories,
    fetch_current_prices,
    fetch_one_coin,
)
from portfolio_monitor.paths import MAX_WINDOW
from portfolio_monitor.symbols import normalize_symbol
from portfolio_monitor.ui.charts_tab import render_charts_tab
from portfolio_monitor.ui.disclaimer import render_disclaimer
from portfolio_monitor.ui.fetch_diagnostics import render_fetch_diagnostics
from portfolio_monitor.ui.onboarding import render_onboarding, should_show_onboarding
from portfolio_monitor.ui.overview_tab import render_overview_tab
from portfolio_monitor.ui.settings_tab import render_settings_tab
from portfolio_monitor.ui.sidebar import SidebarActions, render_sidebar
from portfolio_monitor.ui.signals_tab import render_signals_tab
from portfolio_monitor.ui.status import render_history_staleness_notice
from portfolio_monitor.ui.styles import (
    apply_global_styles,
    render_loader_styles,
)
from portfolio_monitor.ui.tabs import render_tab_bar

VERSION = "2.6"


def _load_update(msg: str, pct: float = 0) -> None:
    s = st.session_state.get("_load_status")
    p = st.session_state.get("_load_progress")
    if s is not None:
        s.markdown(msg)
    if p is not None:
        p.progress(min(pct, 1.0))


def do_load(force: bool):
    """Load data: fetch from exchanges, write to SQLite."""
    config = load_config()
    conn = init_db()
    try:
        exchange_order = config.get("exchanges", ["binance"])
        exchanges = build_exchanges(exchange_order)
        coins = list(dict.fromkeys(config["coins"] + config.get("considered", [])))

        return fetch_all_histories(
            config=config,
            conn=conn,
            exchanges=exchanges,
            lookback=MAX_WINDOW,
            exchange_order=exchange_order,
            force=force,
            coins=coins,
            progress_cb=_load_update,
        )
    finally:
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
    try:
        coins = list(dict.fromkeys(config["coins"] + config.get("considered", [])))
        base = config["base_currency"]
        for coin in coins:
            if is_history_stale(conn, f"{coin}/{base}"):
                return True
        return False
    finally:
        conn.close()


def load_current_prices(
    conn: sqlite3.Connection, _exchanges, _exchange_order, _coins_tuple, _base
) -> tuple:
    """Returns (prices_dict, was_live)."""
    coins = list(_coins_tuple)
    result: dict = {}
    need_fetch: list[str] = []
    for coin in coins:
        cached_price = get_cached_current_price(
            conn=conn,
            symbol=coin,
            base_currency=_base,
            max_age_seconds=3600,
        )
        if cached_price is not None:
            result[coin] = cached_price
        else:
            need_fetch.append(coin)
    live_updated = False
    if need_fetch:
        fresh = fetch_current_prices(_exchanges, need_fetch, _base, _exchange_order)
        if fresh:
            live_updated = True
            for coin, price in fresh.items():
                result[coin] = price
                upsert_current_price(
                    conn=conn,
                    symbol=coin,
                    base_currency=_base,
                    price=price,
                )
            conn.commit()
    return result, live_updated


def icon(symbol: str, size: int = 18) -> str:
    return icon_html(symbol, size, st.session_state.get("_cg_icons", {}))


def _cg_name(symbol: str) -> str:
    return cg_name(symbol, st.session_state.setdefault("_cg_search_cache", {}))


def _cg_url(symbol: str) -> str:
    return cg_url(symbol, st.session_state.setdefault("_cg_search_cache", {}))


def _ensure_cg_icons(coins: list[str], conn: sqlite3.Connection | None = None) -> None:
    ensure_cg_icons(
        coins,
        st.session_state.setdefault("_cg_icons", {}),
        conn,
        st.session_state.setdefault("_cg_search_cache", {}),
    )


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

    apply_global_styles()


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
        sym = normalize_symbol(delete_param)
        if sym and sym in config["coins"]:
            remove_coin(sym)
            st.session_state._force = True
        st.query_params.pop("delete")
        st.rerun()
    dc = st.query_params.get("delete_considered")
    if dc:
        sym = normalize_symbol(dc)
        if sym and sym in config.get("considered", []):
            remove_considered(sym)
        st.query_params.pop("delete_considered")
        st.rerun()
    af = st.query_params.get("add_fav")
    if af:
        sym = normalize_symbol(af)
        if sym:
            add_considered(sym)
        st.query_params.pop("add_fav")
        st.rerun()
    tp = st.query_params.get("to_portfolio")
    if tp:
        sym = normalize_symbol(tp)
        if sym:
            to_portfolio(sym)
        st.query_params.pop("to_portfolio")
        st.rerun()

    # ── Data loading ──
    force = st.session_state.pop("_force", False)
    st.session_state["_live_history"] = False
    st.session_state["_live_prices"] = False
    _migrate_null_ohlc(config)
    if force or _needs_fetch():
        with load_box:
            st.markdown("### ⏳ Загрузка данных")
            render_loader_styles()
            st.session_state._load_progress = st.progress(0)
            st.session_state._load_status = st.empty()
            st.session_state._load_status.markdown(
                "Подготовка…<span class='dot'>.</span><span class='dot'>.</span>"
                "<span class='dot'>.</span>",
                unsafe_allow_html=True,
            )
        fetch_result = do_load(force)
        st.session_state["_last_fetch_result"] = fetch_result
        st.session_state["_live_history"] = True
        config = load_config()
        coins = config["coins"]
        considered = config.get("considered", [])
        _tracked = list(dict.fromkeys(coins + considered))
        _icon_conn = init_db()
        try:
            cg_icons = st.session_state.setdefault("_cg_icons", {})
            search_cache = st.session_state.setdefault("_cg_search_cache", {})
            for sym, url in _icon_conn.execute("SELECT symbol, url FROM coin_icons").fetchall():
                cg_icons.setdefault(sym.upper(), url)
            preload_missing_cg_icons(
                _tracked,
                cg_icons,
                _icon_conn,
                st.session_state.get("_load_status"),
                search_cache,
            )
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
        exchanges = build_exchanges(exchange_order)
        coins = config["coins"]
        considered = config.get("considered", [])
        _tracked = list(dict.fromkeys(coins + considered))
        _ensure_cg_icons(_tracked, conn)
        base = config["base_currency"]
        closes, timestamps = load_histories_with_dates(conn, _tracked, base)
        ohlcv = load_ohlcv(conn, _tracked, base)
        usd_prices, prices_live = load_current_prices(
            conn, exchanges, exchange_order, tuple(_tracked), base
        )
        latest_history_date = get_global_latest_history_date(conn, _tracked, base)
        st.session_state["_latest_history_date"] = latest_history_date
        st.session_state["_history_age_days"] = get_history_age_days(latest_history_date)
    finally:
        conn.close()
    if prices_live:
        st.session_state["_live_prices"] = True
    results = analyze_all(config, usd_prices, closes, timestamps)

    # ── Sidebar ──
    history_label = "🟢 Online" if st.session_state.get("_live_history") else "💾 Кэш"
    prices_label = "🟢 Online" if st.session_state.get("_live_prices") else "💾 Кэш"

    latest_dt = st.session_state.get("_latest_history_date")
    latest_label = latest_dt.strftime("%Y-%m-%d") if latest_dt else "нет данных"

    refresh_requested = render_sidebar(
        version=VERSION,
        coins=coins,
        considered=considered,
        prices=usd_prices,
        history_label=history_label,
        prices_label=prices_label,
        latest_label=latest_label,
        icon_fn=icon,
        name_fn=_cg_name,
        url_fn=_cg_url,
        actions=SidebarActions(
            add_coin=add_coin,
            add_considered=add_considered,
            fetch_one_coin=fetch_one_coin,
        ),
    )

    if refresh_requested:
        st.session_state._force = True
        st.rerun()

    render_history_staleness_notice(st.session_state.get("_history_age_days"))

    render_fetch_diagnostics(st.session_state.get("_last_fetch_result"))

    render_disclaimer()

    if should_show_onboarding(results=results, coins=coins):
        render_onboarding(coins=coins)

    TAB_NAMES = ["📈 Обзор", "📉 Графики", "🔔 Сигналы", "⚙️ Настройки"]
    if "_active_tab" not in st.session_state:
        st.session_state._active_tab = 0

    # ── Tab bar ──
    render_tab_bar(TAB_NAMES, st.session_state._active_tab)

    # ────────────────────────────────────────────────────────────
    # Tab: Overview
    # ────────────────────────────────────────────────────────────
    if st.session_state._active_tab == 0:
        render_overview_tab(
            results=results,
            config=config,
            considered=considered,
            icon_fn=icon,
        )

    # ────────────────────────────────────────────────────────────
    # Tab: Charts
    # ────────────────────────────────────────────────────────────
    elif st.session_state._active_tab == 1:
        render_charts_tab(
            results=results,
            config=config,
            ohlcv=ohlcv,
            icon_fn=icon,
        )

    # ────────────────────────────────────────────────────────────
    # Tab: Signals
    # ────────────────────────────────────────────────────────────
    elif st.session_state._active_tab == 2:
        render_signals_tab(
            results=results,
            config=config,
            considered=considered,
            icon_fn=icon,
            ohlcv=ohlcv,
        )

    # ────────────────────────────────────────────────────────────
    # Tab: Settings
    # ────────────────────────────────────────────────────────────
    elif st.session_state._active_tab == 3:
        render_settings_tab(
            config=config,
            coins=coins,
            considered=considered,
            coin_list_md_fn=coin_list_md,
            save_config_fn=save_config,
            reset_data_cache_fn=reset_data_cache,
            fetch_one_coin_fn=fetch_one_coin,
        )


if __name__ == "__main__":
    main()

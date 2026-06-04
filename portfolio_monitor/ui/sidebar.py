from __future__ import annotations

import html
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass

import streamlit as st

from portfolio_monitor.symbols import normalize_symbol

IconFn = Callable[[str, int], str]
NameFn = Callable[[str], str]
UrlFn = Callable[[str], str]
AddSymbolFn = Callable[[str], bool]
FetchOneCoinFn = Callable[[str], None]


@dataclass(frozen=True)
class SidebarActions:
    add_coin: AddSymbolFn
    add_considered: AddSymbolFn
    fetch_one_coin: FetchOneCoinFn


def price_label(price: float | None) -> str:
    if price:
        return f"${price:g}"

    return "—"


def chunk_pairs(items: list[str]) -> list[list[str]]:
    return [items[i : i + 2] for i in range(0, len(items), 2)]


def action_link_html(
    *,
    query_param: str,
    symbol: str,
    title: str,
    label: str,
    color: str,
    margin_left: int = 4,
) -> str:
    encoded_symbol = urllib.parse.quote(symbol.upper().strip())

    return (
        f"<a href='?{query_param}={encoded_symbol}' target='_top' "
        f"title='{html.escape(title)}' "
        f"style='color:{color};text-decoration:none;"
        f"margin-left:{margin_left}px;font-size:11px'>{label}</a>"
    )


def build_coin_card_html(
    *,
    symbol: str,
    price: float | None,
    icon_html: str,
    coin_name: str,
    coin_url: str,
    action_links: str,
) -> str:
    safe_symbol = html.escape(symbol.upper().strip())
    safe_name = html.escape(coin_name)
    safe_url = html.escape(coin_url, quote=True)
    safe_price = html.escape(price_label(price))

    return (
        "<div style='font-size:13px;line-height:1.5'>"
        f"<div>{icon_html} "
        f"<a href='{safe_url}' "
        "target='_blank' style='color:inherit;text-decoration:none'>"
        f"<b>{safe_symbol}</b></a>"
        f"{action_links}</div>"
        "<div style='color:#94a3b8;font-size:11px;padding-left:20px'>"
        f"{safe_name} <span style='color:#64748b'>{safe_price}</span></div>"
        "</div>"
    )


def build_considered_action_links(symbol: str) -> str:
    return action_link_html(
        query_param="to_portfolio",
        symbol=symbol,
        title="В портфель",
        label="💼",
        color="#22c55e",
        margin_left=4,
    ) + action_link_html(
        query_param="delete_considered",
        symbol=symbol,
        title="Убрать",
        label="❌",
        color="#ef4444",
        margin_left=2,
    )


def build_portfolio_action_links(symbol: str) -> str:
    return action_link_html(
        query_param="add_fav",
        symbol=symbol,
        title="В избранное",
        label="⭐",
        color="#fbbf24",
        margin_left=4,
    ) + action_link_html(
        query_param="delete",
        symbol=symbol,
        title="Удалить",
        label="❌",
        color="#ef4444",
        margin_left=2,
    )


def render_coin_grid(
    *,
    coins: list[str],
    prices: dict,
    icon_fn: IconFn,
    name_fn: NameFn,
    url_fn: UrlFn,
    action_links_fn: Callable[[str], str],
) -> None:
    for row in chunk_pairs(coins):
        cols = st.columns(2)

        for col_index, symbol in enumerate(row):
            with cols[col_index]:
                st.markdown(
                    build_coin_card_html(
                        symbol=symbol,
                        price=prices.get(symbol),
                        icon_html=icon_fn(symbol, 16),
                        coin_name=name_fn(symbol),
                        coin_url=url_fn(symbol),
                        action_links=action_links_fn(symbol),
                    ),
                    unsafe_allow_html=True,
                )


def _handle_add_symbol(
    *,
    raw_value: str,
    add_fn: AddSymbolFn,
    fetch_one_coin_fn: FetchOneCoinFn,
    clear_flag_name: str,
) -> None:
    symbol = normalize_symbol(raw_value)

    if not symbol:
        st.error("Некорректный тикер. Используй только A-Z, 0-9, '.', '_' или '-'.")
        return

    added = add_fn(symbol)

    if added:
        st.session_state[clear_flag_name] = True
        fetch_one_coin_fn(symbol)
        st.rerun()

    st.caption(f"{symbol} уже в списке")


def render_sidebar(
    *,
    version: str,
    coins: list[str],
    considered: list[str],
    prices: dict,
    history_label: str,
    prices_label: str,
    latest_label: str,
    icon_fn: IconFn,
    name_fn: NameFn,
    url_fn: UrlFn,
    actions: SidebarActions,
) -> bool:
    """Render sidebar. Returns True when user clicked refresh."""

    with st.sidebar:
        st.title("📊 Portfolio Monitor")
        st.caption(f"Отслеживается {len(coins)} монет")

        refresh_requested = st.button(
            "🔄 Обновить данные",
            type="primary",
            use_container_width=True,
        )

        st.caption(
            f"📈 История: {history_label} · посл. свеча: {latest_label}  |  💰 Цены: {prices_label}"
        )

        st.divider()
        st.subheader("⭐ Избранное")

        render_coin_grid(
            coins=considered,
            prices=prices,
            icon_fn=icon_fn,
            name_fn=name_fn,
            url_fn=url_fn,
            action_links_fn=build_considered_action_links,
        )

        if st.session_state.pop("_clear_new_considered", False):
            st.session_state.pop("new_considered", None)

        new_considered = st.text_input(
            "Добавить в избранное",
            placeholder="например INJ",
            label_visibility="collapsed",
            key="new_considered",
        )

        if st.button("⭐ Добавить", use_container_width=True):
            _handle_add_symbol(
                raw_value=new_considered,
                add_fn=actions.add_considered,
                fetch_one_coin_fn=actions.fetch_one_coin,
                clear_flag_name="_clear_new_considered",
            )

        st.divider()
        st.subheader("💼 Монеты портфеля")

        render_coin_grid(
            coins=coins,
            prices=prices,
            icon_fn=icon_fn,
            name_fn=name_fn,
            url_fn=url_fn,
            action_links_fn=build_portfolio_action_links,
        )

        if st.session_state.pop("_clear_new_coin", False):
            st.session_state.pop("new_coin", None)

        new_coin = st.text_input(
            "Добавить монету",
            placeholder="например INJ",
            label_visibility="collapsed",
            key="new_coin",
        )

        if st.button("➕ Добавить", use_container_width=True, type="primary"):
            _handle_add_symbol(
                raw_value=new_coin,
                add_fn=actions.add_coin,
                fetch_one_coin_fn=actions.fetch_one_coin,
                clear_flag_name="_clear_new_coin",
            )

        st.divider()
        st.caption(f"📦 Portfolio Monitor v{version}")

    return refresh_requested

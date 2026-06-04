from __future__ import annotations

import pandas as pd
import streamlit as st

from portfolio_monitor.db import (
    coin_history_stats_to_row,
    delete_coin_data,
    format_bytes,
    get_all_coin_history_stats,
    get_database_stats,
    init_db,
)


def render_database_metrics(
    *,
    coins: list[str],
    base_currency: str,
) -> None:
    conn = init_db()

    try:
        db_stats = get_database_stats(conn)
        history_stats = get_all_coin_history_stats(
            conn,
            coins=coins,
            base_currency=base_currency,
        )
    finally:
        conn.close()

    stale_count = sum(1 for row in history_stats if row.is_stale)
    missing_count = sum(1 for row in history_stats if row.candles == 0)

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Размер БД", format_bytes(db_stats.size_bytes))
    col2.metric("OHLCV rows", db_stats.prices_rows)
    col3.metric("Stale монет", stale_count)
    col4.metric("Missing монет", missing_count)


def render_coin_history_table(
    *,
    coins: list[str],
    base_currency: str,
) -> None:
    conn = init_db()

    try:
        stats = get_all_coin_history_stats(
            conn,
            coins=coins,
            base_currency=base_currency,
        )
    finally:
        conn.close()

    rows = [coin_history_stats_to_row(row) for row in stats]

    if not rows:
        st.caption("Нет монет для отображения.")
        return

    st.dataframe(
        pd.DataFrame(rows),
        use_container_width=True,
        hide_index=True,
    )


def render_coin_data_actions(
    *,
    coins: list[str],
    base_currency: str,
    fetch_one_coin_fn,
) -> None:
    st.markdown("##### Действия с данными монеты")

    if not coins:
        st.caption("Нет монет для действий.")
        return

    selected_coin = st.selectbox(
        "Монета",
        coins,
        key="data_action_coin",
    )

    action_col1, action_col2 = st.columns(2)

    with action_col1:
        if st.button(
            "🔄 Обновить выбранную монету",
            use_container_width=True,
        ):
            fetch_one_coin_fn(selected_coin)
            st.success(f"{selected_coin}: данные обновлены.")
            st.rerun()

    with action_col2:
        confirm_delete = st.checkbox(
            f"Подтвердить удаление данных {selected_coin}",
            key="confirm_delete_coin_data",
        )

        if st.button(
            "🗑️ Очистить данные монеты",
            use_container_width=True,
            disabled=not confirm_delete,
        ):
            conn = init_db()

            try:
                deleted = delete_coin_data(
                    conn,
                    coin=selected_coin,
                    base_currency=base_currency,
                )
            finally:
                conn.close()

            st.success(
                f"{selected_coin}: удалено "
                f"{deleted['history_rows']} history rows и "
                f"{deleted['current_price_rows']} current price rows."
            )
            st.rerun()


def render_data_management_section(
    *,
    coins: list[str],
    considered: list[str],
    base_currency: str,
    fetch_one_coin_fn,
) -> None:
    tracked = list(dict.fromkeys(coins + considered))

    st.divider()
    st.subheader("Управление локальными данными")

    with st.expander("Показать состояние базы данных", expanded=False):
        render_database_metrics(
            coins=tracked,
            base_currency=base_currency,
        )

        st.markdown("##### История по монетам")

        render_coin_history_table(
            coins=tracked,
            base_currency=base_currency,
        )

        render_coin_data_actions(
            coins=tracked,
            base_currency=base_currency,
            fetch_one_coin_fn=fetch_one_coin_fn,
        )

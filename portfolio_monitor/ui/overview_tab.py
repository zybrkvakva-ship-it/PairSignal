from __future__ import annotations

from collections.abc import Callable

import streamlit as st

from portfolio_monitor.ui.copy import empty_state_text
from portfolio_monitor.ui.empty_states import render_empty_state
from portfolio_monitor.ui.signals import (
    enrich_signal_strengths,
    partition_by_strength,
    render_signal_cards,
)

IconFn = Callable[[str, int], str]


def split_buy_sell_signals(
    results: list[dict],
    *,
    lo_pct: int,
    hi_pct: int,
    filter_tokens: list[str] | None = None,
) -> tuple[list[dict], list[dict]]:
    filter_tokens = filter_tokens or []

    buy_signals = sorted(
        (
            row
            for row in results
            if row["perc"] <= lo_pct
            and (not filter_tokens or row["c1"] in filter_tokens or row["c2"] in filter_tokens)
        ),
        key=lambda x: x["perc"],
    )

    sell_signals = sorted(
        (
            row
            for row in results
            if row["perc"] >= hi_pct
            and (not filter_tokens or row["c1"] in filter_tokens or row["c2"] in filter_tokens)
        ),
        key=lambda x: -x["perc"],
    )

    return buy_signals, sell_signals


def render_overview_tab(
    *,
    results: list[dict],
    config: dict,
    considered: list[str],
    icon_fn: IconFn,
) -> None:
    if not results:
        title, body = empty_state_text("results")
        render_empty_state(title=title, body=body)
        return

    st.subheader("Сигналы на свап")

    lo_pct = config["oversold_percentile"]
    hi_pct = config["overbought_percentile"]

    if considered:
        watch_results = [
            row for row in results if row["c1"] in considered or row["c2"] in considered
        ]

        if watch_results:
            watch_results = enrich_signal_strengths(
                watch_results,
                lo_pct,
                hi_pct,
            )

            st.subheader("⭐ Избранное")

            w_buy = sorted(
                (row for row in watch_results if row["perc"] <= lo_pct),
                key=lambda x: x["perc"],
            )
            w_sell = sorted(
                (row for row in watch_results if row["perc"] >= hi_pct),
                key=lambda x: -x["perc"],
            )

            w_buy_col, w_sell_col = st.columns(2)

            with w_buy_col:
                st.markdown("###### Покупка")
                if w_buy:
                    render_signal_cards(w_buy, True, icon_fn)
                else:
                    st.caption("Нет сигналов")

            with w_sell_col:
                st.markdown("###### Продажа")
                if w_sell:
                    render_signal_cards(w_sell, False, icon_fn)
                else:
                    st.caption("Нет сигналов")

            st.divider()

    all_tokens = sorted(set(token for row in results for token in [row["c1"], row["c2"]]))

    filter_tokens = st.multiselect(
        "Фильтр по токенам",
        all_tokens,
        key="chart_token_filter",
        placeholder="Все токены",
        label_visibility="collapsed",
    )

    buy_signals, sell_signals = split_buy_sell_signals(
        results,
        lo_pct=lo_pct,
        hi_pct=hi_pct,
        filter_tokens=filter_tokens,
    )

    buy_signals = enrich_signal_strengths(
        buy_signals,
        lo_pct,
        hi_pct,
    )
    sell_signals = enrich_signal_strengths(
        sell_signals,
        lo_pct,
        hi_pct,
    )

    buy_clean, buy_emerging = partition_by_strength(buy_signals)
    sell_clean, sell_emerging = partition_by_strength(sell_signals)

    if buy_clean or sell_clean:
        st.subheader("⚡ Сильные сигналы")

        buy_col, sell_col = st.columns(2)

        with buy_col:
            st.markdown("###### Покупка")
            if buy_clean:
                render_signal_cards(buy_clean, True, icon_fn)
            else:
                st.caption("Нет чистых сигналов")

        with sell_col:
            st.markdown("###### Продажа")
            if sell_clean:
                render_signal_cards(sell_clean, False, icon_fn)
            else:
                st.caption("Нет чистых сигналов")

    if buy_emerging or sell_emerging:
        st.subheader("🌱 Слабые сигналы")

        buy_col, sell_col = st.columns(2)

        with buy_col:
            st.markdown("###### Покупка")
            if buy_emerging:
                render_signal_cards(buy_emerging, True, icon_fn)
            else:
                st.caption("Нет сигналов")

        with sell_col:
            st.markdown("###### Продажа")
            if sell_emerging:
                render_signal_cards(sell_emerging, False, icon_fn)
            else:
                st.caption("Нет сигналов")

    st.divider()
    st.subheader("Быстрая статистика")

    oversold = sum(1 for row in results if row["perc"] <= lo_pct)
    overbought = sum(1 for row in results if row["perc"] >= hi_pct)

    col_a, col_b, col_c = st.columns(3)
    col_a.metric("Пар отслеживается", len(results))
    col_b.metric("Перепродано", oversold, delta_color="inverse")
    col_c.metric("Перекуплено", overbought, delta_color="inverse")

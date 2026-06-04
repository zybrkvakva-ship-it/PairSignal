from __future__ import annotations

from collections.abc import Callable

import streamlit as st

from portfolio_monitor.ui.backtest import render_backtest_section
from portfolio_monitor.ui.signals import render_signals_table

IconFn = Callable[[str, int], str]


def render_signals_tab(
    *,
    results: list[dict],
    config: dict,
    considered: list[str],
    icon_fn: IconFn,
    ohlcv: dict | None = None,
) -> None:
    if considered:
        watch_results = [
            row for row in results if row["c1"] in considered or row["c2"] in considered
        ]

        if watch_results:
            st.subheader("⭐ Избранное")
            render_signals_table(
                rows=watch_results,
                oversold_percentile=config["oversold_percentile"],
                overbought_percentile=config["overbought_percentile"],
                icon_fn=icon_fn,
            )
            st.divider()

    st.subheader("Все пары")
    render_signals_table(
        rows=results,
        oversold_percentile=config["oversold_percentile"],
        overbought_percentile=config["overbought_percentile"],
        icon_fn=icon_fn,
    )

    if ohlcv is not None:
        render_backtest_section(
            results=results,
            ohlcv=ohlcv,
            config=config,
        )

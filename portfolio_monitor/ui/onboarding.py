from __future__ import annotations

import streamlit as st

from portfolio_monitor.ui.copy import FIRST_RUN_BODY, FIRST_RUN_TITLE


def should_show_onboarding(*, results: list[dict], coins: list[str]) -> bool:
    return not results or len(coins) <= 1


def render_onboarding(*, coins: list[str]) -> None:
    with st.expander(FIRST_RUN_TITLE, expanded=len(coins) <= 1):
        st.markdown(FIRST_RUN_BODY)

        st.markdown(
            """
            **Быстрый старт:**

            1. Добавь 3–5 монет в боковой панели.
            2. Нажми **Обновить данные**.
            3. Открой **Графики** и выбери пару.
            4. Открой **Сигналы** и запусти backtest.
            """
        )

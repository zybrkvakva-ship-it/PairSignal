from __future__ import annotations

import streamlit as st

DISCLAIMER_TEXT = (
    "Это исследовательский инструмент, не финансовый совет. "
    "Сигналы и backtest не учитывают все рыночные риски, комиссии, slippage и funding."
)


def render_disclaimer() -> None:
    st.caption(f"⚠️ {DISCLAIMER_TEXT}")

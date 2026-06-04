from __future__ import annotations

import streamlit as st

DEFAULT_TAB_ACCENTS = ["#22c55e", "#a78bfa", "#f59e0b", "#94a3b8"]


def build_tab_bar_html(
    tab_names: list[str],
    active_index: int,
    accents: list[str] | None = None,
) -> str:
    accents = accents or DEFAULT_TAB_ACCENTS

    tabs = ""

    for i, label in enumerate(tab_names):
        accent = accents[i % len(accents)]
        is_active = i == active_index

        tabs += (
            f'<a href="?tab={i}" target="_top" style="flex:1;text-decoration:none">'
            f'<button type="button" style="--a:{accent};'
            f"background:{'#cfe6e4' if is_active else 'transparent'};"
            f"color:{'#010101' if is_active else '#99b3be'};"
            f"width:100%;padding:10px 0;font-size:14px;font-weight:400;"
            f"letter-spacing:0.5px;border:none;border-radius:59px;"
            f'cursor:pointer;transition:all 0.15s">'
            f"{label}</button></a>"
        )

    return (
        '<div style="display:flex;gap:4px;background:#101618;'
        'border-radius:59px;padding:4px">'
        "<style>.tb a button:hover{"
        "background:#cfe6e4!important;color:#010101!important;}"
        "</style>"
        f'<div class="tb" style="display:flex;flex:1">{tabs}</div>'
        "</div>"
    )


def render_tab_bar(
    tab_names: list[str],
    active_index: int,
    accents: list[str] | None = None,
) -> None:
    st.markdown(
        build_tab_bar_html(tab_names, active_index, accents),
        unsafe_allow_html=True,
    )

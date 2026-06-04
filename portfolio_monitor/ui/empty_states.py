from __future__ import annotations

import streamlit as st


def render_empty_state(
    *,
    title: str,
    body: str,
    action_label: str | None = None,
) -> bool:
    st.markdown(
        f"""
        <div style="
            background:#101618;
            border:1px solid #1a1f22;
            border-radius:16px;
            padding:22px;
            margin:12px 0;
        ">
            <div style="font-size:18px;color:#f6f6f5;margin-bottom:6px">
                {title}
            </div>
            <div style="font-size:14px;color:#99b3be;line-height:1.5">
                {body}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if action_label:
        return st.button(action_label, type="primary")

    return False

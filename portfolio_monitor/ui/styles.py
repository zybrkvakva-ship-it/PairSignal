from __future__ import annotations

import streamlit as st

GLOBAL_CSS = r"""
<style>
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
</style>
"""

LOADER_CSS = r"""
<style>
@keyframes pulse-dot { 0%,100%{opacity:.3} 50%{opacity:1} }
.dot { animation:pulse-dot 1.2s infinite; font-size:1.5rem; }
.dot:nth-child(2) { animation-delay:.2s; }
.dot:nth-child(3) { animation-delay:.4s; }
</style>
"""

REVERSE_BUTTON_CSS = r"""
<style>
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
</style>
"""


def apply_global_styles() -> None:
    st.markdown(GLOBAL_CSS, unsafe_allow_html=True)


def render_loader_styles() -> None:
    st.markdown(LOADER_CSS, unsafe_allow_html=True)


def render_reverse_button_styles() -> None:
    st.markdown(REVERSE_BUTTON_CSS, unsafe_allow_html=True)

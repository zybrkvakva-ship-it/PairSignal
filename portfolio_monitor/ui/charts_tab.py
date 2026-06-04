from __future__ import annotations

import streamlit as st

from portfolio_monitor.analysis import get_ohlcv_ratio
from portfolio_monitor.ui.charts import (
    get_selected_pair_metrics,
    make_candle_chart,
    metric_value,
    percentile_value,
    rsi_value,
)
from portfolio_monitor.ui.copy import empty_state_text
from portfolio_monitor.ui.empty_states import render_empty_state
from portfolio_monitor.ui.styles import render_reverse_button_styles


def all_tokens_from_results(results: list[dict]) -> list[str]:
    return sorted(set(token for row in results for token in [row["c1"], row["c2"]]))


def default_chart_pair(all_tokens: list[str]) -> tuple[str, str]:
    if not all_tokens:
        return "", ""

    c1 = all_tokens[0]
    c2 = all_tokens[1] if len(all_tokens) > 1 else all_tokens[0]

    return c1, c2


def normalize_chart_pair_selection(
    *,
    all_tokens: list[str],
    current_c1: str | None,
    current_c2: str | None,
) -> tuple[str, str]:
    default_c1, default_c2 = default_chart_pair(all_tokens)

    if not all_tokens:
        return "", ""

    c1 = current_c1 if current_c1 in all_tokens else default_c1

    valid_c2_values = [token for token in all_tokens if token != c1]

    if not valid_c2_values:
        return c1, c1

    c2 = current_c2 if current_c2 in valid_c2_values else valid_c2_values[0]

    return c1, c2


def related_pair_results(
    *,
    results: list[dict],
    c1: str,
    c2: str,
    selected_pair: str,
) -> list[dict]:
    inverse_pair = f"{c2}/{c1}"

    return [
        row
        for row in results
        if (row["c1"] in (c1, c2) or row["c2"] in (c1, c2))
        and row["pair"] != selected_pair
        and row["pair"] != inverse_pair
    ]


def related_signal_html(
    *,
    percentile: float,
    oversold_percentile: int,
    overbought_percentile: int,
) -> str:
    if percentile <= oversold_percentile:
        return '<span style="color:#52b7ae">⬤</span> Перепродано'

    if percentile >= overbought_percentile:
        return '<span style="color:#f59e0b">⬤</span> Перекуплено'

    return f'<span style="color:#373c3e">⬤</span> {percentile:.0f}%'


def _render_pair_selector(
    *,
    all_tokens: list[str],
    icon_fn,
) -> tuple[str, str]:
    current_c1, current_c2 = normalize_chart_pair_selection(
        all_tokens=all_tokens,
        current_c1=st.session_state.get("_chart_c1"),
        current_c2=st.session_state.get("_chart_c2"),
    )

    st.session_state._chart_c1 = current_c1
    st.session_state._chart_c2 = current_c2

    st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)

    c1_col, mid_col, c2_col = st.columns([0.4, 0.2, 0.4])

    with mid_col:
        cols = st.columns([0.3, 0.4, 0.3])

        with cols[0]:
            st.markdown(
                f"<div style='text-align:right'>{icon_fn(current_c1, 40)}</div>",
                unsafe_allow_html=True,
            )

        with cols[1]:
            if st.button(
                "⇄",
                key="reverse_btn",
                help="Поменять местами",
                use_container_width=True,
            ):
                c1_value = st.session_state.get("_chart_c1")
                c2_value = st.session_state.get("_chart_c2")

                if c1_value and c2_value:
                    st.session_state._chart_c1 = c2_value
                    st.session_state._chart_c2 = c1_value

                st.rerun()

        with cols[2]:
            st.markdown(
                f"<div style='text-align:left'>{icon_fn(current_c2, 40)}</div>",
                unsafe_allow_html=True,
            )

        render_reverse_button_styles()

    with c1_col:
        c1 = st.selectbox(
            "Токен 1",
            all_tokens,
            key="_chart_c1",
            label_visibility="collapsed",
        )

    with c2_col:
        others = [token for token in all_tokens if token != c1]

        if st.session_state._chart_c2 not in others:
            st.session_state._chart_c2 = others[0] if others else c1

        c2 = st.selectbox(
            "Токен 2",
            others,
            key="_chart_c2",
            label_visibility="collapsed",
        )

    return c1, c2


def _render_chart_metrics(
    *,
    metrics,
    config: dict,
) -> None:
    col1, col2, col3, col4, col5, col6 = st.columns(6)

    col1.metric("Текущее", metric_value(metrics.current))
    col2.metric("Медиана", metric_value(metrics.median))
    col3.metric(
        f"Lo ({config['oversold_percentile']}%)",
        metric_value(metrics.lo),
    )
    col4.metric(
        f"Hi ({config['overbought_percentile']}%)",
        metric_value(metrics.hi),
    )
    col5.metric("Перцентиль", percentile_value(metrics.perc))
    col6.metric("RSI(14)", rsi_value(metrics.rsi))


def _render_selected_pair_signal(
    *,
    metrics,
    c1: str,
    c2: str,
    config: dict,
    icon_fn,
) -> None:
    rsi_label = rsi_value(metrics.rsi)

    if metrics.perc <= config["oversold_percentile"]:
        title_color = "#0d3331"
        bg_grad = "linear-gradient(135deg, #166b60, #7dc9c2)"
        title = f"ПОКУПКА {icon_fn(c1, 18)} {c1} ← ПРОДАЖА {icon_fn(c2, 18)} {c2}"
        desc = (
            f"{c1} недооценена относительно {c2}"
            f" — процентиль {metrics.perc:.0f}%, RSI {rsi_label}."
            f" Исторически это хорошая зона для входа в {c1}."
        )
    elif metrics.perc >= config["overbought_percentile"]:
        title_color = "#2d0d4d"
        bg_grad = "linear-gradient(135deg, #dc2626, #f97316)"
        title = f"ПРОДАЖА {icon_fn(c1, 18)} {c1} → ПОКУПКА {icon_fn(c2, 18)} {c2}"
        desc = (
            f"{c1} переоценена относительно {c2}"
            f" — процентиль {metrics.perc:.0f}%, RSI {rsi_label}."
            f" Рассмотри фиксацию {c1} в пользу {c2}."
        )
    else:
        title_color = "#f6f6f5"
        bg_grad = "linear-gradient(135deg, #4a4f52, #020101)"
        title = f"Нет сигнала — {icon_fn(c1, 18)} {c1} / {icon_fn(c2, 18)} {c2} в нейтральной зоне"
        desc = (
            f"Процентиль {metrics.perc:.0f}%, RSI {rsi_label} — между "
            f"{config['oversold_percentile']}% и "
            f"{config['overbought_percentile']}%."
        )

    st.markdown(
        f'<div style="background:{bg_grad};color:{title_color};'
        f'padding:10px 14px;border-radius:8px 8px 0 0;font-size:16px">'
        f"<b>{title}</b>"
        f"</div>"
        f'<div style="background:#101618;color:#99b3be;'
        f"padding:8px 14px;border-radius:0 0 8px 8px;font-size:14px;"
        f'line-height:1.5">{desc}</div>',
        unsafe_allow_html=True,
    )


def _render_related_pairs(
    *,
    results: list[dict],
    c1: str,
    c2: str,
    selected_pair: str,
    config: dict,
    icon_fn,
) -> None:
    related = related_pair_results(
        results=results,
        c1=c1,
        c2=c2,
        selected_pair=selected_pair,
    )

    if not related:
        return

    related_c1 = sorted(
        [row for row in related if row["c1"] == c1 or row["c2"] == c1],
        key=lambda x: abs(x["perc"] - 50),
        reverse=True,
    )

    related_c2 = sorted(
        [row for row in related if row["c1"] == c2 or row["c2"] == c2],
        key=lambda x: abs(x["perc"] - 50),
        reverse=True,
    )

    cols = st.columns(2)

    with cols[0]:
        if related_c1:
            st.markdown(
                f"### {icon_fn(c1, 22)} {c1}",
                unsafe_allow_html=True,
            )

            for row in related_c1[:6]:
                rc1, rc2 = row["pair"].split("/")
                signal_text = related_signal_html(
                    percentile=row["perc"],
                    oversold_percentile=config["oversold_percentile"],
                    overbought_percentile=config["overbought_percentile"],
                )

                st.markdown(
                    f"{icon_fn(rc1, 14)} {rc1}/{icon_fn(rc2, 14)} {rc2} "
                    f"{signal_text} _({row['perc']:.0f}%)_",
                    unsafe_allow_html=True,
                )

    with cols[1]:
        if related_c2:
            st.markdown(
                f"### {icon_fn(c2, 22)} {c2}",
                unsafe_allow_html=True,
            )

            for row in related_c2[:6]:
                rc1, rc2 = row["pair"].split("/")
                signal_text = related_signal_html(
                    percentile=row["perc"],
                    oversold_percentile=config["oversold_percentile"],
                    overbought_percentile=config["overbought_percentile"],
                )

                st.markdown(
                    f"{icon_fn(rc1, 14)} {rc1}/{icon_fn(rc2, 14)} {rc2} "
                    f"{signal_text} _({row['perc']:.0f}%)_",
                    unsafe_allow_html=True,
                )


def render_charts_tab(
    *,
    results: list[dict],
    config: dict,
    ohlcv: dict,
    icon_fn,
) -> None:
    all_tokens = all_tokens_from_results(results)

    if not all_tokens:
        title, body = empty_state_text("chart")
        render_empty_state(title=title, body=body)
        return

    c1, c2 = _render_pair_selector(
        all_tokens=all_tokens,
        icon_fn=icon_fn,
    )

    selected_pair = f"{c1}/{c2}"

    dates, opens, highs, lows, closes_ratio = get_ohlcv_ratio(c1, c2, ohlcv)

    if len(dates) <= 1:
        title, body = empty_state_text("chart")
        render_empty_state(title=title, body=body)
        return

    metrics = get_selected_pair_metrics(
        results,
        c1=c1,
        c2=c2,
        closes_ratio=closes_ratio,
    )

    if not metrics:
        st.info("Нет данных анализа для этой пары.")
        return

    fig = make_candle_chart(
        dates,
        opens,
        highs,
        lows,
        closes_ratio,
        metrics.lo,
        metrics.hi,
        metrics.median,
        metrics.current,
        c1,
        c2,
        lo_pct=config["oversold_percentile"],
        hi_pct=config["overbought_percentile"],
    )

    st.plotly_chart(
        fig,
        use_container_width=True,
        key=f"chart_{c1}_{c2}",
    )

    _render_chart_metrics(
        metrics=metrics,
        config=config,
    )

    st.divider()

    st.markdown(
        f"### Сигналы для {icon_fn(c1, 22)} {c1} / {icon_fn(c2, 22)} {c2}",
        unsafe_allow_html=True,
    )

    signal_col1, signal_col2 = st.columns([1, 2])

    with signal_col1:
        _render_selected_pair_signal(
            metrics=metrics,
            c1=c1,
            c2=c2,
            config=config,
            icon_fn=icon_fn,
        )

    with signal_col2:
        _render_related_pairs(
            results=results,
            c1=c1,
            c2=c2,
            selected_pair=selected_pair,
            config=config,
            icon_fn=icon_fn,
        )

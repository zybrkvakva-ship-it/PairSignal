from __future__ import annotations

import urllib.parse
from collections.abc import Callable
from enum import StrEnum

import streamlit as st

IconFn = Callable[[str, int], str]


class SignalKind(StrEnum):
    OVERSOLD = "oversold"
    OVERBOUGHT = "overbought"
    NEUTRAL = "neutral"


def get_signal_kind(
    percentile: float,
    oversold_percentile: int,
    overbought_percentile: int,
) -> SignalKind:
    if percentile <= oversold_percentile:
        return SignalKind.OVERSOLD

    if percentile >= overbought_percentile:
        return SignalKind.OVERBOUGHT

    return SignalKind.NEUTRAL


def get_signal_strength(
    percentile: float,
    oversold_percentile: int,
    overbought_percentile: int,
) -> int:
    kind = get_signal_kind(
        percentile,
        oversold_percentile,
        overbought_percentile,
    )

    if kind == SignalKind.OVERSOLD:
        if oversold_percentile <= 0:
            return 1
        return max(1, min(5, round((1 - percentile / oversold_percentile) * 5)))

    if kind == SignalKind.OVERBOUGHT:
        denominator = 100 - overbought_percentile
        if denominator <= 0:
            return 1
        return max(1, min(5, round((percentile - overbought_percentile) / denominator * 5)))

    return 1


def enrich_signal_strengths(
    signals: list[dict],
    oversold_percentile: int,
    overbought_percentile: int,
) -> list[dict]:
    enriched = []

    for signal in signals:
        row = dict(signal)
        row["_n"] = get_signal_strength(
            row["perc"],
            oversold_percentile,
            overbought_percentile,
        )
        enriched.append(row)

    return enriched


def partition_by_strength(
    signals: list[dict],
    strong_min: int = 4,
) -> tuple[list[dict], list[dict]]:
    strong = [signal for signal in signals if signal.get("_n", 1) >= strong_min]
    weak = [signal for signal in signals if signal.get("_n", 1) < strong_min]

    return strong, weak


def signal_badge_html(
    percentile: float,
    oversold_percentile: int,
    overbought_percentile: int,
) -> str:
    kind = get_signal_kind(
        percentile,
        oversold_percentile,
        overbought_percentile,
    )

    if kind == SignalKind.OVERSOLD:
        return (
            '<span style="background:linear-gradient(135deg, #166b60, #7dc9c2);'
            "color:#0d3331;padding:2px 10px;border-radius:10px;font-size:12px;"
            'font-weight:600">ПЕРЕПРОДАНО</span>'
        )

    if kind == SignalKind.OVERBOUGHT:
        return (
            '<span style="background:linear-gradient(135deg, #dc2626, #f97316);'
            "color:#4a1a1a;padding:2px 10px;border-radius:10px;font-size:12px;"
            'font-weight:600">ПЕРЕКУПЛЕНО</span>'
        )

    return (
        '<span style="background:#373c3e;color:#99b3be;'
        "padding:2px 10px;border-radius:10px;font-size:12px;"
        'font-weight:600">норма</span>'
    )


def render_signal_cards(
    signals: list[dict],
    is_buy: bool,
    icon_fn: IconFn,
) -> None:
    for row_idx in range(0, len(signals), 2):
        row = signals[row_idx : row_idx + 2]
        cols = st.columns(2)

        for col_idx, signal in enumerate(row):
            with cols[col_idx]:
                pair = signal["pair"]
                c1 = signal["c1"]
                c2 = signal["c2"]
                n = signal.get("_n", 1)

                if is_buy:
                    bg = [
                        "linear-gradient(135deg, #7dc9c2, #e6f5f4)",
                        "linear-gradient(135deg, #52b7ae, #cfe6e4)",
                        "linear-gradient(135deg, #3a9e91, #a8dbd7)",
                        "linear-gradient(135deg, #2a857a, #7dc9c2)",
                        "linear-gradient(135deg, #166b60, #52b7ae)",
                    ][n - 1]
                    fg = "#0d3331"
                    arrow = "←"
                    dot_color = [
                        "#7dc9c2",
                        "#52b7ae",
                        "#3a9e91",
                        "#2a857a",
                        "#1a6c62",
                    ][n - 1]
                else:
                    bg = [
                        "linear-gradient(135deg, #f87171, #fef3c7)",
                        "linear-gradient(135deg, #ef4444, #fde68a)",
                        "linear-gradient(135deg, #dc2626, #fcd34d)",
                        "linear-gradient(135deg, #b91c1c, #fbbf24)",
                        "linear-gradient(135deg, #991b1b, #f59e0b)",
                    ][n - 1]
                    fg = "#4a1a1a"
                    arrow = "→"
                    dot_color = [
                        "#d9b3ff",
                        "#bf80ff",
                        "#a64dff",
                        "#8c1aff",
                        "#7300e6",
                    ][n - 1]

                dots = "".join(
                    f'<span style="color:{dot_color}">●</span>' for _ in range(n)
                ) + "".join("○" for _ in range(5 - n))

                st.markdown(
                    f'<a href="?chart={urllib.parse.quote(pair)}" target="_top"'
                    f' style="background:{bg};color:{fg};text-decoration:none;'
                    f"width:100%;padding:9px 14px;border-radius:8px;"
                    f"font-size:14px;cursor:pointer;text-align:left;"
                    f'font-family:inherit;display:flex;align-items:center;gap:4px">'
                    f"{icon_fn(c1, 16)} {c1} {arrow} {icon_fn(c2, 16)} {c2}  {dots}</a>",
                    unsafe_allow_html=True,
                )


def render_signals_table(
    rows: list[dict],
    oversold_percentile: int,
    overbought_percentile: int,
    icon_fn: IconFn,
) -> None:
    if not rows:
        st.caption("Нет данных для отображения.")
        return

    table_rows = ""

    for row in sorted(rows, key=lambda x: x["pair"]):
        c1, c2 = row["pair"].split("/")
        sig_badge = signal_badge_html(
            row["perc"],
            oversold_percentile,
            overbought_percentile,
        )

        rsi_value = row.get("rsi")
        rsi_label = f"{rsi_value:.1f}" if rsi_value is not None else "—"

        table_rows += (
            "<tr>"
            f"<td style='padding:6px 12px;white-space:nowrap'>"
            f"{icon_fn(c1, 16)} {c1} / {icon_fn(c2, 16)} {c2}</td>"
            f"<td style='padding:6px 12px;text-align:right'>{row['current']:.4f}</td>"
            f"<td style='padding:6px 12px;text-align:right'>{row['median']:.4f}</td>"
            f"<td style='padding:6px 12px;text-align:right'>{row['lo']:.4f}</td>"
            f"<td style='padding:6px 12px;text-align:right'>{row['hi']:.4f}</td>"
            f"<td style='padding:6px 12px;text-align:right'>{row['perc']:.1f}</td>"
            f"<td style='padding:6px 12px;text-align:right'>{rsi_label}</td>"
            f"<td style='padding:6px 12px'>{sig_badge}</td>"
            "</tr>"
        )

    html_table = f"""
    <div style="overflow-x:auto">
    <table style="width:100%;border-collapse:collapse;font-size:14px">
        <thead>
            <tr style="border-bottom:2px solid #1a1f22">
                <th style="padding:8px 12px;text-align:left;font-weight:600;color:#99b3be">Пара</th>
                <th style="padding:8px 12px;text-align:right;font-weight:600;color:#99b3be">Текущее</th>
                <th style="padding:8px 12px;text-align:right;font-weight:600;color:#99b3be">Медиана</th>
                <th style="padding:8px 12px;text-align:right;font-weight:600;color:#99b3be">Lo({oversold_percentile}%)</th>
                <th style="padding:8px 12px;text-align:right;font-weight:600;color:#99b3be">Hi({overbought_percentile}%)</th>
                <th style="padding:8px 12px;text-align:right;font-weight:600;color:#99b3be">%</th>
                <th style="padding:8px 12px;text-align:right;font-weight:600;color:#99b3be">RSI</th>
                <th style="padding:8px 12px;text-align:left;font-weight:600;color:#99b3be">Сигнал</th>
            </tr>
        </thead>
        <tbody>{table_rows}</tbody>
    </table>
    </div>
    """

    st.markdown(html_table, unsafe_allow_html=True)

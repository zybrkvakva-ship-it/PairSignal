from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from portfolio_monitor.analysis import _rsi_series


@dataclass(frozen=True)
class PairMetrics:
    pair: str
    c1: str
    c2: str
    current: float
    median: float
    lo: float
    hi: float
    perc: float
    rsi: float | None


def selected_pair_rsi(closes_ratio: list[float], period: int = 14) -> float | None:
    if not closes_ratio:
        return None

    rsi_series = _rsi_series(np.array(closes_ratio, dtype=float), period=period)

    if rsi_series is None:
        return None

    latest = rsi_series[-1]

    if np.isnan(latest):
        return None

    return float(latest)


def find_pair_result(
    results: list[dict],
    c1: str,
    c2: str,
) -> tuple[dict | None, bool]:
    direct_pair = f"{c1}/{c2}"
    inverse_pair = f"{c2}/{c1}"

    direct = next((row for row in results if row["pair"] == direct_pair), None)

    if direct:
        return direct, False

    inverse = next((row for row in results if row["pair"] == inverse_pair), None)

    if inverse:
        return inverse, True

    return None, False


def pair_metrics_from_result(
    result: dict,
    *,
    selected_c1: str,
    selected_c2: str,
    is_inverse: bool,
    selected_rsi: float | None,
) -> PairMetrics:
    if not is_inverse:
        return PairMetrics(
            pair=f"{selected_c1}/{selected_c2}",
            c1=selected_c1,
            c2=selected_c2,
            current=float(result["current"]),
            median=float(result["median"]),
            lo=float(result["lo"]),
            hi=float(result["hi"]),
            perc=float(result["perc"]),
            rsi=selected_rsi,
        )

    lo = 1 / result["hi"] if result["hi"] else 0
    hi = 1 / result["lo"] if result["lo"] else 0
    median = 1 / result["median"] if result["median"] else 0
    current = 1 / result["current"] if result["current"] else 0

    return PairMetrics(
        pair=f"{selected_c1}/{selected_c2}",
        c1=selected_c1,
        c2=selected_c2,
        current=float(current),
        median=float(median),
        lo=float(lo),
        hi=float(hi),
        perc=float(100 - result["perc"]),
        rsi=selected_rsi,
    )


def get_selected_pair_metrics(
    results: list[dict],
    *,
    c1: str,
    c2: str,
    closes_ratio: list[float],
) -> PairMetrics | None:
    result, is_inverse = find_pair_result(results, c1, c2)

    if not result:
        return None

    return pair_metrics_from_result(
        result,
        selected_c1=c1,
        selected_c2=c2,
        is_inverse=is_inverse,
        selected_rsi=selected_pair_rsi(closes_ratio),
    )


def make_candle_chart(
    dates: list,
    opens: list,
    highs: list,
    lows: list,
    closes: list,
    lo: float,
    hi: float,
    median: float,
    current: float,
    c1: str,
    c2: str,
    *,
    lo_pct: int = 10,
    hi_pct: int = 90,
) -> go.Figure:
    r_min, r_max = min(lows), max(highs)
    y_pad = (r_max - r_min) * 0.05 or r_min * 0.02

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        row_heights=[0.7, 0.3],
        vertical_spacing=0.04,
    )

    fig.add_trace(
        go.Candlestick(
            x=dates,
            open=opens,
            high=highs,
            low=lows,
            close=closes,
            name=f"{c1}/{c2}",
            increasing_line_color="#22c55e",
            decreasing_line_color="#ef4444",
        ),
        row=1,
        col=1,
    )

    fig.add_hline(
        y=median,
        line_dash="dot",
        line_color="#94a3b8",
        opacity=0.6,
        annotation_text="Медиана",
        row=1,
    )

    fig.add_hrect(
        y0=hi,
        y1=r_max + y_pad,
        fillcolor="red",
        opacity=0.08,
        line_width=0,
        annotation_text=f"Перекуплено (hi {hi:.4f})",
        annotation_position="top left",
        row=1,
    )
    fig.add_hline(
        y=hi,
        line_dash="dash",
        line_color="#ef4444",
        opacity=0.7,
        annotation_text=f"Hi({hi_pct}%)",
        row=1,
    )

    fig.add_hrect(
        y0=r_min - y_pad,
        y1=lo,
        fillcolor="green",
        opacity=0.08,
        line_width=0,
        annotation_text=f"Перепродано (lo {lo:.4f})",
        annotation_position="bottom left",
        row=1,
    )
    fig.add_hline(
        y=lo,
        line_dash="dash",
        line_color="#22c55e",
        opacity=0.7,
        annotation_text=f"Lo({lo_pct}%)",
        row=1,
    )

    if dates:
        fig.add_trace(
            go.Scatter(
                x=[dates[-1]],
                y=[current],
                mode="markers",
                marker=dict(size=10, color="#fbbf24", symbol="star"),
                name=f"{current:.4f}",
            ),
            row=1,
            col=1,
        )

    closes_arr = np.array(closes, dtype=float)
    rsi_vals = _rsi_series(closes_arr)

    if rsi_vals is not None:
        fig.add_trace(
            go.Scatter(
                x=dates,
                y=rsi_vals,
                mode="lines",
                line=dict(color="#a78bfa", width=1.5),
                name="RSI(14)",
            ),
            row=2,
            col=1,
        )

        fig.add_hrect(
            y0=70,
            y1=100,
            fillcolor="red",
            opacity=0.08,
            line_width=0,
            row=2,
        )
        fig.add_hrect(
            y0=0,
            y1=30,
            fillcolor="green",
            opacity=0.08,
            line_width=0,
            row=2,
        )
        fig.add_hline(
            y=70,
            line_dash="dash",
            line_color="#ef4444",
            opacity=0.5,
            row=2,
        )
        fig.add_hline(
            y=30,
            line_dash="dash",
            line_color="#22c55e",
            opacity=0.5,
            row=2,
        )
        fig.add_hline(
            y=50,
            line_dash="dot",
            line_color="#6b7280",
            opacity=0.3,
            row=2,
        )

        if not np.isnan(rsi_vals[-1]):
            fig.add_trace(
                go.Scatter(
                    x=[dates[-1]],
                    y=[rsi_vals[-1]],
                    mode="markers",
                    marker=dict(size=8, color="#fbbf24", symbol="star"),
                    name=f"RSI {rsi_vals[-1]:.1f}",
                ),
                row=2,
                col=1,
            )

    fig.update_layout(
        title=f"{c1} / {c2}",
        xaxis_rangeslider_visible=False,
        xaxis_title="",
        yaxis_title=f"{c1}/{c2}",
        yaxis2_title="RSI",
        template="plotly_dark",
        hovermode="x unified",
        height=600,
        margin=dict(l=40, r=16, t=50, b=20),
        font=dict(color="#f6f6f5"),
        paper_bgcolor="#020101",
        plot_bgcolor="#020101",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
        ),
    )

    fig.update_yaxes(range=[0, 100], row=2, col=1)

    return fig


def metric_value(value: float | None, precision: int = 4) -> str:
    if value is None:
        return "—"

    return f"{value:.{precision}f}"


def rsi_value(value: float | None) -> str:
    if value is None:
        return "—"

    return f"{value:.1f}"


def percentile_value(value: float | None) -> str:
    if value is None:
        return "—"

    return f"{value:.1f}%"

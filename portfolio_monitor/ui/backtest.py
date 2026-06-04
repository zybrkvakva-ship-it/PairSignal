from __future__ import annotations

import pandas as pd
import streamlit as st

from portfolio_monitor.backtest import (
    BacktestRunConfig,
    BacktestRunResult,
    SignalSide,
    backtest_overview_metrics,
    backtest_pair_trades,
    backtest_summaries_to_csv,
    backtest_trades_to_csv,
    build_backtest_cache_key,
    filter_backtest_summaries,
    run_backtest_with_timing,
    summaries_to_rows,
    top_backtest_summaries,
)
from portfolio_monitor.ui.copy import BACKTEST_LIMITATIONS

SIDE_LABELS = {
    "Покупка c1 / продажа c2": SignalSide.OVERSOLD,
    "Продажа c1 / покупка c2": SignalSide.OVERBOUGHT,
}

BACKTEST_CACHE_STATE_KEY = "_bt_cache"
BACKTEST_LAST_RESULT_STATE_KEY = "_bt_last_result"


def _backtest_cache() -> dict:
    return st.session_state.setdefault(BACKTEST_CACHE_STATE_KEY, {})


def _get_cached_backtest_result(cache_key: str) -> BacktestRunResult | None:
    return _backtest_cache().get(cache_key)


def _store_backtest_result(result: BacktestRunResult) -> None:
    _backtest_cache()[result.cache_key] = result
    st.session_state[BACKTEST_LAST_RESULT_STATE_KEY] = result


def run_or_load_cached_backtest(
    *,
    results: list[dict],
    ohlcv: dict,
    run_config: BacktestRunConfig,
) -> BacktestRunResult:
    cache_key = build_backtest_cache_key(
        results=results,
        ohlcv=ohlcv,
        config=run_config,
    )

    cached = _get_cached_backtest_result(cache_key)

    if cached:
        result = BacktestRunResult(
            cache_key=cache_key,
            summaries=cached.summaries,
            elapsed_seconds=cached.elapsed_seconds,
            from_cache=True,
        )
        st.session_state[BACKTEST_LAST_RESULT_STATE_KEY] = result
        return result

    with st.spinner("Считаю backtest…"):
        summaries, elapsed = run_backtest_with_timing(
            results=results,
            ohlcv=ohlcv,
            config=run_config,
        )

    result = BacktestRunResult(
        cache_key=cache_key,
        summaries=summaries,
        elapsed_seconds=elapsed,
        from_cache=False,
    )

    _store_backtest_result(result)

    return result


def _render_backtest_metrics(summaries) -> None:
    metrics = backtest_overview_metrics(summaries)

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Строк", metrics["rows"])
    col2.metric("Пар", metrics["pairs"])
    col3.metric("Сделок", metrics["total_trades"])

    best_win_rate = metrics["best_win_rate"]
    col4.metric(
        "Best win rate",
        f"{best_win_rate:.1f}%" if best_win_rate is not None else "—",
    )


def render_backtest_section(
    *,
    results: list[dict],
    ohlcv: dict,
    config: dict,
) -> None:
    st.divider()
    st.subheader("Историческая проверка сигналов")

    if not results:
        st.caption("Нет пар для бэктеста.")
        return

    with st.expander("Показать backtest v1", expanded=False):
        st.caption(BACKTEST_LIMITATIONS)

        col1, col2, col3 = st.columns(3)

        with col1:
            lo_pct = st.slider(
                "Oversold %",
                min_value=1,
                max_value=30,
                value=int(config["oversold_percentile"]),
                step=1,
                key="bt_lo_pct",
            )

        with col2:
            hi_pct = st.slider(
                "Overbought %",
                min_value=70,
                max_value=99,
                value=int(config["overbought_percentile"]),
                step=1,
                key="bt_hi_pct",
            )

        with col3:
            max_pairs = st.number_input(
                "Макс. пар",
                value=min(50, len(results)),
                min_value=1,
                max_value=max(len(results), 1),
                step=1,
                key="bt_max_pairs",
            )

        col4, col5, col6 = st.columns(3)

        with col4:
            horizons = st.multiselect(
                "Горизонты",
                [7, 14, 30],
                default=[7, 14, 30],
                key="bt_horizons",
            )

        with col5:
            min_history = st.number_input(
                "Мин. история",
                value=60,
                min_value=30,
                max_value=365,
                step=10,
                key="bt_min_history",
            )

        with col6:
            top_n = st.number_input(
                "Показать top N",
                value=20,
                min_value=5,
                max_value=100,
                step=5,
                key="bt_top_n",
            )

        with st.expander("Дополнительно (комиссии, перекрытие)", expanded=False):
            col_a, col_b, col_c = st.columns(3)

            with col_a:
                exclude_overlapping = st.checkbox(
                    "Исключить перекрывающиеся сделки",
                    value=False,
                    key="bt_exclude_overlapping",
                )

            with col_b:
                fee_bps = st.slider(
                    "Комиссия (bps)",
                    min_value=0,
                    max_value=50,
                    value=0,
                    step=1,
                    key="bt_fee_bps",
                )

            with col_c:
                slippage_bps = st.slider(
                    "Slippage (bps)",
                    min_value=0,
                    max_value=50,
                    value=0,
                    step=1,
                    key="bt_slippage_bps",
                )

        st.markdown("##### Фильтры результата")

        f_col1, f_col2, f_col3 = st.columns(3)

        with f_col1:
            side_labels = st.multiselect(
                "Сторона сигнала",
                list(SIDE_LABELS.keys()),
                default=list(SIDE_LABELS.keys()),
                key="bt_filter_sides",
            )

        with f_col2:
            filter_horizons = st.multiselect(
                "Фильтр горизонта",
                [7, 14, 30],
                default=[],
                key="bt_filter_horizons",
            )

        with f_col3:
            min_trades = st.number_input(
                "Мин. сделок",
                value=1,
                min_value=1,
                max_value=1000,
                step=1,
                key="bt_min_trades",
            )

        if not horizons:
            st.caption("Выбери хотя бы один горизонт.")
            return

        run_config = BacktestRunConfig(
            lo_pct=int(lo_pct),
            hi_pct=int(hi_pct),
            horizons=tuple(int(value) for value in horizons),
            lookback_days=365,
            min_history=int(min_history),
            max_pairs=int(max_pairs),
            exclude_overlapping=exclude_overlapping,
            fee_bps=float(fee_bps),
            slippage_bps=float(slippage_bps),
        )

        run_col, clear_col = st.columns([2, 1])

        with run_col:
            run_clicked = st.button(
                "▶️ Запустить бэктест",
                type="primary",
                use_container_width=True,
            )

        with clear_col:
            clear_clicked = st.button(
                "🧹 Очистить кэш",
                use_container_width=True,
            )

        if clear_clicked:
            st.session_state.pop(BACKTEST_CACHE_STATE_KEY, None)
            st.session_state.pop(BACKTEST_LAST_RESULT_STATE_KEY, None)
            st.success("Кэш backtest очищен.")
            st.rerun()

        if run_clicked:
            run_result = run_or_load_cached_backtest(
                results=results,
                ohlcv=ohlcv,
                run_config=run_config,
            )

            if run_result.from_cache:
                st.info(
                    f"Backtest загружен из кэша. Последний расчет: "
                    f"{run_result.elapsed_seconds:.2f} сек."
                )
            else:
                st.success(f"Backtest рассчитан за {run_result.elapsed_seconds:.2f} сек.")

        run_result = st.session_state.get(BACKTEST_LAST_RESULT_STATE_KEY)

        if not run_result:
            st.caption("Запусти бэктест, чтобы увидеть результаты.")
            return

        summaries = run_result.summaries

        selected_sides = [SIDE_LABELS[label] for label in side_labels if label in SIDE_LABELS]

        filtered = filter_backtest_summaries(
            summaries,
            sides=selected_sides,
            horizons=[int(value) for value in filter_horizons],
            min_trades=int(min_trades),
        )

        if not filtered:
            st.caption("Нет строк после применения фильтров.")
            return

        top = top_backtest_summaries(
            filtered,
            limit=int(top_n),
        )

        _render_backtest_metrics(top)

        st.caption(
            f"Источник: {'кэш' if run_result.from_cache else 'новый расчет'} · "
            f"Время расчета: {run_result.elapsed_seconds:.2f} сек."
        )

        rows = summaries_to_rows(top)
        dataframe = pd.DataFrame(rows)

        st.dataframe(
            dataframe,
            use_container_width=True,
            hide_index=True,
        )

        csv_data = backtest_summaries_to_csv(top)

        st.download_button(
            label="⬇️ Скачать CSV",
            data=csv_data,
            file_name="backtest_results.csv",
            mime="text/csv",
            use_container_width=True,
        )

        with st.expander("📊 Сырые сделки (raw trades)", expanded=False):
            st.caption("Все сделки по всем парам — до применения top-N и фильтров.")

            if st.button("🔄 Сгенерировать CSV сырых сделок", key="bt_gen_raw"):
                all_trades: list = []

                for row in results[: int(max_pairs)]:
                    pair_trades = backtest_pair_trades(
                        c1=row["c1"],
                        c2=row["c2"],
                        ohlcv=ohlcv,
                        lo_pct=int(lo_pct),
                        hi_pct=int(hi_pct),
                        horizons=tuple(int(value) for value in horizons),
                        lookback_days=365,
                        min_history=int(min_history),
                        fee_bps=float(fee_bps),
                        slippage_bps=float(slippage_bps),
                        exclude_overlapping=exclude_overlapping,
                    )
                    all_trades.extend(pair_trades)

                st.success(f"Сгенерировано {len(all_trades)} сделок.")

                csv_trades = backtest_trades_to_csv(all_trades)

                st.download_button(
                    label="⬇️ Скачать CSV сырых сделок",
                    data=csv_trades,
                    file_name="backtest_raw_trades.csv",
                    mime="text/csv",
                    use_container_width=True,
                )

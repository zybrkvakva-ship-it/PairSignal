from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy

import streamlit as st

from portfolio_monitor.config import (
    SUPPORTED_EXCHANGES,
    config_from_yaml,
    config_to_yaml,
    default_config,
    reset_config_to_defaults,
    validate_config,
)
from portfolio_monitor.ui.data_management import render_data_management_section

SaveConfigFn = Callable[[dict], None]
ResetCacheFn = Callable[[], None]
CoinListMdFn = Callable[[list[str]], str]


def _render_config_validation(config: dict) -> None:
    validation = validate_config(config)

    for error in validation.errors:
        st.error(error)

    for warning in validation.warnings:
        st.warning(warning)


def _parse_custom_exchanges(raw: str) -> list[str]:
    return [item.lower().strip() for item in raw.split(",") if item.strip()]


def render_settings_tab(
    *,
    config: dict,
    coins: list[str],
    considered: list[str],
    coin_list_md_fn: CoinListMdFn,
    save_config_fn: SaveConfigFn,
    reset_data_cache_fn: ResetCacheFn,
    fetch_one_coin_fn,
) -> None:
    st.subheader("Конфигурация")

    cfg = deepcopy(config)

    with st.expander("Текущий config", expanded=False):
        st.code(config_to_yaml(cfg), language="yaml")

        st.download_button(
            label="⬇️ Скачать config.yaml",
            data=config_to_yaml(cfg),
            file_name="config.yaml",
            mime="text/yaml",
            use_container_width=True,
        )

    st.divider()

    col1, col2 = st.columns(2)

    with col1:
        st.markdown(
            f"**Монеты**  \n{coin_list_md_fn(coins)}",
            unsafe_allow_html=True,
        )

        lo = st.number_input(
            "Перцентиль перепроданности",
            value=int(cfg["oversold_percentile"]),
            min_value=1,
            max_value=50,
            key="cfg_lo",
            help="Ниже этого перцентиля ratio считается перепроданным.",
        )

        hi = st.number_input(
            "Перцентиль перекупленности",
            value=int(cfg["overbought_percentile"]),
            min_value=50,
            max_value=99,
            key="cfg_hi",
            help="Выше этого перцентиля ratio считается перекупленным.",
        )

    with col2:
        base_currency = st.text_input(
            "Базовая валюта",
            value=cfg["base_currency"],
            key="cfg_bc",
            help="Валюта, через которую загружаются пары, например USDT или USDC.",
        )

        st.number_input(
            "Дней истории (устарело — всегда макс)",
            value=cfg.get("lookback_days", 365),
            disabled=True,
        )

        selected_exchanges = st.multiselect(
            "Биржи",
            SUPPORTED_EXCHANGES,
            default=[
                exchange for exchange in cfg.get("exchanges", []) if exchange in SUPPORTED_EXCHANGES
            ],
            key="cfg_exchanges",
        )

        custom_exchanges = st.text_input(
            "Доп. биржи CCXT через запятую",
            value=", ".join(
                exchange
                for exchange in cfg.get("exchanges", [])
                if exchange not in SUPPORTED_EXCHANGES
            ),
            key="cfg_custom_exchanges",
            help="Например: gateio, mexc. Будут переданы в CCXT как есть.",
        )

    next_cfg = deepcopy(cfg)
    next_cfg["oversold_percentile"] = int(lo)
    next_cfg["overbought_percentile"] = int(hi)
    next_cfg["base_currency"] = base_currency.strip().upper()
    next_cfg["exchanges"] = list(
        dict.fromkeys(selected_exchanges + _parse_custom_exchanges(custom_exchanges))
    )

    _render_config_validation(next_cfg)

    save_col, reset_data_col, reset_config_col = st.columns(3)

    with save_col:
        if st.button(
            "💾 Сохранить настройки",
            type="primary",
            use_container_width=True,
        ):
            validation = validate_config(next_cfg)

            if not validation.is_valid:
                st.error("Нельзя сохранить config с ошибками.")
            else:
                save_config_fn(next_cfg)
                st.success("Настройки сохранены. Перезагружаю данные...")
                st.session_state._force = True
                st.rerun()

    with reset_data_col:
        if st.button("⚡ Полный сброс данных", use_container_width=True):
            reset_data_cache_fn()
            st.session_state._force = True
            st.success("Кэш очищен. Перезагружаю данные...")
            st.rerun()

    with reset_config_col:
        if st.button("♻️ Сбросить config", use_container_width=True):
            reset_config_to_defaults()
            st.session_state._force = True
            st.success("Config сброшен к значениям по умолчанию.")
            st.rerun()

    st.divider()
    st.subheader("Импорт config.yaml")

    uploaded_config = st.file_uploader(
        "Загрузить config.yaml",
        type=["yaml", "yml"],
        key="cfg_upload",
    )

    if uploaded_config is not None:
        try:
            imported = config_from_yaml(uploaded_config.getvalue().decode("utf-8"))
        except Exception as exc:
            st.error(f"Не удалось импортировать config: {exc}")
        else:
            st.code(config_to_yaml(imported), language="yaml")

            if st.button(
                "Импортировать этот config",
                use_container_width=True,
            ):
                save_config_fn(imported)
                st.session_state._force = True
                st.success("Config импортирован. Перезагружаю данные...")
                st.rerun()

    with st.expander("Config по умолчанию", expanded=False):
        st.code(config_to_yaml(default_config()), language="yaml")

    st.caption("Монеты добавляй/удаляй в боковой панели.")

    render_data_management_section(
        coins=coins,
        considered=considered,
        base_currency=next_cfg["base_currency"],
        fetch_one_coin_fn=fetch_one_coin_fn,
    )

from __future__ import annotations

import streamlit as st


def render_history_staleness_notice(history_age_days: int | None) -> None:
    if history_age_days is None:
        st.warning("Исторические данные пока не загружены.")
        return

    if history_age_days >= 30:
        st.warning(
            f"Исторические данные сильно устарели: "
            f"последняя общая свеча старше {history_age_days} дн."
        )
        return

    if history_age_days >= 2:
        st.info(
            f"Исторические данные могут быть не самыми свежими: "
            f"последняя общая свеча старше {history_age_days} дн."
        )

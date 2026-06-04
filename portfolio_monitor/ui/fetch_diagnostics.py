from __future__ import annotations

import streamlit as st

from portfolio_monitor.diagnostics import (
    DiagnosticSeverity,
    build_fetch_diagnostics,
    count_diagnostics_by_severity,
    diagnostic_icon,
)
from portfolio_monitor.exchanges import FetchAllHistoriesResult


def render_fetch_diagnostics(fetch_result: FetchAllHistoriesResult | None) -> None:
    diagnostics = build_fetch_diagnostics(fetch_result)

    if not diagnostics:
        return

    counts = count_diagnostics_by_severity(diagnostics)

    error_count = counts[DiagnosticSeverity.ERROR]
    warning_count = counts[DiagnosticSeverity.WARNING]
    info_count = counts[DiagnosticSeverity.INFO]

    if error_count:
        st.error(f"Есть проблемы загрузки: {error_count} ошибок, {warning_count} предупреждений.")
        expanded = True
    elif warning_count:
        st.warning(f"Есть временные проблемы загрузки: {warning_count} предупреждений.")
        expanded = True
    else:
        st.info(f"Некоторые данные были получены через fallback-биржи: {info_count}.")
        expanded = False

    with st.expander("Детали загрузки", expanded=expanded):
        for diagnostic in diagnostics:
            icon = diagnostic_icon(diagnostic.severity)

            st.markdown(f"**{icon} {diagnostic.title}**")
            st.caption(diagnostic.message)
            st.caption(
                "Биржи: "
                f"{', '.join(diagnostic.exchanges)} · "
                "Статусы: "
                f"{', '.join(diagnostic.statuses)}"
            )
            st.divider()

from __future__ import annotations

FIRST_RUN_TITLE = "Добро пожаловать в PairSignal"
FIRST_RUN_BODY = (
    "Добавь монеты в портфель, обнови данные и смотри относительную силу "
    "активов через ratio-графики, перцентили, RSI и исторический backtest."
)

EMPTY_RESULTS_TITLE = "Пока нет рассчитанных пар"
EMPTY_RESULTS_BODY = (
    "Обычно это значит, что исторические данные еще не загружены "
    "или по выбранным монетам недостаточно общей истории."
)

EMPTY_CHART_TITLE = "Недостаточно данных для графика"
EMPTY_CHART_BODY = (
    "Попробуй обновить данные, выбрать другую пару или проверить, "
    "есть ли эта пара на настроенных биржах."
)

BACKTEST_LIMITATIONS = (
    "Backtest v1/v2 — исследовательская проверка сигналов. "
    "Он не учитывает portfolio sizing, funding и рыночную ликвидность. "
    "Fees/slippage можно задать вручную, но результат всё равно не является "
    "гарантией будущей доходности."
)

SIGNAL_COPY = {
    "oversold": {
        "title": "Перепродано",
        "meaning": (
            "Ratio находится в нижней исторической зоне. "
            "Это может означать, что первый актив временно слабее второго."
        ),
    },
    "overbought": {
        "title": "Перекуплено",
        "meaning": (
            "Ratio находится в верхней исторической зоне. "
            "Это может означать, что первый актив временно сильнее второго."
        ),
    },
    "neutral": {
        "title": "Нейтрально",
        "meaning": (
            "Ratio находится между ключевыми зонами. Явного статистического сигнала сейчас нет."
        ),
    },
}


def signal_explanation(score: str) -> str:
    item = SIGNAL_COPY.get(score)

    if item is None:
        return SIGNAL_COPY["neutral"]["meaning"]

    return item["meaning"]


def empty_state_text(kind: str) -> tuple[str, str]:
    if kind == "results":
        return EMPTY_RESULTS_TITLE, EMPTY_RESULTS_BODY

    if kind == "chart":
        return EMPTY_CHART_TITLE, EMPTY_CHART_BODY

    return "Нет данных", "Попробуй обновить данные или изменить настройки."

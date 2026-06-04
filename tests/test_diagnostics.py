from portfolio_monitor.diagnostics import (
    DiagnosticSeverity,
    build_fetch_diagnostics,
    count_diagnostics_by_severity,
)
from portfolio_monitor.exchanges import (
    FetchAllHistoriesResult,
    FetchStatus,
    HistoryFetchResult,
)


def attempt(
    symbol="ETH/USDT",
    exchange="binance",
    status=FetchStatus.OK,
    cached_before=0,
    cached_after=10,
    message="",
):
    return HistoryFetchResult(
        symbol=symbol,
        exchange=exchange,
        status=status,
        cached_before=cached_before,
        cached_after=cached_after,
        message=message,
    )


def test_build_fetch_diagnostics_returns_empty_for_none():
    assert build_fetch_diagnostics(None) == []


def test_build_fetch_diagnostics_skips_clean_success():
    result = FetchAllHistoriesResult(
        attempts=[
            attempt(status=FetchStatus.OK, cached_after=100),
        ]
    )

    assert build_fetch_diagnostics(result) == []


def test_build_fetch_diagnostics_reports_fallback_success():
    result = FetchAllHistoriesResult(
        attempts=[
            attempt(
                exchange="binance",
                status=FetchStatus.NOT_LISTED,
                cached_after=0,
            ),
            attempt(
                exchange="bitget",
                status=FetchStatus.OK,
                cached_after=100,
            ),
        ]
    )

    diagnostics = build_fetch_diagnostics(result)

    assert len(diagnostics) == 1
    assert diagnostics[0].severity == DiagnosticSeverity.INFO
    assert "fallback" in diagnostics[0].title.lower()
    assert diagnostics[0].exchanges == ("binance", "bitget")


def test_build_fetch_diagnostics_reports_not_listed_error():
    result = FetchAllHistoriesResult(
        attempts=[
            attempt(
                symbol="NOPE/USDT",
                exchange="binance",
                status=FetchStatus.NOT_LISTED,
                cached_after=0,
            ),
            attempt(
                symbol="NOPE/USDT",
                exchange="bitget",
                status=FetchStatus.NOT_LISTED,
                cached_after=0,
            ),
        ]
    )

    diagnostics = build_fetch_diagnostics(result)

    assert len(diagnostics) == 1
    assert diagnostics[0].severity == DiagnosticSeverity.ERROR
    assert "нет на настроенных биржах" in diagnostics[0].title


def test_build_fetch_diagnostics_reports_empty_response_error():
    result = FetchAllHistoriesResult(
        attempts=[
            attempt(
                symbol="NEW/USDT",
                exchange="binance",
                status=FetchStatus.EMPTY_RESPONSE,
                cached_after=0,
            ),
            attempt(
                symbol="NEW/USDT",
                exchange="bitget",
                status=FetchStatus.EMPTY_RESPONSE,
                cached_after=0,
            ),
        ]
    )

    diagnostics = build_fetch_diagnostics(result)

    assert len(diagnostics) == 1
    assert diagnostics[0].severity == DiagnosticSeverity.ERROR
    assert "пустая история" in diagnostics[0].title


def test_build_fetch_diagnostics_reports_transient_warning():
    result = FetchAllHistoriesResult(
        attempts=[
            attempt(
                symbol="BTC/USDT",
                exchange="binance",
                status=FetchStatus.RATE_LIMITED,
                cached_after=0,
            ),
            attempt(
                symbol="BTC/USDT",
                exchange="bitget",
                status=FetchStatus.NETWORK_ERROR,
                cached_after=0,
            ),
        ]
    )

    diagnostics = build_fetch_diagnostics(result)

    assert len(diagnostics) == 1
    assert diagnostics[0].severity == DiagnosticSeverity.WARNING
    assert "временная ошибка" in diagnostics[0].title


def test_build_fetch_diagnostics_reports_generic_error():
    result = FetchAllHistoriesResult(
        attempts=[
            attempt(
                symbol="ETH/USDT",
                exchange="binance",
                status=FetchStatus.ERROR,
                cached_after=0,
                message="Something failed",
            ),
        ]
    )

    diagnostics = build_fetch_diagnostics(result)

    assert len(diagnostics) == 1
    assert diagnostics[0].severity == DiagnosticSeverity.ERROR
    assert diagnostics[0].message == "Something failed"


def test_count_diagnostics_by_severity():
    result = FetchAllHistoriesResult(
        attempts=[
            attempt(
                symbol="A/USDT",
                exchange="binance",
                status=FetchStatus.ERROR,
                cached_after=0,
            ),
            attempt(
                symbol="B/USDT",
                exchange="binance",
                status=FetchStatus.RATE_LIMITED,
                cached_after=0,
            ),
            attempt(
                symbol="C/USDT",
                exchange="binance",
                status=FetchStatus.NOT_LISTED,
                cached_after=0,
            ),
            attempt(
                symbol="C/USDT",
                exchange="bitget",
                status=FetchStatus.OK,
                cached_after=50,
            ),
        ]
    )

    diagnostics = build_fetch_diagnostics(result)
    counts = count_diagnostics_by_severity(diagnostics)

    assert counts[DiagnosticSeverity.ERROR] == 1
    assert counts[DiagnosticSeverity.WARNING] == 1
    assert counts[DiagnosticSeverity.INFO] == 1

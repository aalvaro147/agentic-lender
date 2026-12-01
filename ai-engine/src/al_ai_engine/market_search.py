"""Market search tool for central bank rates and mortgage benchmark trends.

Retrieves rate/benchmark context with source citations and safely degrades
with explicit warnings on network errors, missing endpoints, or timeouts.
"""
from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from urllib.error import URLError
from urllib.request import Request, urlopen

from .schemas import MarketContext, MarketSource

DEFAULT_SOURCES = [
    MarketSource(
        title="European Central Bank (ECB) Key Interest Rates",
        url="https://www.ecb.europa.eu/stats/policy_and_exchange_rates/key_ecb_interest_rates/html/index.en.html",
        summary="Reference policy rate benchmark for Eurozone / Irish mortgage pricing context.",
    ),
    MarketSource(
        title="Central Bank of Ireland — Retail Interest Rate Statistics",
        url="https://www.centralbank.ie/statistics/interest-rates",
        summary="Reference Irish mortgage rate benchmarks and trend reporting.",
    ),
]


def _fetch_json_endpoint(url: str, timeout_s: float) -> dict:
    req = Request(url, headers={"Accept": "application/json", "User-Agent": "AL-AI-Engine/0.2"})
    with urlopen(req, timeout=timeout_s) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw)


def fetch_market_context(
    timeout_s: float | None = None,
    endpoint_url: str | None = None,
) -> MarketContext:
    """Return central bank & mortgage benchmark trends with source links."""
    effective_timeout = timeout_s if timeout_s is not None else float(
        os.getenv("MARKET_SEARCH_TIMEOUT_SECONDS", "3.0")
    )
    url = endpoint_url if endpoint_url is not None else os.getenv("MARKET_SEARCH_ENDPOINT_URL", "").strip()

    if not url:
        return MarketContext(
            centralBankRateSummary="ECB / Eurozone policy rate baseline (fallback benchmark summary).",
            mortgageBenchmarkSummary="Irish fixed/variable mortgage benchmark trend monitored for rate stress testing.",
            sources=DEFAULT_SOURCES,
            usedFallback=True,
            warnings=[
                "Market search live endpoint not configured; using reference benchmark sources and fallback summary."
            ],
        )

    def _call() -> MarketContext:
        payload = _fetch_json_endpoint(url, effective_timeout)
        cb_summary = str(payload.get("centralBankRateSummary") or "").strip()
        mb_summary = str(payload.get("mortgageBenchmarkSummary") or "").strip()
        raw_sources = payload.get("sources") or []
        sources: list[MarketSource] = []
        for item in raw_sources:
            if isinstance(item, dict) and item.get("title") and item.get("url"):
                sources.append(
                    MarketSource(
                        title=str(item["title"]),
                        url=str(item["url"]),
                        summary=str(item.get("summary") or "Market benchmark source."),
                    )
                )
        if not cb_summary or not mb_summary or not sources:
            raise ValueError("Incomplete market search response payload")
        return MarketContext(
            centralBankRateSummary=cb_summary,
            mortgageBenchmarkSummary=mb_summary,
            sources=sources,
            usedFallback=False,
            warnings=[],
        )

    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(_call)
            return future.result(timeout=effective_timeout + 0.5)
    except (FuturesTimeoutError, TimeoutError, URLError, OSError, ValueError, json.JSONDecodeError) as exc:
        return MarketContext(
            centralBankRateSummary="ECB / Eurozone policy rate baseline (fallback after search issue).",
            mortgageBenchmarkSummary="Mortgage benchmark trend unavailable live; fallback baseline retained.",
            sources=DEFAULT_SOURCES,
            usedFallback=True,
            warnings=[f"Market search fallback used ({type(exc).__name__}: {exc})."],
        )
Market Search Tool (market_search.py — AL-AI-E4-01)

Purpose

Retrieves central bank interest rate context and mortgage benchmark trends with source citations (MarketContext and MarketSource) to inform the underwriting committee without blocking assessment completion.

Configuration

MARKET_SEARCH_ENDPOINT_URL: Optional HTTP endpoint returning JSON (centralBankRateSummary, mortgageBenchmarkSummary, sources).

MARKET_SEARCH_TIMEOUT_SECONDS: Request timeout in seconds (default 3.0).

Behavior & Failure Handling

Live Lookup: Fetches JSON from MARKET_SEARCH_ENDPOINT_URL inside a bounded timeout executor and validates required fields and source links (title, url, summary).

Graceful Degradation: If the endpoint is unset, returns incomplete data, fails over the network, or times out, fetch_market_context() returns reference ECB and Central Bank of Ireland sources with usedFallback=True and an explicit warning so the assessment completes uninterrupted.
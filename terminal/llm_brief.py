"""
LLM-powered market brief generator.
Uses Azure OpenAI deployments (gpt-4o and gpt-5.3-chat) via DefaultAzureCredential.
Requires: az login
"""

from __future__ import annotations
import asyncio
import logging
import os
import time
from datetime import datetime, timezone, timedelta

logger = logging.getLogger("newsflux.llm")

AZURE_RESOURCE = os.environ.get(
    "AZURE_AI_RESOURCE",
    "normanchennaiming-9311-resource",
)
AZURE_OPENAI_ENDPOINT = f"https://{AZURE_RESOURCE}.openai.azure.com/"

# Map provider keys to Azure deployment names
DEPLOYMENTS = {
    "gpt4o": "gpt-4o",
    "gpt53": "gpt-5.3-chat",
}

SYSTEM_PROMPT = """You are a senior 0DTE SPX options analyst writing a market brief AND credit spread trade recommendation.

You will receive news headlines with sentiment AND live options chain data (GEX levels, gamma pin, call/put walls, whale activity).

Generate a brief with:

**MARKET PULSE** — One-sentence mood with conviction level.

**KEY MOVERS** — 3-5 bullet points on market-moving developments with tickers.

**0DTE CREDIT SPREAD SETUP** — Based on ALL data (news + chain), recommend:
- **Direction:** PUT credit spread (bullish) or CALL credit spread (bearish)
- **Short strike:** Specific SPY strike with MOST resistance. Pick strikes BEHIND major walls (e.g. sell a put below the put wall, or sell a call above the call wall)
- **Long strike:** 3-5 points further OTM
- **Rationale:** Which indicators support this level (gamma pin, walls, whale flow, sentiment)
- **Confidence:** HIGH/MEDIUM/LOW

**RISK WATCH** — 2-3 catalysts that could invalidate the setup.

Rules:
- Be decisive — traders need conviction
- Reference SPECIFIC strike prices from the chain data
- Use trading language (gamma pin, vol compression, dealer hedging, etc.)
- Format with markdown bold (**text**) for section headers"""


def _format_headlines(articles: list[dict], max_items: int = 40) -> str:
    lines = []
    for a in articles[:max_items]:
        sent = f"{a.get('sentiment_label', 'neutral')} ({a.get('sentiment_score', 0):.2f})"
        tickers = ", ".join(a.get("tickers", [])) or "—"
        importance = a.get("importance", "medium")
        lines.append(
            f"[{importance.upper()}] [{sent}] [{a.get('source', '?')}] "
            f"{a.get('title', '')} | Tickers: {tickers}"
        )
    return "\n".join(lines)


_client = None

def _get_client():
    global _client
    if _client is None:
        from openai import AzureOpenAI
        from azure.identity import DefaultAzureCredential, get_bearer_token_provider
        token_provider = get_bearer_token_provider(
            DefaultAzureCredential(),
            "https://cognitiveservices.azure.com/.default",
        )
        _client = AzureOpenAI(
            azure_endpoint=AZURE_OPENAI_ENDPOINT,
            azure_ad_token_provider=token_provider,
            api_version="2024-10-21",
        )
    return _client


def _fetch_chain_context() -> str:
    """Try to fetch live chain data from the spx-0dte-azure module."""
    try:
        import sys
        spx_path = os.path.join(os.path.dirname(__file__), "..", "spx-0dte-azure")
        if spx_path not in sys.path:
            sys.path.insert(0, spx_path)
        from shared_code.zero_dte_levels import _fetch_0dte_chain, _fetch_spx_levels

        spx = _fetch_spx_levels()
        spy = _fetch_0dte_chain("SPY", 0)

        parts = []
        if spx:
            parts.append(f"SPX: Last={spx.get('last')}, PrevClose={spx.get('prev_close')}, "
                         f"AvgRange={spx.get('avg_range')}pts, DailyStdDev={spx.get('daily_std')}pts")

        if spy and not spy.get("error"):
            parts.append(f"SPY Chain ({spy.get('expiry')}): Spot={spy.get('spot')}, "
                         f"P/C={spy.get('pc_ratio')}, ExpMove=${spy.get('expected_move')}")
            gp = spy.get("gamma_pin")
            if gp:
                parts.append(f"  GAMMA PIN: {gp['strike']} (OI:{gp['total_oi']:,})")
            cw = spy.get("call_wall")
            if cw:
                parts.append(f"  CALL WALL: {cw['strike']} (CallOI:{cw['c_oi']:,}) — CEILING")
            pw = spy.get("put_wall")
            if pw:
                parts.append(f"  PUT WALL: {pw['strike']} (PutOI:{pw['p_oi']:,}) — FLOOR")
            gf = spy.get("gamma_flip")
            if gf:
                parts.append(f"  GAMMA FLIP: {gf}")

            top = sorted(spy.get("strike_data", []), key=lambda x: x["total_oi"], reverse=True)[:8]
            for s in top:
                parts.append(f"  Strike {s['strike']}: C_OI={s['c_oi']:,} P_OI={s['p_oi']:,} Net={s['net_gamma']:+,}")

            for u in spy.get("unusual", [])[:5]:
                is_call = u["c_vol"] > u["p_vol"]
                parts.append(f"  WHALE {'CALL' if is_call else 'PUT'} {u['strike']}: Vol={u['total_vol']:,}")

        return "\n".join(parts)
    except Exception as e:
        return f"Chain data unavailable: {e}"


async def _generate(headlines_text: str, deployment: str) -> str:
    client = _get_client()

    # Fetch chain context in thread pool (yfinance is sync)
    loop = asyncio.get_event_loop()
    chain_ctx = await loop.run_in_executor(None, _fetch_chain_context)

    user_msg = (
        f"=== NEWS ===\n{headlines_text}\n\n"
        f"=== LIVE OPTIONS CHAIN ===\n{chain_ctx}\n\n"
        f"Generate the market brief and 0DTE credit spread recommendation."
    )

    def _call():
        return client.chat.completions.create(
            model=deployment,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_msg},
            ],
            max_completion_tokens=8000,
        )

    response = await loop.run_in_executor(None, _call)
    return response.choices[0].message.content


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

_cache: dict[str, dict] = {}
_cache_ttl = 300  # 5 minutes


async def generate_brief(articles: list[dict], provider: str | None = None) -> dict:
    if provider is None:
        provider = "gpt4o"

    deployment = DEPLOYMENTS.get(provider, "gpt-4o")

    # Check cache
    cached = _cache.get(provider)
    if cached and (time.time() - cached.get("_ts", 0)) < _cache_ttl:
        return {k: v for k, v in cached.items() if not k.startswith("_")}

    # Filter to recent articles (last 4 hours)
    cutoff = datetime.now(timezone.utc) - timedelta(hours=4)
    recent = []
    for a in articles:
        try:
            pub = datetime.fromisoformat(a["published"])
            if pub >= cutoff:
                recent.append(a)
        except Exception:
            recent.append(a)

    if len(recent) < 3:
        return {
            "brief": "Not enough recent news to generate a market brief. Waiting for more headlines...",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "model": deployment,
            "provider": provider,
            "headline_count": len(recent),
        }

    headlines_text = _format_headlines(recent)

    try:
        brief_text = await _generate(headlines_text, deployment)

        result = {
            "brief": brief_text,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "model": deployment,
            "provider": provider,
            "headline_count": len(recent),
            "_ts": time.time(),
        }
        _cache[provider] = result
        logger.info(f"Generated market brief via {deployment} from {len(recent)} headlines")
        return {k: v for k, v in result.items() if not k.startswith("_")}

    except Exception as e:
        logger.error(f"LLM brief generation failed ({provider}/{deployment}): {e}")
        return {
            "brief": f"Error generating brief: {str(e)}",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "model": deployment,
            "provider": provider,
            "headline_count": len(recent),
        }

"""
NewsFlux SWA API — Azure Functions backend for Static Web App.
Scrapes RSS feeds, processes sentiment, caches in memory.
Frontend polls every 15 seconds; cache refreshes every 60 seconds.
"""

import asyncio
import hashlib
import json
import logging
import os
import re
import time
from datetime import datetime, timezone, timedelta

import azure.functions as func
import feedparser
import httpx
import numpy as np
from bs4 import BeautifulSoup
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)
log = logging.getLogger("newsflux")

# ── Config ─────────────────────────────────────────────────────────────
AZURE_OPENAI_ENDPOINT = os.environ.get("AZURE_OPENAI_ENDPOINT", "")
AZURE_OPENAI_KEY = os.environ.get("AZURE_OPENAI_KEY", "")
AZURE_OPENAI_DEPLOYMENT = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-5.3-chat")

# ── In-memory cache (persists across requests within warm instance) ────
_cache = {
    "articles": [],
    "articles_ts": 0,
    "brief": "",
    "brief_ts": 0,
    "zero_dte": "",
    "zero_dte_ts": 0,
}
ARTICLE_TTL = 60      # refresh feeds every 60s
BRIEF_TTL = 300       # refresh LLM brief every 5 min
ZERO_DTE_TTL = 120    # refresh options data every 2 min

# ── Feeds (validated) ──────────────────────────────────────────────────
FEEDS = [
    ("CNBC Top News", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114", "markets"),
    ("CNBC Earnings", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=15839135", "earnings"),
    ("MarketWatch Top", "https://feeds.marketwatch.com/marketwatch/topstories", "markets"),
    ("MarketWatch Markets", "https://feeds.marketwatch.com/marketwatch/marketpulse", "markets"),
    ("WSJ Markets", "https://feeds.a.dj.com/rss/RSSMarketsMain.xml", "markets"),
    ("WSJ Business", "https://feeds.a.dj.com/rss/WSJcomUSBusiness.xml", "markets"),
    ("Yahoo Finance", "https://finance.yahoo.com/news/rssindex", "markets"),
    ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml", "markets"),
    ("Reuters via Google", "https://news.google.com/rss/search?q=when:12h+allinurl:reuters.com&hl=en-US&gl=US&ceid=US:en", "markets"),
    ("Google News Markets", "https://news.google.com/rss/search?q=stock+market+OR+wall+street+OR+S%26P+500+when:4h&hl=en-US&gl=US&ceid=US:en", "markets"),
    ("Google News Business", "https://news.google.com/rss/topics/CAAqJggKIiBDQkFTRWdvSUwyMHZNRGx6TVdZU0FtVnVHZ0pWVXlnQVAB?hl=en-US&gl=US&ceid=US:en", "markets"),
    ("Seeking Alpha", "https://seekingalpha.com/market_currents.xml", "equities"),
    ("Benzinga", "https://www.benzinga.com/feed", "equities"),
    ("TheStreet", "https://www.thestreet.com/.rss/full/", "equities"),
    ("Google Earnings", "https://news.google.com/rss/search?q=earnings+report+OR+earnings+beat+OR+earnings+miss+when:4h&hl=en-US&gl=US&ceid=US:en", "earnings"),
    ("Federal Reserve", "https://www.federalreserve.gov/feeds/press_all.xml", "macro"),
    ("BBC Economy", "https://feeds.bbci.co.uk/news/business/economy/rss.xml", "macro"),
    ("Google Breaking Macro", "https://news.google.com/rss/search?q=breaking+inflation+OR+jobs+report+OR+rate+decision+OR+GDP+when:2h&hl=en-US&gl=US&ceid=US:en", "macro"),
    ("ForexLive", "https://www.forexlive.com/feed", "forex"),
    ("FXStreet", "https://www.fxstreet.com/rss", "forex"),
    ("Investing.com Forex", "https://www.investing.com/rss/news_301.rss", "forex"),
    ("Investing.com Commodities", "https://www.investing.com/rss/news_11.rss", "commodities"),
    ("Google Oil News", "https://news.google.com/rss/search?q=crude+oil+OR+gold+price+OR+commodities+when:8h&hl=en-US&gl=US&ceid=US:en", "commodities"),
    ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/", "crypto"),
    ("CoinTelegraph", "https://cointelegraph.com/rss", "crypto"),
    ("CNBC Tech", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=19854910", "tech"),
    ("TechCrunch", "https://techcrunch.com/feed/", "tech"),
    ("Google AI News", "https://news.google.com/rss/search?q=artificial+intelligence+OR+AI+chip+OR+nvidia+OR+openai+when:8h&hl=en-US&gl=US&ceid=US:en", "tech"),
    ("WSJ World", "https://feeds.a.dj.com/rss/RSSWorldNews.xml", "geopolitics"),
    ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml", "geopolitics"),
    ("Google Geopolitics", "https://news.google.com/rss/search?q=geopolitics+OR+tariffs+OR+sanctions+OR+trade+war+when:12h&hl=en-US&gl=US&ceid=US:en", "geopolitics"),
    ("GlobeNewsWire Earnings", "https://www.globenewswire.com/RssFeed/subjectcode/02-ERN/feedTitle/Earnings", "earnings"),
    ("PR Newswire", "https://www.prnewswire.com/rss/news-releases-list.rss", "press"),
    ("BusinessWire", "https://feed.businesswire.com/rss/home/?rss=G1QFDERJXkJeEFtRWA==", "press"),
    ("ZeroHedge", "https://cms.zerohedge.com/fullrss2.xml", "alternative"),
    ("Wolf Street", "https://wolfstreet.com/feed/", "alternative"),
]

CATEGORIES = sorted({f[2] for f in FEEDS})

# ── Sentiment ──────────────────────────────────────────────────────────
_analyzer = SentimentIntensityAnalyzer()
_analyzer.lexicon.update({
    "rally": 2.0, "surge": 2.5, "soar": 2.5, "bullish": 2.0, "beat": 1.5,
    "crash": -3.0, "plunge": -2.5, "tank": -2.0, "bearish": -2.0, "miss": -1.5,
    "recession": -2.0, "layoffs": -1.8, "sell-off": -2.0, "tariff": -1.0,
    "hawkish": -0.8, "dovish": 0.8, "rate cut": 1.0, "rate hike": -1.0,
})

_IMPORTANCE_RE = re.compile(
    r"\b(breaking|urgent|flash|alert|just in|fed |fomc|rate decision|"
    r"crash|default|bankruptcy|recession|all.time high|record high)\b", re.IGNORECASE)

_TICKER_RE = re.compile(r"\$([A-Z]{1,5})\b")
_KNOWN_TICKERS = {
    "AAPL","MSFT","GOOG","AMZN","NVDA","META","TSLA","NFLX","AMD","INTC",
    "JPM","BAC","GS","V","MA","XOM","CVX","WMT","COST","DIS","BA","SPY","QQQ",
}


def _clean(raw):
    if not raw: return ""
    text = BeautifulSoup(raw, "html.parser").get_text(separator=" ")
    return re.sub(r"\s+", " ", text).strip()[:400]


def _make_id(url, title):
    return hashlib.sha256(f"{url}|{title.strip().lower()}".encode()).hexdigest()[:16]


# ── Scraper ────────────────────────────────────────────────────────────

async def _scrape_all(hours_back=12):
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours_back)
    seen = set()
    articles = []

    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True,
                                  headers={"User-Agent": "NewsFlux/1.0"}) as client:
        sem = asyncio.Semaphore(20)

        async def fetch_one(name, url, category):
            async with sem:
                try:
                    resp = await client.get(url)
                    if resp.status_code >= 400: return
                    parsed = feedparser.parse(resp.text)
                    for entry in parsed.entries:
                        title = _clean(getattr(entry, "title", ""))
                        link = getattr(entry, "link", "")
                        if not title or not link: continue
                        aid = _make_id(link, title)
                        if aid in seen: continue
                        seen.add(aid)

                        pub = None
                        for df in ("published_parsed", "updated_parsed"):
                            tp = getattr(entry, df, None)
                            if tp:
                                try: pub = datetime(*tp[:6], tzinfo=timezone.utc)
                                except: pass
                                break
                        if not pub: pub = datetime.now(timezone.utc)
                        if pub < cutoff: continue

                        summary = _clean(getattr(entry, "summary", "") or getattr(entry, "description", ""))
                        combined = f"{title}. {summary}"

                        scores = _analyzer.polarity_scores(combined)
                        compound = scores["compound"]
                        label = "bullish" if compound >= 0.15 else "bearish" if compound <= -0.15 else "neutral"
                        importance = "high" if _IMPORTANCE_RE.search(combined) else "medium"

                        tickers = list(set(_TICKER_RE.findall(combined)) & _KNOWN_TICKERS)

                        articles.append({
                            "id": aid, "title": title, "url": link, "source": name,
                            "category": category, "published": pub.isoformat(),
                            "summary": summary[:300], "sentiment_score": round(compound, 3),
                            "sentiment_label": label, "tickers": sorted(tickers),
                            "importance": importance, "ingested_at": datetime.now(timezone.utc).isoformat(),
                        })
                except Exception as e:
                    log.debug(f"Feed error ({name}): {e}")

        await asyncio.gather(*[fetch_one(n, u, c) for n, u, c in FEEDS])

    articles.sort(key=lambda a: a["published"], reverse=True)
    return articles


def _get_articles():
    now = time.time()
    if now - _cache["articles_ts"] < ARTICLE_TTL and _cache["articles"]:
        return _cache["articles"]
    articles = asyncio.run(_scrape_all())
    _cache["articles"] = articles
    _cache["articles_ts"] = now
    return articles


# ── Options data ───────────────────────────────────────────────────────

def _get_zero_dte_data(dte=0):
    import yfinance as yf

    results = {}
    for sym in ["SPY", "QQQ"]:
        try:
            t = yf.Ticker(sym)
            exps = t.options
            if not exps: continue

            today = datetime.now().date()
            best_exp = min(exps, key=lambda e: abs((datetime.strptime(e, "%Y-%m-%d").date() - today).days - dte))
            chain = t.option_chain(best_exp)
            calls, puts = chain.calls, chain.puts
            spot = float(t.fast_info.get("lastPrice", 0) or 0)

            c_vol = float(calls["volume"].sum()) if calls["volume"].notna().any() else 0
            p_vol = float(puts["volume"].sum()) if puts["volume"].notna().any() else 0
            c_prem = float((calls["volume"].fillna(0) * calls["lastPrice"].fillna(0) * 100).sum())
            p_prem = float((puts["volume"].fillna(0) * puts["lastPrice"].fillna(0) * 100).sum())

            # Top strikes by volume
            calls_s = calls[["strike","volume","openInterest","lastPrice","impliedVolatility"]].copy()
            calls_s["type"] = "CALL"
            puts_s = puts[["strike","volume","openInterest","lastPrice","impliedVolatility"]].copy()
            puts_s["type"] = "PUT"
            all_opts = calls_s._append(puts_s).dropna(subset=["volume"])

            top_vol = all_opts.nlargest(10, "volume")
            top_list = [{"type": r["type"], "strike": float(r["strike"]),
                         "volume": int(r["volume"]), "oi": int(r.get("openInterest",0) or 0),
                         "iv": round(float(r.get("impliedVolatility",0) or 0)*100, 1)}
                        for _, r in top_vol.iterrows()]

            results[sym] = {
                "expiry": best_exp, "spot": round(spot, 2),
                "call_vol": int(c_vol), "put_vol": int(p_vol),
                "pc_ratio": round(p_vol / max(c_vol, 1), 2),
                "call_prem": round(c_prem), "put_prem": round(p_prem),
                "top_volume": top_list,
            }
        except Exception as e:
            log.error(f"Options {sym}: {e}")
    return results


# ── LLM Brief ──────────────────────────────────────────────────────────

def _generate_brief(articles):
    if not AZURE_OPENAI_KEY:
        return "LLM brief unavailable — AZURE_OPENAI_KEY not configured."

    from openai import AzureOpenAI

    lines = []
    for a in articles[:40]:
        lines.append(f"[{a['importance'].upper()}] [{a['sentiment_label']} ({a['sentiment_score']:.2f})] "
                     f"[{a['source']}] {a['title']}")

    bullish = sum(1 for a in articles if a["sentiment_label"] == "bullish")
    bearish = sum(1 for a in articles if a["sentiment_label"] == "bearish")

    try:
        client = AzureOpenAI(azure_endpoint=AZURE_OPENAI_ENDPOINT,
                             api_key=AZURE_OPENAI_KEY, api_version="2024-10-21")
        resp = client.chat.completions.create(
            model=AZURE_OPENAI_DEPLOYMENT,
            messages=[
                {"role": "system", "content": "You are a senior financial markets analyst. Write a concise market brief (150-200 words) with: **MARKET PULSE** (1 sentence mood), **KEY MOVERS** (3-4 bullets), **OUTLOOK** (1-2 sentences). Be direct, use trading language."},
                {"role": "user", "content": f"Sentiment: {bullish} bullish, {bearish} bearish out of {len(articles)}.\n\n" + "\n".join(lines)},
            ],
            max_completion_tokens=5000,
        )
        return resp.choices[0].message.content or ""
    except Exception as e:
        return f"Brief generation failed: {e}"


# ── API Endpoints ──────────────────────────────────────────────────────

@app.route(route="articles", methods=["GET"])
def articles_endpoint(req: func.HttpRequest) -> func.HttpResponse:
    articles = _get_articles()

    # Apply filters
    category = req.params.get("category")
    sentiment = req.params.get("sentiment")
    importance = req.params.get("importance")
    search = req.params.get("search")
    time_min = req.params.get("time_minutes")

    result = articles
    if category and category != "all":
        result = [a for a in result if a["category"] == category]
    if sentiment and sentiment != "all":
        result = [a for a in result if a["sentiment_label"] == sentiment]
    if importance and importance != "all":
        result = [a for a in result if a["importance"] == importance]
    if time_min and time_min != "all":
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=int(time_min))
        result = [a for a in result if datetime.fromisoformat(a["published"]) >= cutoff]
    if search:
        q = search.lower()
        result = [a for a in result if q in a["title"].lower() or q in a.get("summary","").lower()]

    limit = int(req.params.get("limit", 200))
    total = len(result)

    return func.HttpResponse(
        json.dumps({"total": total, "articles": result[:limit],
                    "stats": {"total_articles": len(articles), "feed_count": len(FEEDS),
                              "categories": CATEGORIES, "cached": _cache["articles_ts"] > 0}}),
        mimetype="application/json")


@app.route(route="brief", methods=["GET"])
def brief_endpoint(req: func.HttpRequest) -> func.HttpResponse:
    now = time.time()
    if now - _cache["brief_ts"] < BRIEF_TTL and _cache["brief"]:
        brief = _cache["brief"]
    else:
        articles = _get_articles()
        brief = _generate_brief(articles)
        _cache["brief"] = brief
        _cache["brief_ts"] = now

    return func.HttpResponse(
        json.dumps({"brief": brief, "generated_at": datetime.now(timezone.utc).isoformat()}),
        mimetype="application/json")


@app.route(route="zero-dte", methods=["GET"])
def zero_dte_endpoint(req: func.HttpRequest) -> func.HttpResponse:
    dte = int(req.params.get("dte", 0))
    data = _get_zero_dte_data(dte)
    return func.HttpResponse(json.dumps(data), mimetype="application/json")


@app.route(route="stats", methods=["GET"])
def stats_endpoint(req: func.HttpRequest) -> func.HttpResponse:
    articles = _get_articles()
    return func.HttpResponse(
        json.dumps({"total_articles": len(articles), "feed_count": len(FEEDS),
                    "categories": CATEGORIES, "active_feeds": len(FEEDS)}),
        mimetype="application/json")

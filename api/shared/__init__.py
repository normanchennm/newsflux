"""Shared scraper + cache for all API functions."""

import asyncio
import hashlib
import re
import time
from datetime import datetime, timezone, timedelta

import feedparser
import httpx
from bs4 import BeautifulSoup
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

FEEDS = [
    ("FinancialJuice", "https://www.financialjuice.com/feed.ashx?xy=rss", "markets"),
    ("CNBC Top News", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114", "markets"),
    ("MarketWatch Top", "https://feeds.marketwatch.com/marketwatch/topstories", "markets"),
    ("MarketWatch Markets", "https://feeds.marketwatch.com/marketwatch/marketpulse", "markets"),
    ("WSJ Markets", "https://feeds.a.dj.com/rss/RSSMarketsMain.xml", "markets"),
    ("WSJ Business", "https://feeds.a.dj.com/rss/WSJcomUSBusiness.xml", "markets"),
    ("Yahoo Finance", "https://finance.yahoo.com/news/rssindex", "markets"),
    ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml", "markets"),
    ("Reuters via Google", "https://news.google.com/rss/search?q=when:12h+allinurl:reuters.com&hl=en-US&gl=US&ceid=US:en", "markets"),
    ("Google News Markets", "https://news.google.com/rss/search?q=stock+market+OR+wall+street+OR+S%26P+500+when:4h&hl=en-US&gl=US&ceid=US:en", "markets"),
    ("Seeking Alpha", "https://seekingalpha.com/market_currents.xml", "equities"),
    ("Benzinga", "https://www.benzinga.com/feed", "equities"),
    ("Google Earnings", "https://news.google.com/rss/search?q=earnings+report+OR+earnings+beat+OR+earnings+miss+when:4h&hl=en-US&gl=US&ceid=US:en", "earnings"),
    ("Federal Reserve", "https://www.federalreserve.gov/feeds/press_all.xml", "macro"),
    ("ForexLive", "https://www.forexlive.com/feed", "forex"),
    ("Investing.com Forex", "https://www.investing.com/rss/news_301.rss", "forex"),
    ("Investing.com Commodities", "https://www.investing.com/rss/news_11.rss", "commodities"),
    ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/", "crypto"),
    ("CoinTelegraph", "https://cointelegraph.com/rss", "crypto"),
    ("CNBC Tech", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=19854910", "tech"),
    ("TechCrunch", "https://techcrunch.com/feed/", "tech"),
    ("WSJ World", "https://feeds.a.dj.com/rss/RSSWorldNews.xml", "geopolitics"),
    ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml", "geopolitics"),
    ("ZeroHedge", "https://cms.zerohedge.com/fullrss2.xml", "alternative"),
    ("PR Newswire", "https://www.prnewswire.com/rss/news-releases-list.rss", "press"),
    ("BusinessWire", "https://feed.businesswire.com/rss/home/?rss=G1QFDERJXkJeEFtRWA==", "press"),
]

CATEGORIES = sorted({f[2] for f in FEEDS})

_analyzer = SentimentIntensityAnalyzer()
_analyzer.lexicon.update({
    "rally": 2.0, "surge": 2.5, "bullish": 2.0, "beat": 1.5,
    "crash": -3.0, "plunge": -2.5, "bearish": -2.0, "miss": -1.5,
    "recession": -2.0, "sell-off": -2.0, "tariff": -1.0,
    "hawkish": -0.8, "dovish": 0.8, "rate cut": 1.0, "rate hike": -1.0,
})

_IMP_RE = re.compile(r"\b(breaking|urgent|flash|alert|fed |fomc|rate decision|crash|recession|all.time high)\b", re.I)

# Cache
_articles = []
_articles_ts = 0
_CACHE_TTL = 90


def _clean(raw):
    if not raw: return ""
    return re.sub(r"\s+", " ", BeautifulSoup(raw, "html.parser").get_text(separator=" ")).strip()[:400]


async def _scrape():
    cutoff = datetime.now(timezone.utc) - timedelta(hours=12)
    seen, out = set(), []

    async with httpx.AsyncClient(timeout=12, follow_redirects=True, headers={"User-Agent": "NewsFlux/1.0"}) as c:
        sem = asyncio.Semaphore(15)

        async def fetch(name, url, cat):
            async with sem:
                try:
                    r = await c.get(url)
                    if r.status_code >= 400: return
                    for e in feedparser.parse(r.text).entries:
                        title = _clean(getattr(e, "title", ""))
                        link = getattr(e, "link", "")
                        if not title or not link: continue
                        aid = hashlib.sha256(f"{link}|{title.lower()}".encode()).hexdigest()[:16]
                        if aid in seen: continue
                        seen.add(aid)

                        pub = None
                        for df in ("published_parsed", "updated_parsed"):
                            tp = getattr(e, df, None)
                            if tp:
                                try: pub = datetime(*tp[:6], tzinfo=timezone.utc)
                                except: pass
                                break
                        if not pub: pub = datetime.now(timezone.utc)
                        if pub < cutoff: continue

                        summary = _clean(getattr(e, "summary", "") or getattr(e, "description", ""))
                        combined = f"{title}. {summary}"
                        s = _analyzer.polarity_scores(combined)
                        label = "bullish" if s["compound"] >= 0.15 else "bearish" if s["compound"] <= -0.15 else "neutral"

                        out.append({
                            "id": aid, "title": title, "url": link, "source": name,
                            "category": cat, "published": pub.isoformat(),
                            "summary": summary[:250],
                            "sentiment_score": round(s["compound"], 3),
                            "sentiment_label": label,
                            "importance": "high" if _IMP_RE.search(combined) else "medium",
                            "tickers": [], "ingested_at": datetime.now(timezone.utc).isoformat(),
                        })
                except: pass

        await asyncio.gather(*[fetch(n, u, c) for n, u, c in FEEDS])

    out.sort(key=lambda a: a["published"], reverse=True)
    return out


def get_articles():
    global _articles, _articles_ts
    now = time.time()
    if now - _articles_ts < _CACHE_TTL and _articles:
        return _articles
    _articles = asyncio.run(_scrape())
    _articles_ts = now
    return _articles

"""
Article processing pipeline:
  1. Clean HTML from summaries
  2. Extract ticker symbols
  3. Score sentiment (VADER)
  4. Classify importance
"""

from __future__ import annotations
import re
from bs4 import BeautifulSoup
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from models import Article

# ---------------------------------------------------------------------------
# Ticker extraction
# ---------------------------------------------------------------------------

# Common tickers that are also English words — skip unless preceded by $
_AMBIGUOUS = {
    "A", "ALL", "AN", "ARE", "AT", "BE", "BIG", "CAN", "CAR", "CEO",
    "CFO", "CTO", "DD", "DID", "DO", "ETF", "FOR", "GDP", "HAS", "HE",
    "HER", "HIM", "HIS", "HOW", "ICE", "IPO", "IT", "ITS", "LOW",
    "MAN", "MAR", "MAY", "MET", "NEW", "NOW", "OLD", "ONE", "OUR",
    "OUT", "OWN", "RUN", "SAY", "SHE", "SPY", "THE", "TOO", "TWO",
    "USA", "UK", "US", "VIA", "WAS", "WAR", "WHO", "WHY", "WIN", "YOU",
    "AI", "AM", "SO", "OR", "ON", "NO", "UP", "GO", "BY", "IF", "IN",
    "IS", "OF", "TO", "WE",
}

# Explicit $ prefix pattern — always trust these
_CASHTAG_RE = re.compile(r"\$([A-Z]{1,5})\b")

# Bare uppercase tickers (2-5 chars) — only extract well-known ones
_KNOWN_TICKERS = {
    "AAPL", "MSFT", "GOOG", "GOOGL", "AMZN", "NVDA", "META", "TSLA",
    "NFLX", "AMD", "INTC", "AVGO", "CRM", "ORCL", "ADBE", "CSCO",
    "QCOM", "TXN", "SHOP", "UBER", "ABNB", "COIN", "PLTR", "SNOW",
    "DDOG", "NET", "SQ", "PYPL", "V", "MA", "JPM", "BAC", "GS",
    "MS", "WFC", "C", "BRK", "BLK", "SCHW", "UNH", "JNJ", "PFE",
    "MRK", "ABBV", "LLY", "BMY", "AMGN", "GILD", "XOM", "CVX",
    "COP", "SLB", "OXY", "WMT", "COST", "TGT", "HD", "LOW", "NKE",
    "SBUX", "MCD", "DIS", "CMCSA", "T", "VZ", "TMUS", "BA", "LMT",
    "RTX", "GE", "CAT", "DE", "HON", "UPS", "FDX", "F", "GM",
    "RIVN", "LCID", "SOFI", "ARM", "SMCI", "MSTR", "GME", "AMC",
    "SPX", "QQQ", "SPY", "IWM", "DIA", "VTI", "VOO", "BTC", "ETH",
    "SOL", "XRP", "DOGE", "MARA", "RIOT", "HOOD", "RBLX", "U",
    "PANW", "CRWD", "ZS", "OKTA", "MDB", "WDAY", "NOW", "DELL",
    "HPE", "IBM", "SAP", "ASML", "TSM", "BABA", "JD", "PDD", "NIO",
    "LI", "XPEV", "GRAB", "SE",
}

_BARE_TICKER_RE = re.compile(r"\b([A-Z]{2,5})\b")


def extract_tickers(text: str) -> list[str]:
    """Extract stock ticker symbols from text."""
    tickers: set[str] = set()

    # Always trust $TICKER
    for m in _CASHTAG_RE.finditer(text):
        tickers.add(m.group(1))

    # Bare tickers — only if in known set
    for m in _BARE_TICKER_RE.finditer(text):
        sym = m.group(1)
        if sym in _KNOWN_TICKERS and sym not in _AMBIGUOUS:
            tickers.add(sym)

    return sorted(tickers)


# ---------------------------------------------------------------------------
# Sentiment analysis
# ---------------------------------------------------------------------------

_analyzer = SentimentIntensityAnalyzer()

# Boost financial-specific terms VADER might miss
_FINANCIAL_LEXICON = {
    "rally": 2.0, "rallies": 2.0, "surge": 2.5, "surges": 2.5,
    "soar": 2.5, "soars": 2.5, "soaring": 2.5,
    "breakout": 1.5, "bullish": 2.0, "upgrade": 1.8, "upgrades": 1.8,
    "outperform": 1.5, "beat": 1.5, "beats": 1.5, "record high": 2.0,
    "all-time high": 2.5, "blowout": 2.0,
    "crash": -3.0, "crashes": -3.0, "plunge": -2.5, "plunges": -2.5,
    "plummets": -2.5, "tank": -2.0, "tanks": -2.0, "tanking": -2.0,
    "bearish": -2.0, "downgrade": -1.8, "downgrades": -1.8,
    "underperform": -1.5, "miss": -1.5, "misses": -1.5,
    "default": -2.5, "defaults": -2.5, "bankruptcy": -3.0,
    "recession": -2.0, "layoffs": -1.8, "layoff": -1.8,
    "shutdown": -1.5, "tariff": -1.0, "tariffs": -1.0,
    "sanctions": -1.2, "sell-off": -2.0, "selloff": -2.0,
    "hawkish": -0.8, "dovish": 0.8,
    "rate hike": -1.0, "rate cut": 1.0,
    "inflation": -0.5, "deflation": -0.8,
    "stimulus": 1.5, "bailout": -0.5, "easing": 1.0,
}
_analyzer.lexicon.update(_FINANCIAL_LEXICON)


def score_sentiment(text: str) -> tuple[float, str]:
    """Return (compound_score, label) for text."""
    scores = _analyzer.polarity_scores(text)
    compound = scores["compound"]

    if compound >= 0.15:
        label = "bullish"
    elif compound <= -0.15:
        label = "bearish"
    else:
        label = "neutral"

    return compound, label


# ---------------------------------------------------------------------------
# Importance classification
# ---------------------------------------------------------------------------

_HIGH_KEYWORDS = re.compile(
    r"\b(breaking|urgent|flash|alert|just in|exclusive|"
    r"fed |fomc|rate decision|rate cut|rate hike|"
    r"war |invasion|attack|missile|nuclear|"
    r"crash|default|bankruptcy|bailout|recession|"
    r"earnings (beat|miss)|guidance (raise|cut|lower)|"
    r"ipo |merger|acquisition|takeover|"
    r"all.time high|all.time low|record high|record low)\b",
    re.IGNORECASE,
)

_LOW_KEYWORDS = re.compile(
    r"\b(opinion|editorial|podcast|book review|"
    r"sponsored|advertisement|promoted)\b",
    re.IGNORECASE,
)


def classify_importance(title: str, summary: str) -> str:
    text = f"{title} {summary}"
    if _HIGH_KEYWORDS.search(text):
        return "high"
    if _LOW_KEYWORDS.search(text):
        return "low"
    return "medium"


# ---------------------------------------------------------------------------
# HTML cleaning
# ---------------------------------------------------------------------------

def clean_html(raw: str) -> str:
    """Strip HTML tags, fix encoding, and collapse whitespace."""
    if not raw:
        return ""
    text = BeautifulSoup(raw, "html.parser").get_text(separator=" ")
    text = re.sub(r"\s+", " ", text).strip()
    # Fix common UTF-8 mojibake from RSS feeds (double-encoded curly quotes, dashes, etc.)
    _MOJIBAKE = {
        "\u00e2\u0080\u0099": "\u2019",  # right single quote
        "\u00e2\u0080\u0098": "\u2018",  # left single quote
        "\u00e2\u0080\u009c": "\u201c",  # left double quote
        "\u00e2\u0080\u009d": "\u201d",  # right double quote
        "\u00e2\u0080\u0093": "\u2013",  # en dash
        "\u00e2\u0080\u0094": "\u2014",  # em dash
        "\u00e2\u0080\u00a6": "\u2026",  # ellipsis
        "\u00c2\u00a0": " ",             # non-breaking space
    }
    for bad, good in _MOJIBAKE.items():
        text = text.replace(bad, good)
    # Truncate very long summaries
    if len(text) > 500:
        text = text[:497] + "..."
    return text


# ---------------------------------------------------------------------------
# Full pipeline
# ---------------------------------------------------------------------------

def process_article(article: Article) -> Article:
    """Run full processing pipeline on an article in-place and return it."""
    article.summary = clean_html(article.summary)

    combined = f"{article.title}. {article.summary}"
    article.tickers = extract_tickers(combined)
    article.sentiment_score, article.sentiment_label = score_sentiment(combined)
    article.importance = classify_importance(article.title, article.summary)

    return article

"""
Free RSS feed sources for financial news.
ALL feeds validated as working (April 2026).
Google News proxy used for sources that killed their RSS (Reuters, AP).
"""

from models import FeedSource

# ---------------------------------------------------------------------------
# FINANCIALJUICE (real-time wire service — central bank quotes, geopolitics, macro flashes)
# ---------------------------------------------------------------------------
FINANCIALJUICE_FEEDS = [
    FeedSource("FinancialJuice", "https://www.financialjuice.com/feed.ashx?xy=rss", "markets", 30),
]

# ---------------------------------------------------------------------------
# MACRO / CENTRAL BANKS / ECONOMICS
# ---------------------------------------------------------------------------
MACRO_FEEDS = [
    FeedSource("Federal Reserve", "https://www.federalreserve.gov/feeds/press_all.xml", "macro", 120),
    FeedSource("ECB Press", "https://www.ecb.europa.eu/rss/press.html", "macro", 300),
    FeedSource("BIS Speeches", "https://www.bis.org/doclist/cbspeeches.rss", "macro", 300),
    FeedSource("BBC Economy", "https://feeds.bbci.co.uk/news/business/economy/rss.xml", "macro", 120),
    FeedSource("Calculated Risk", "https://www.calculatedriskblog.com/feeds/posts/default", "macro", 300),
]

# ---------------------------------------------------------------------------
# MAJOR BUSINESS / MARKETS NEWS
# ---------------------------------------------------------------------------
MAJOR_NEWS_FEEDS = [
    # CNBC (all validated)
    FeedSource("CNBC Top News", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114", "markets", 30),
    FeedSource("CNBC World", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100727362", "markets", 60),
    FeedSource("CNBC Earnings", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=15839135", "earnings", 60),
    FeedSource("CNBC Finance", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000664", "markets", 60),
    FeedSource("CNBC Tech", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=19854910", "tech", 60),

    # MarketWatch (validated)
    FeedSource("MarketWatch Top", "https://feeds.marketwatch.com/marketwatch/topstories", "markets", 30),
    FeedSource("MarketWatch Markets", "https://feeds.marketwatch.com/marketwatch/marketpulse", "markets", 30),

    # Wall Street Journal (all validated)
    FeedSource("WSJ Markets", "https://feeds.a.dj.com/rss/RSSMarketsMain.xml", "markets", 30),
    FeedSource("WSJ Business", "https://feeds.a.dj.com/rss/WSJcomUSBusiness.xml", "markets", 60),
    FeedSource("WSJ World", "https://feeds.a.dj.com/rss/RSSWorldNews.xml", "geopolitics", 60),
    FeedSource("WSJ Tech", "https://feeds.a.dj.com/rss/RSSWSJD.xml", "tech", 60),

    # Google News proxies for Reuters & AP (killed their own RSS feeds)
    FeedSource("Reuters via Google", "https://news.google.com/rss/search?q=when:12h+allinurl:reuters.com&hl=en-US&gl=US&ceid=US:en", "markets", 60),
    FeedSource("AP via Google", "https://news.google.com/rss/search?q=when:12h+allinurl:apnews.com+business&hl=en-US&gl=US&ceid=US:en", "markets", 60),

    # Google News topic feeds (fast, always up-to-date)
    FeedSource("Google News Business", "https://news.google.com/rss/topics/CAAqJggKIiBDQkFTRWdvSUwyMHZNRGx6TVdZU0FtVnVHZ0pWVXlnQVAB?hl=en-US&gl=US&ceid=US:en", "markets", 30),
    FeedSource("Google News Markets", "https://news.google.com/rss/search?q=stock+market+OR+wall+street+OR+S%26P+500+when:4h&hl=en-US&gl=US&ceid=US:en", "markets", 30),

    # Yahoo Finance (validated)
    FeedSource("Yahoo Finance", "https://finance.yahoo.com/news/rssindex", "markets", 60),

    # BBC (validated)
    FeedSource("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml", "markets", 60),
]

# ---------------------------------------------------------------------------
# EQUITIES / INDIVIDUAL STOCKS
# ---------------------------------------------------------------------------
EQUITY_FEEDS = [
    FeedSource("Seeking Alpha Market News", "https://seekingalpha.com/market_currents.xml", "equities", 30),
    FeedSource("Motley Fool", "https://www.fool.com/feeds/index.aspx", "equities", 120),
    FeedSource("Benzinga", "https://www.benzinga.com/feed", "equities", 30),
    FeedSource("TheStreet", "https://www.thestreet.com/.rss/full/", "equities", 60),
    FeedSource("Investing Live", "https://investinglive.com/rss/", "equities", 60),
    # Google News for earnings specifically (high-frequency during earnings season)
    FeedSource("Google Earnings", "https://news.google.com/rss/search?q=earnings+report+OR+earnings+beat+OR+earnings+miss+when:4h&hl=en-US&gl=US&ceid=US:en", "earnings", 60),
]

# ---------------------------------------------------------------------------
# FOREX / CURRENCIES
# ---------------------------------------------------------------------------
FOREX_FEEDS = [
    FeedSource("ForexLive", "https://www.forexlive.com/feed", "forex", 30),
    FeedSource("FXStreet News", "https://www.fxstreet.com/rss", "forex", 60),
    FeedSource("Investing.com Forex", "https://www.investing.com/rss/news_301.rss", "forex", 60),
    FeedSource("Google Forex News", "https://news.google.com/rss/search?q=forex+OR+currency+OR+dollar+OR+euro+OR+yen+when:8h&hl=en-US&gl=US&ceid=US:en", "forex", 60),
]

# ---------------------------------------------------------------------------
# COMMODITIES / ENERGY
# ---------------------------------------------------------------------------
COMMODITY_FEEDS = [
    FeedSource("Investing.com Commodities", "https://www.investing.com/rss/news_11.rss", "commodities", 60),
    FeedSource("Rigzone", "https://www.rigzone.com/news/rss/rigzone_latest.aspx", "commodities", 120),
    FeedSource("EIA Today in Energy", "https://www.eia.gov/rss/todayinenergy.xml", "commodities", 300),
    FeedSource("Mining.com", "https://www.mining.com/feed/", "commodities", 120),
    FeedSource("Google Oil News", "https://news.google.com/rss/search?q=crude+oil+OR+gold+price+OR+commodities+when:8h&hl=en-US&gl=US&ceid=US:en", "commodities", 60),
]

# ---------------------------------------------------------------------------
# CRYPTO
# ---------------------------------------------------------------------------
CRYPTO_FEEDS = [
    FeedSource("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/", "crypto", 30),
    FeedSource("CoinTelegraph", "https://cointelegraph.com/rss", "crypto", 30),
    FeedSource("The Block", "https://www.theblock.co/rss.xml", "crypto", 60),
    FeedSource("Decrypt", "https://decrypt.co/feed", "crypto", 60),
    FeedSource("Bitcoin Magazine", "https://bitcoinmagazine.com/feed", "crypto", 120),
    FeedSource("CryptoSlate", "https://cryptoslate.com/feed/", "crypto", 60),
    FeedSource("Blockworks", "https://blockworks.co/feed", "crypto", 60),
]

# ---------------------------------------------------------------------------
# TECH / AI
# ---------------------------------------------------------------------------
TECH_FEEDS = [
    FeedSource("CNBC Tech", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=19854910", "tech", 60),
    FeedSource("WSJ Tech", "https://feeds.a.dj.com/rss/RSSWSJD.xml", "tech", 60),
    FeedSource("TechCrunch", "https://techcrunch.com/feed/", "tech", 60),
    FeedSource("Ars Technica", "https://feeds.arstechnica.com/arstechnica/technology-lab", "tech", 120),
    FeedSource("The Verge", "https://www.theverge.com/rss/index.xml", "tech", 60),
    FeedSource("Wired Business", "https://www.wired.com/feed/category/business/latest/rss", "tech", 120),
    FeedSource("VentureBeat", "https://venturebeat.com/feed/", "tech", 60),
    FeedSource("MIT Tech Review", "https://www.technologyreview.com/feed/", "tech", 120),
    FeedSource("Hacker News Best", "https://hnrss.org/best", "tech", 120),
    FeedSource("SemiAnalysis", "https://www.semianalysis.com/feed", "tech", 300),
    FeedSource("Google AI News", "https://news.google.com/rss/search?q=artificial+intelligence+OR+AI+chip+OR+nvidia+OR+openai+when:8h&hl=en-US&gl=US&ceid=US:en", "tech", 60),
]

# ---------------------------------------------------------------------------
# PRESS RELEASES / FILINGS (M&A, EARNINGS, IPO)
# ---------------------------------------------------------------------------
PRESS_RELEASE_FEEDS = [
    FeedSource("GlobeNewsWire M&A", "https://www.globenewswire.com/RssFeed/subjectcode/01-MER/feedTitle/Mergers_and_Acquisitions", "press", 60),
    FeedSource("GlobeNewsWire Earnings", "https://www.globenewswire.com/RssFeed/subjectcode/02-ERN/feedTitle/Earnings", "earnings", 60),
    FeedSource("GlobeNewsWire IPO", "https://www.globenewswire.com/RssFeed/subjectcode/05-IPO/feedTitle/IPOs", "press", 120),
    FeedSource("PR Newswire Business", "https://www.prnewswire.com/rss/news-releases-list.rss", "press", 60),
    FeedSource("BusinessWire", "https://feed.businesswire.com/rss/home/?rss=G1QFDERJXkJeEFtRWA==", "press", 60),
]

# ---------------------------------------------------------------------------
# GEOPOLITICS / WORLD AFFAIRS
# ---------------------------------------------------------------------------
GEOPOLITICS_FEEDS = [
    FeedSource("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml", "geopolitics", 60),
    FeedSource("Foreign Affairs", "https://www.foreignaffairs.com/rss.xml", "geopolitics", 300),
    FeedSource("SCMP Economy", "https://www.scmp.com/rss/5/feed", "geopolitics", 120),
    FeedSource("Japan Times Business", "https://www.japantimes.co.jp/feed/", "geopolitics", 120),
    FeedSource("Google Geopolitics", "https://news.google.com/rss/search?q=geopolitics+OR+tariffs+OR+sanctions+OR+trade+war+when:12h&hl=en-US&gl=US&ceid=US:en", "geopolitics", 120),
]

# ---------------------------------------------------------------------------
# ALTERNATIVE / OPINION / TRADING
# ---------------------------------------------------------------------------
ALTERNATIVE_FEEDS = [
    FeedSource("ZeroHedge", "https://cms.zerohedge.com/fullrss2.xml", "alternative", 30),
    FeedSource("Mish Talk", "https://mishtalk.com/feed", "alternative", 300),
    FeedSource("Wolf Street", "https://wolfstreet.com/feed/", "alternative", 120),
    FeedSource("Naked Capitalism", "https://www.nakedcapitalism.com/feed", "alternative", 300),
    FeedSource("Of Dollars and Data", "https://ofdollarsanddata.com/feed/", "alternative", 300),
]

# ---------------------------------------------------------------------------
# REAL ESTATE / HOUSING
# ---------------------------------------------------------------------------
REAL_ESTATE_FEEDS = [
    FeedSource("HousingWire", "https://www.housingwire.com/feed/", "real_estate", 120),
]

# ---------------------------------------------------------------------------
# BREAKING NEWS (very high frequency — Google News "when:1h" queries)
# These catch breaking market-moving events fast.
# ---------------------------------------------------------------------------
BREAKING_FEEDS = [
    FeedSource("Breaking Markets", "https://news.google.com/rss/search?q=breaking+stock+market+OR+breaking+fed+OR+breaking+economy+when:1h&hl=en-US&gl=US&ceid=US:en", "markets", 30),
    FeedSource("Breaking Macro", "https://news.google.com/rss/search?q=breaking+inflation+OR+jobs+report+OR+rate+decision+OR+GDP+when:2h&hl=en-US&gl=US&ceid=US:en", "macro", 60),
]

# ---------------------------------------------------------------------------
# ALL FEEDS COMBINED
# ---------------------------------------------------------------------------
ALL_FEEDS: list[FeedSource] = [
    *FINANCIALJUICE_FEEDS,
    *MACRO_FEEDS,
    *MAJOR_NEWS_FEEDS,
    *EQUITY_FEEDS,
    *FOREX_FEEDS,
    *COMMODITY_FEEDS,
    *CRYPTO_FEEDS,
    *TECH_FEEDS,
    *PRESS_RELEASE_FEEDS,
    *GEOPOLITICS_FEEDS,
    *ALTERNATIVE_FEEDS,
    *REAL_ESTATE_FEEDS,
    *BREAKING_FEEDS,
]

# De-duplicate by URL (some feeds appear in multiple categories)
_seen_urls: set[str] = set()
_unique: list[FeedSource] = []
for f in ALL_FEEDS:
    if f.url not in _seen_urls:
        _seen_urls.add(f.url)
        _unique.append(f)
ALL_FEEDS = _unique

CATEGORIES = sorted({f.category for f in ALL_FEEDS})

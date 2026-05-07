"""
Async RSS feed scraper.
Polls all configured feeds, extracts new articles, deduplicates,
and pushes through the processing pipeline.
"""

from __future__ import annotations
import asyncio
import logging
import time
from collections import defaultdict
from datetime import datetime, timezone, timedelta

import feedparser
import httpx
from dateutil import parser as dateutil_parser

from models import Article, FeedSource
from feeds import ALL_FEEDS
from processor import process_article, clean_html

logger = logging.getLogger("newsflux.scraper")

# Max concurrent HTTP requests to avoid hammering sources
MAX_CONCURRENT = 25
# Keep seen article IDs for 24 hours
SEEN_TTL = 86400
# HTTP timeout per feed
FETCH_TIMEOUT = 15.0


class FeedScraper:
    """
    Continuously polls RSS feeds and emits processed Article objects
    via the on_article callback.
    """

    def __init__(self, on_article):
        """
        Args:
            on_article: async callable(Article) invoked for each new article.
        """
        self.on_article = on_article
        self._seen: dict[str, float] = {}          # article_id -> timestamp
        self._last_poll: dict[str, float] = {}      # feed_url -> last poll time
        self._feed_errors: dict[str, int] = defaultdict(int)
        self._semaphore = asyncio.Semaphore(MAX_CONCURRENT)
        self._client: httpx.AsyncClient | None = None
        self._running = False
        self.stats = {
            "total_articles": 0,
            "active_feeds": 0,
            "failed_feeds": 0,
            "last_poll": None,
        }

    async def start(self):
        """Start the polling loop."""
        self._running = True
        self._client = httpx.AsyncClient(
            timeout=FETCH_TIMEOUT,
            follow_redirects=True,
            headers={
                "User-Agent": "NewsFlux/1.0 (RSS Reader; +https://github.com/newsflux)",
                "Accept": "application/rss+xml, application/xml, text/xml, */*",
            },
        )
        logger.info(f"Starting scraper with {len(ALL_FEEDS)} feeds")
        try:
            await self._poll_loop()
        finally:
            await self._client.aclose()

    def stop(self):
        self._running = False

    async def _poll_loop(self):
        """Main loop: poll all feeds that are due, sleep, repeat."""
        while self._running:
            now = time.time()
            due_feeds = [
                f for f in ALL_FEEDS
                if f.enabled and (now - self._last_poll.get(f.url, 0)) >= f.poll_interval
            ]

            if due_feeds:
                tasks = [self._poll_feed(f) for f in due_feeds]
                results = await asyncio.gather(*tasks, return_exceptions=True)

                active = sum(1 for r in results if r is True)
                failed = sum(1 for r in results if r is False or isinstance(r, Exception))
                self.stats["active_feeds"] = len([
                    f for f in ALL_FEEDS if self._feed_errors.get(f.url, 0) < 5
                ])
                self.stats["failed_feeds"] = len([
                    f for f in ALL_FEEDS if self._feed_errors.get(f.url, 0) >= 5
                ])
                self.stats["last_poll"] = datetime.now(timezone.utc).isoformat()

            # Clean expired entries from seen set
            self._clean_seen()

            # Sleep briefly then check for due feeds again
            await asyncio.sleep(5)

    async def _poll_feed(self, feed: FeedSource) -> bool:
        """Poll a single feed. Returns True if successful."""
        async with self._semaphore:
            try:
                resp = await self._client.get(feed.url)
                resp.raise_for_status()
                self._last_poll[feed.url] = time.time()
                self._feed_errors[feed.url] = 0
            except Exception as e:
                self._feed_errors[feed.url] += 1
                if self._feed_errors[feed.url] <= 3:
                    logger.warning(f"Feed error ({feed.name}): {e}")
                elif self._feed_errors[feed.url] == 4:
                    logger.error(f"Feed disabled after repeated failures: {feed.name}")
                return False

            try:
                parsed = feedparser.parse(resp.text)
                new_count = 0
                for entry in parsed.entries:
                    article = self._entry_to_article(entry, feed)
                    if article and article.id not in self._seen:
                        self._seen[article.id] = time.time()
                        article = process_article(article)
                        self.stats["total_articles"] += 1
                        new_count += 1
                        await self.on_article(article)

                if new_count > 0:
                    logger.debug(f"{feed.name}: {new_count} new articles")
                return True

            except Exception as e:
                logger.error(f"Parse error ({feed.name}): {e}")
                return False

    def _entry_to_article(self, entry, feed: FeedSource) -> Article | None:
        """Convert a feedparser entry to an Article."""
        title = clean_html(getattr(entry, "title", "")).strip()
        if not title:
            return None

        link = getattr(entry, "link", "")
        if not link:
            return None

        # Parse published date
        published = None
        for date_field in ("published_parsed", "updated_parsed", "created_parsed"):
            tp = getattr(entry, date_field, None)
            if tp:
                try:
                    published = datetime(*tp[:6], tzinfo=timezone.utc)
                except Exception:
                    pass
                break

        if not published:
            date_str = getattr(entry, "published", "") or getattr(entry, "updated", "")
            if date_str:
                try:
                    published = dateutil_parser.parse(date_str)
                    if published.tzinfo is None:
                        published = published.replace(tzinfo=timezone.utc)
                except Exception:
                    pass

        if not published:
            published = datetime.now(timezone.utc)

        # Skip articles older than 48 hours
        if (datetime.now(timezone.utc) - published) > timedelta(hours=48):
            return None

        # Get summary
        summary = ""
        if hasattr(entry, "summary"):
            summary = entry.summary
        elif hasattr(entry, "description"):
            summary = entry.description

        article_id = Article.make_id(link, title)

        return Article(
            id=article_id,
            title=title,
            url=link,
            source=feed.name,
            category=feed.category,
            published=published,
            summary=summary,
        )

    def _clean_seen(self):
        """Remove seen entries older than TTL."""
        now = time.time()
        expired = [k for k, v in self._seen.items() if (now - v) > SEEN_TTL]
        for k in expired:
            del self._seen[k]

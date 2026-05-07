"""
Validate all RSS feed URLs — tests that each feed is reachable and returns parseable RSS/Atom.
"""

import asyncio
import sys
import httpx
import feedparser

from feeds import ALL_FEEDS

TIMEOUT = 15.0
MAX_CONCURRENT = 15


async def check_feed(client, feed, sem):
    async with sem:
        try:
            resp = await client.get(feed.url, follow_redirects=True)
            if resp.status_code >= 400:
                return (feed, "FAIL", f"HTTP {resp.status_code}")

            parsed = feedparser.parse(resp.text)
            n = len(parsed.entries)
            if n == 0 and not parsed.feed.get("title"):
                return (feed, "EMPTY", "No entries and no feed title — may not be RSS")
            return (feed, "OK", f"{n} entries")
        except httpx.TimeoutException:
            return (feed, "TIMEOUT", "Request timed out")
        except Exception as e:
            return (feed, "ERROR", str(e)[:80])


async def main():
    sem = asyncio.Semaphore(MAX_CONCURRENT)
    async with httpx.AsyncClient(
        timeout=TIMEOUT,
        headers={"User-Agent": "NewsFlux/1.0 (Feed Validator)"},
        follow_redirects=True,
    ) as client:
        tasks = [check_feed(client, f, sem) for f in ALL_FEEDS]
        results = await asyncio.gather(*tasks)

    ok = [r for r in results if r[1] == "OK"]
    empty = [r for r in results if r[1] == "EMPTY"]
    fail = [r for r in results if r[1] in ("FAIL", "TIMEOUT", "ERROR")]

    print(f"\n{'='*70}")
    print(f"FEED VALIDATION RESULTS")
    print(f"{'='*70}")
    print(f"  Total feeds: {len(ALL_FEEDS)}")
    print(f"  OK:          {len(ok)}")
    print(f"  Empty/Weird: {len(empty)}")
    print(f"  Failed:      {len(fail)}")
    print(f"{'='*70}\n")

    if fail:
        print("FAILED FEEDS:")
        for feed, status, msg in sorted(fail, key=lambda x: x[0].name):
            print(f"  [{status:7s}] {feed.name:30s} {msg}")
            print(f"           {feed.url}")
        print()

    if empty:
        print("EMPTY/UNUSUAL FEEDS:")
        for feed, status, msg in sorted(empty, key=lambda x: x[0].name):
            print(f"  [{status:7s}] {feed.name:30s} {msg}")
            print(f"           {feed.url}")
        print()

    if ok:
        print("WORKING FEEDS:")
        for feed, status, msg in sorted(ok, key=lambda x: x[0].category):
            print(f"  [{feed.category:12s}] {feed.name:30s} {msg}")
    print()


if __name__ == "__main__":
    asyncio.run(main())

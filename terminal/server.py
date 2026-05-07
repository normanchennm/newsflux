"""
NewsFlux server — FastAPI + WebSocket.

Run with:
    python server.py
or:
    uvicorn server:app --reload --host 0.0.0.0 --port 8000
"""

from __future__ import annotations
import asyncio
import json
import logging
from collections import deque
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from models import Article
from scraper import FeedScraper
from feeds import ALL_FEEDS, CATEGORIES
from llm_brief import generate_brief

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

MAX_ARTICLES = 5000   # keep in memory
HOST = "0.0.0.0"
PORT = 8000

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("newsflux.server")

# In-memory article store (newest first)
articles: deque[dict] = deque(maxlen=MAX_ARTICLES)

# Connected WebSocket clients
clients: set[WebSocket] = set()

# Scraper instance (initialized on startup)
scraper: FeedScraper | None = None


# ---------------------------------------------------------------------------
# WebSocket broadcast
# ---------------------------------------------------------------------------

async def broadcast(article: Article):
    """Send a new article to all connected WebSocket clients."""
    data = article.to_json()
    articles.appendleft(article.to_dict())

    dead = set()
    for ws in clients:
        try:
            await ws.send_text(data)
        except Exception:
            dead.add(ws)
    clients.difference_update(dead)


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app):
    global scraper
    scraper = FeedScraper(on_article=broadcast)
    task = asyncio.create_task(scraper.start())
    logger.info(f"NewsFlux started - {len(ALL_FEEDS)} feeds, serving on port {PORT}")
    yield
    scraper.stop()
    task.cancel()


# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

app = FastAPI(title="NewsFlux Terminal", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# WebSocket endpoint
# ---------------------------------------------------------------------------

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    clients.add(ws)
    logger.info(f"Client connected ({len(clients)} total)")

    # Send recent articles as initial payload
    try:
        init_payload = json.dumps({
            "type": "init",
            "articles": list(articles)[:200],
            "stats": scraper.stats if scraper else {},
            "categories": CATEGORIES,
            "sources": sorted({f.name for f in ALL_FEEDS}),
        })
        await ws.send_text(init_payload)
    except Exception:
        pass

    try:
        while True:
            # Keep connection alive; handle client messages if needed
            data = await ws.receive_text()
            # Could handle client commands here (e.g., filter subscriptions)
    except WebSocketDisconnect:
        pass
    finally:
        clients.discard(ws)
        logger.info(f"Client disconnected ({len(clients)} total)")


# ---------------------------------------------------------------------------
# REST endpoints
# ---------------------------------------------------------------------------

@app.get("/api/articles")
async def get_articles(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    category: str | None = None,
    sentiment: str | None = None,
    ticker: str | None = None,
    importance: str | None = None,
    search: str | None = None,
):
    """Return filtered articles."""
    result = list(articles)

    if category:
        result = [a for a in result if a["category"] == category]
    if sentiment:
        result = [a for a in result if a["sentiment_label"] == sentiment]
    if ticker:
        t = ticker.upper()
        result = [a for a in result if t in a.get("tickers", [])]
    if importance:
        result = [a for a in result if a["importance"] == importance]
    if search:
        q = search.lower()
        result = [a for a in result if q in a["title"].lower() or q in a.get("summary", "").lower()]

    total = len(result)
    result = result[offset:offset + limit]
    return JSONResponse({"total": total, "articles": result})


@app.get("/api/stats")
async def get_stats():
    return JSONResponse({
        "total_articles": len(articles),
        "connected_clients": len(clients),
        **(scraper.stats if scraper else {}),
        "feed_count": len(ALL_FEEDS),
        "categories": CATEGORIES,
    })


@app.get("/api/sources")
async def get_sources():
    return JSONResponse({
        "sources": [
            {"name": f.name, "url": f.url, "category": f.category, "interval": f.poll_interval}
            for f in ALL_FEEDS
        ]
    })


@app.get("/api/brief")
async def get_brief(provider: str | None = None):
    """Generate an LLM-powered market brief from recent headlines."""
    result = await generate_brief(list(articles), provider=provider)
    return JSONResponse(result)


@app.get("/api/zero-dte", response_class=HTMLResponse)
async def get_zero_dte(dte: int = Query(0, ge=0, le=365)):
    """Return options visual dashboard HTML for a given DTE."""
    import sys, os
    spx_path = os.path.join(os.path.dirname(__file__), "..", "spx-0dte-azure")
    if spx_path not in sys.path:
        sys.path.insert(0, spx_path)
    try:
        from shared_code.zero_dte_levels import generate_zero_dte_html
        loop = asyncio.get_event_loop()
        html = await loop.run_in_executor(None, generate_zero_dte_html, dte)
        return html
    except Exception as e:
        logger.error(f"0DTE data failed: {e}")
        return f"<p>0DTE data unavailable: {e}</p>"


# ---------------------------------------------------------------------------
# Serve frontend
# ---------------------------------------------------------------------------

_index_path = Path(__file__).parent / "index.html"

@app.get("/", response_class=HTMLResponse)
async def serve_frontend():
    return _index_path.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host=HOST, port=PORT, log_level="info")

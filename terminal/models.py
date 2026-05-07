from __future__ import annotations
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
import hashlib
import json


@dataclass
class Article:
    id: str
    title: str
    url: str
    source: str
    category: str
    published: datetime
    summary: str = ""
    sentiment_score: float = 0.0      # -1.0 to 1.0
    sentiment_label: str = "neutral"   # bullish / bearish / neutral
    tickers: list[str] = field(default_factory=list)
    importance: str = "medium"         # high / medium / low
    ingested_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def to_dict(self) -> dict:
        d = asdict(self)
        d["published"] = self.published.isoformat()
        d["ingested_at"] = self.ingested_at.isoformat()
        return d

    def to_json(self) -> str:
        return json.dumps(self.to_dict())

    @staticmethod
    def make_id(url: str, title: str) -> str:
        raw = f"{url}|{title.strip().lower()}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]


@dataclass
class FeedSource:
    name: str
    url: str
    category: str
    poll_interval: int = 60   # seconds between polls
    enabled: bool = True

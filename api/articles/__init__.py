import json
import azure.functions as func
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from shared import get_articles, CATEGORIES, FEEDS


def main(req: func.HttpRequest) -> func.HttpResponse:
    articles = get_articles()
    return func.HttpResponse(
        json.dumps({
            "total": len(articles),
            "articles": articles[:500],
            "stats": {
                "total_articles": len(articles),
                "feed_count": len(FEEDS),
                "active_feeds": len(FEEDS),
                "categories": CATEGORIES,
            },
        }),
        mimetype="application/json",
    )

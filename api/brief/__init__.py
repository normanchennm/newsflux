import json
import os
import azure.functions as func
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from shared import get_articles

ENDPOINT = os.environ.get("AZURE_OPENAI_ENDPOINT", "")
KEY = os.environ.get("AZURE_OPENAI_KEY", "")
DEPLOYMENT = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-5.3-chat")


def main(req: func.HttpRequest) -> func.HttpResponse:
    articles = get_articles()

    if not KEY:
        return func.HttpResponse(
            json.dumps({"brief": "AZURE_OPENAI_KEY not configured.", "generated_at": ""}),
            mimetype="application/json")

    from openai import AzureOpenAI
    from datetime import datetime, timezone

    lines = []
    for a in articles[:40]:
        lines.append(f"[{a['importance'].upper()}] [{a['sentiment_label']} ({a['sentiment_score']:.2f})] "
                     f"[{a['source']}] {a['title']}")

    bullish = sum(1 for a in articles if a["sentiment_label"] == "bullish")
    bearish = sum(1 for a in articles if a["sentiment_label"] == "bearish")

    try:
        client = AzureOpenAI(azure_endpoint=ENDPOINT, api_key=KEY, api_version="2024-10-21")
        resp = client.chat.completions.create(
            model=DEPLOYMENT,
            messages=[
                {"role": "system", "content": "You are a senior financial markets analyst. Write a concise market brief (150-200 words) with: **MARKET PULSE** (1 sentence), **KEY MOVERS** (3-4 bullets), **OUTLOOK** (1-2 sentences). Be direct, use trading language."},
                {"role": "user", "content": f"Sentiment: {bullish} bullish, {bearish} bearish out of {len(articles)}.\n\n" + "\n".join(lines)},
            ],
            max_completion_tokens=5000,
        )
        brief = resp.choices[0].message.content or ""
    except Exception as e:
        brief = f"Error: {e}"

    return func.HttpResponse(
        json.dumps({"brief": brief, "generated_at": datetime.now(timezone.utc).isoformat()}),
        mimetype="application/json")

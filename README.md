# NewsFlux

Real-time financial news terminal with AI market briefs, 0DTE options flow, GEX analysis, and whale activity tracking.

## Structure

```
terminal/   Local WebSocket terminal (FastAPI + Python)
src/        Azure Static Web App frontend (polling, 15s refresh)
api/        Azure Functions backend (articles, brief, stats, zerodte)
```

## Terminal (localhost, real-time)

```bash
cd terminal
pip install -r requirements.txt
python server.py
# Open http://localhost:8000
```

## SWA (live at https://yellow-bay-01bd0e80f.2.azurestaticapps.net)

Auto-deploys on push to `main` via GitHub Actions.

Set these secrets in GitHub → Settings → Secrets:
- `AZURE_STATIC_WEB_APPS_API_TOKEN` — from Azure Portal → Static Web App → Manage deployment token

Set these in the Azure Functions app settings:
- `AZURE_OPENAI_ENDPOINT`
- `AZURE_OPENAI_KEY`
- `AZURE_OPENAI_DEPLOYMENT`

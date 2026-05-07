"""
0DTE visual dashboard — returns rendered HTML identical to localhost.
GEX profile bars, premium flow gauge, macro heatmap, whale activity.
"""

import azure.functions as func
import pandas as pd
import yfinance as yf
from datetime import datetime, timezone, timedelta

def _sf(val, d=2):
    try: return round(float(val), d)
    except: return None

def _color(val):
    if val is None: return "#888"
    return "#2e7d32" if val > 0 else "#c62828" if val < 0 else "#888"

def _pct_color(pct):
    if pct is None: return "#1e293b", "#888"
    ap = abs(pct)
    if pct > 0:
        if ap > 2: return "#1b5e20", "#fff"
        elif ap > 1: return "#2e7d32", "#fff"
        elif ap > 0.5: return "#c8e6c9", "#1b5e20"
        return "#e8f5e9", "#2e7d32"
    else:
        if ap > 2: return "#b71c1c", "#fff"
        elif ap > 1: return "#c62828", "#fff"
        elif ap > 0.5: return "#ffcdd2", "#b71c1c"
        return "#ffebee", "#c62828"


def _fetch_macro():
    tickers_map = {
        "^GSPC": ("SPX","index"), "QQQ": ("QQQ","index"), "DIA": ("Dow","index"),
        "IWM": ("Russell","index"), "DX-Y.NYB": ("DXY","fx"),
        "CL=F": ("Crude","commodity"), "GC=F": ("Gold","commodity"),
        "SI=F": ("Silver","commodity"), "^VIX": ("VIX","vol"),
        "^TNX": ("10Y","rates"), "EURUSD=X": ("EUR/USD","fx"),
        "JPY=X": ("USD/JPY","fx"), "TLT": ("20Y Bond","rates"),
    }
    try:
        df = yf.download(list(tickers_map.keys()), period="5d", interval="1d", progress=False, group_by="ticker")
    except:
        return ""

    groups = {"index":[], "vol":[], "rates":[], "fx":[], "commodity":[]}
    for sym, (name, grp) in tickers_map.items():
        try:
            close = df[sym]["Close"].dropna()
            if len(close) < 2: continue
            last, prev = _sf(close.iloc[-1]), _sf(close.iloc[-2])
            chg_pct = _sf((last - prev) / prev * 100)
            groups.setdefault(grp, []).append({"name": name, "last": last, "chg_pct": chg_pct})
        except: continue

    cells = ""
    for grp, label in [("index","Indices"),("vol","Volatility"),("rates","Rates"),("fx","Currencies"),("commodity","Commodities")]:
        items = groups.get(grp, [])
        if not items: continue
        gcells = ""
        for m in items:
            bg, fg = _pct_color(m["chg_pct"])
            gcells += f'<td style="padding:6px 8px;background:{bg};border:1px solid #333;text-align:center;min-width:72px;"><div style="font-size:10px;font-weight:bold;color:{fg};">{m["name"]}</div><div style="font-size:13px;font-family:monospace;font-weight:bold;color:{fg};">{m["chg_pct"]:+.2f}%</div><div style="font-size:10px;color:{fg};opacity:0.8;">{m["last"]:,.2f}</div></td>'
        cells += f'<tr><td style="padding:4px 8px;font-size:10px;font-weight:bold;text-transform:uppercase;color:#94a3b8;background:#1e293b;border:1px solid #333;">{label}</td>{gcells}</tr>'

    return f'<div style="padding:14px 0;"><h3 style="border-bottom:1px solid #334155;padding-bottom:6px;color:#e2e8f0;">Macro Heatmap</h3><table style="border-collapse:collapse;margin-top:8px;">{cells}</table></div>'


def _fetch_chain(symbol, target_dte):
    try:
        t = yf.Ticker(symbol)
        exps = t.options
        if not exps: return None

        today = datetime.now().date()
        best_exp = min(exps, key=lambda e: abs((datetime.strptime(e, "%Y-%m-%d").date() - today).days - target_dte))
        chain = t.option_chain(best_exp)
        calls, puts = chain.calls, chain.puts
        spot = _sf(t.fast_info.get("lastPrice", 0) or 0)

        strikes = sorted(set(calls["strike"]) | set(puts["strike"]))
        data = []
        total_cv, total_pv, total_cp, total_pp = 0, 0, 0, 0

        for s in strikes:
            cr = calls[calls["strike"] == s]
            pr = puts[puts["strike"] == s]
            cv = int(cr["volume"].sum()) if not cr.empty and cr["volume"].notna().any() else 0
            pv = int(pr["volume"].sum()) if not pr.empty and pr["volume"].notna().any() else 0
            co = int(cr["openInterest"].sum()) if not cr.empty and cr["openInterest"].notna().any() else 0
            po = int(pr["openInterest"].sum()) if not pr.empty and pr["openInterest"].notna().any() else 0
            cp = float(cr["lastPrice"].iloc[0]) if not cr.empty else 0
            pp = float(pr["lastPrice"].iloc[0]) if not pr.empty else 0

            total_cv += cv; total_pv += pv
            total_cp += cv * cp * 100; total_pp += pv * pp * 100

            use_vol = (co + po == 0 and cv + pv > 0)
            ec, ep = (cv, pv) if use_vol else (co, po)
            et = ec + ep

            data.append({"strike": _sf(s,1), "c_vol": cv, "p_vol": pv, "c_oi": ec, "p_oi": ep,
                         "total_oi": et, "net": ec - ep, "using_vol": use_vol})

        by_oi = sorted(data, key=lambda x: x["total_oi"], reverse=True)
        gamma_pin = by_oi[0] if by_oi else None
        max_call = max(data, key=lambda x: x["c_oi"]) if data else None
        max_put = max(data, key=lambda x: x["p_oi"]) if data else None

        return {
            "symbol": symbol, "expiry": best_exp, "spot": spot,
            "data": data, "gamma_pin": gamma_pin,
            "call_wall": max_call, "put_wall": max_put,
            "total_cv": total_cv, "total_pv": total_pv,
            "total_cp": _sf(total_cp, 0), "total_pp": _sf(total_pp, 0),
            "pc_ratio": _sf(total_pv / max(total_cv, 1)),
            "using_vol": data[0]["using_vol"] if data else False,
        }
    except Exception as e:
        return {"symbol": symbol, "error": str(e)}


def _render_gex(chain):
    if not chain or chain.get("error"):
        return f'<p style="color:#ef4444;">{chain.get("symbol","")}: {chain.get("error","No data")}</p>'

    spot = chain["spot"]
    near = [s for s in chain["data"] if spot and abs(s["strike"] - spot) < spot * 0.05 and s["total_oi"] > 50]
    if not near: return ""

    max_oi = max(max(s["c_oi"], s["p_oi"]) for s in near) or 1
    gp = chain.get("gamma_pin")
    vol_label = "Volume" if chain.get("using_vol") else "OI"

    rows = ""
    for s in sorted(near, key=lambda x: x["strike"], reverse=True):
        cw = s["c_oi"] / max_oi * 100
        pw = s["p_oi"] / max_oi * 100
        is_spot = abs(s["strike"] - spot) < 1
        is_pin = gp and s["strike"] == gp["strike"]
        bg = "#1e293b" if is_spot else ("#423a00" if is_pin else "transparent")

        marker = " ★" if is_pin else (" ◄" if is_spot else "")
        strike_s = f'<b>{s["strike"]:,.0f}</b>' if is_spot or is_pin else f'{s["strike"]:,.0f}'

        rows += f'''<tr style="background:{bg};">
          <td style="padding:1px 4px;width:100px;text-align:right;"><div style="height:10px;width:{pw:.0f}%;background:#c62828;border-radius:2px 0 0 2px;margin-left:auto;"></div></td>
          <td style="padding:1px 6px;font-family:monospace;font-size:11px;text-align:center;width:70px;white-space:nowrap;color:#e2e8f0;">{strike_s}{marker}</td>
          <td style="padding:1px 4px;width:100px;"><div style="height:10px;width:{cw:.0f}%;background:#2e7d32;border-radius:0 2px 2px 0;"></div></td>
          <td style="padding:1px 4px;font-size:9px;color:#94a3b8;font-family:monospace;white-space:nowrap;">{s["net"]:+,}</td>
        </tr>'''

    # Premium flow gauge
    total = (chain["total_cp"] or 0) + (chain["total_pp"] or 0)
    call_pct = chain["total_cp"] / total * 100 if total else 50
    put_pct = 100 - call_pct
    pc = chain["pc_ratio"]
    bias = "BEARISH" if pc > 1.2 else "BULLISH" if pc < 0.8 else "BALANCED"
    bias_c = "#c62828" if pc > 1.2 else "#2e7d32" if pc < 0.8 else "#94a3b8"

    # Whale activity
    unusual = [s for s in chain["data"] if s["c_vol"] + s["p_vol"] > 500 and s["total_oi"] > 0 and (s["c_vol"] + s["p_vol"]) > s["total_oi"] * 3]
    unusual.sort(key=lambda x: x["c_vol"] + x["p_vol"], reverse=True)
    whale_rows = ""
    for u in unusual[:8]:
        is_call = u["c_vol"] > u["p_vol"]
        tc = "#2e7d32" if is_call else "#c62828"
        vol = u["c_vol"] if is_call else u["p_vol"]
        oi = u["c_oi"] if is_call else u["p_oi"]
        ratio = _sf(vol / max(oi, 1), 1)
        whale_rows += f'<tr style="border-bottom:1px solid #1e293b;"><td style="padding:3px 6px;color:{tc};font-weight:bold;font-size:11px;">{"CALL" if is_call else "PUT"}</td><td style="padding:3px 6px;font-family:monospace;font-size:11px;color:#e2e8f0;">{u["strike"]:,.0f}</td><td style="padding:3px 6px;font-family:monospace;font-size:11px;font-weight:bold;color:#e2e8f0;">{vol:,}</td><td style="padding:3px 6px;font-size:11px;color:#94a3b8;">{oi:,}</td><td style="padding:3px 6px;font-size:11px;color:#ef4444;font-weight:bold;">{ratio}x</td></tr>'

    # Key levels
    levels_html = ""
    if gp: levels_html += f'<div style="font-size:12px;color:#e2e8f0;margin:2px 0;">★ <b>{"Vol" if chain["using_vol"] else "Gamma"} Pin:</b> {gp["strike"]:,.0f} ({vol_label}: {gp["total_oi"]:,})</div>'
    cw = chain.get("call_wall")
    if cw: levels_html += f'<div style="font-size:12px;color:#2e7d32;margin:2px 0;">▲ <b>Call Wall:</b> {cw["strike"]:,.0f} (Call {vol_label}: {cw["c_oi"]:,})</div>'
    pw = chain.get("put_wall")
    if pw: levels_html += f'<div style="font-size:12px;color:#c62828;margin:2px 0;">▼ <b>Put Wall:</b> {pw["strike"]:,.0f} (Put {vol_label}: {pw["p_oi"]:,})</div>'

    return f'''
    <div style="padding:14px 0;">
      <h3 style="border-bottom:1px solid #334155;padding-bottom:6px;color:#e2e8f0;">GEX Profile — {chain["symbol"]} ({chain["expiry"]})</h3>
      <p style="font-size:11px;color:#94a3b8;margin:4px 0;">
        <span style="color:#c62828;">◼ Put {vol_label}</span> &nbsp;
        <span style="color:#2e7d32;">◼ Call {vol_label}</span> &nbsp;
        ★ Pin &nbsp; ◄ Spot
        {"<br><span style='color:#f59e0b;'>⚠ 0DTE: Using volume as proxy (OI not published yet)</span>" if chain["using_vol"] else ""}
      </p>

      <div style="background:#111827;padding:8px;border-radius:4px;margin:6px 0;">
        {levels_html}
      </div>

      <table style="border-collapse:collapse;width:100%;margin:8px 0;">{rows}</table>

      <!-- Premium flow -->
      <div style="margin:10px 0;">
        <div style="font-size:12px;color:#e2e8f0;margin-bottom:4px;">
          <b>Net Premium:</b> <span style="color:{bias_c};font-weight:bold;">{bias}</span>
          <span style="color:#94a3b8;"> | P/C: {pc}</span>
        </div>
        <div style="display:flex;align-items:center;gap:4px;font-size:10px;">
          <span style="color:#c62828;width:70px;text-align:right;">${chain["total_pp"]/1e6:.1f}M</span>
          <div style="flex:1;height:14px;background:#1e293b;border-radius:7px;overflow:hidden;display:flex;">
            <div style="width:{put_pct:.0f}%;background:linear-gradient(90deg,#ef5350,#c62828);"></div>
            <div style="width:{call_pct:.0f}%;background:linear-gradient(90deg,#2e7d32,#4caf50);"></div>
          </div>
          <span style="color:#2e7d32;width:70px;">${chain["total_cp"]/1e6:.1f}M</span>
        </div>
      </div>

      <!-- Whale activity -->
      {f"""<div style="margin:10px 0;">
        <b style="font-size:12px;color:#e2e8f0;">Unusual Activity (Vol &gt; 3x OI)</b>
        <table style="border-collapse:collapse;width:100%;margin-top:4px;">
          <tr style="color:#94a3b8;font-size:10px;"><th style="padding:2px 6px;text-align:left;">Type</th><th>Strike</th><th>Volume</th><th>OI</th><th>Vol/OI</th></tr>
          {whale_rows}
        </table>
      </div>""" if whale_rows else ""}
    </div>'''


def main(req: func.HttpRequest) -> func.HttpResponse:
    dte = int(req.params.get("dte", "0"))

    html = _fetch_macro()

    for sym in ["SPY", "QQQ"]:
        chain = _fetch_chain(sym, dte)
        html += _render_gex(chain)

    html += f'<div style="font-size:10px;color:#64748b;padding:8px 0;">Data: yfinance | {dte}DTE | {datetime.now(timezone.utc).strftime("%H:%M UTC")}</div>'

    return func.HttpResponse(html, mimetype="text/html")

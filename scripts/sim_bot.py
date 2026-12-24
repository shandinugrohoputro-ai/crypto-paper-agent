#!/usr/bin/env python3
# Crypto Paper Agent: Binance public market data + IDR paper wallet. No real orders.
import os, sys, time, json, math
from pathlib import Path
from datetime import datetime, timezone
import requests

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data"; WALLET=DATA/"wallet.json"; SIGNALS=DATA/"signals.json"
INITIAL=float(os.getenv("INITIAL_CASH_IDR","1000000"))
MAX_ALLOC=float(os.getenv("MAX_ALLOCATION_IDR","200000"))
MAX_POS=int(os.getenv("MAX_OPEN_POSITIONS","3"))
SL=float(os.getenv("STOP_LOSS_PCT","4"))/100
TP=float(os.getenv("TAKE_PROFIT_PCT","8"))/100
COST=float(os.getenv("COST_PER_SIDE","0.005"))
MIN_VOL=float(os.getenv("MIN_QUOTE_VOLUME_USDT","2000000"))
MAX_UNIVERSE=int(os.getenv("MAX_UNIVERSE","80"))
MIN_SCORE=int(os.getenv("MIN_SIGNAL_SCORE","72"))
BASES=["https://data-api.binance.vision","https://api1.binance.com","https://api2.binance.com","https://api3.binance.com","https://api.binance.com"]
S=requests.Session(); S.headers["User-Agent"]="CryptoPaperAgent/1.0"

def now():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")

def api(path,params=None):
    errors=[]
    for base in BASES:
        try:
            r=S.get(base+path,params=params or {},timeout=15)
            if r.status_code in (418,429):
                errors.append(f"{base} HTTP {r.status_code}"); continue
            r.raise_for_status(); return r.json()
        except requests.RequestException as e: errors.append(f"{base}: {e}")
    raise RuntimeError("Binance API unavailable: "+" | ".join(errors[-3:]))

def fx_rate():
    try:
        r=S.get("https://open.er-api.com/v6/latest/USD",timeout=15); r.raise_for_status()
        rate=float(r.json()["rates"]["IDR"])
        if rate>1000: return rate
    except Exception as e: print("[WARN] FX fallback:",e,file=sys.stderr)
    return float(os.getenv("USD_IDR_FALLBACK","16000"))

def load(path,default):
    if not path.exists(): return default
    try: return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        try: path.rename(path.with_suffix(path.suffix+".corrupt"))
        except OSError: pass
        return default

def save(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    tmp.replace(path)

def default_wallet():
    return {"schema_version":1,"currency":"IDR","initial_cash_idr":INITIAL,"cash_idr":INITIAL,
            "positions":[],"trades":[],"equity_history":[],"created_at":now(),"updated_at":now(),"last_run":None}

def ema(v,n):
    a=2/(n+1); out=[v[0]]
    for x in v[1:]: out.append(a*x+(1-a)*out[-1])
    return out

def rsi(v,n=14):
    dif=[v[i]-v[i-1] for i in range(1,len(v))]
    g=sum(max(x,0) for x in dif[-n:])/n; loss=sum(max(-x,0) for x in dif[-n:])/n
    if loss==0: return 100.0 if g else 50.0
    return 100-100/(1+g/loss)

def universe():
    info=api("/api/v3/exchangeInfo"); tickers=api("/api/v3/ticker/24hr")
    allowed={x["symbol"] for x in info["symbols"] if x.get("status")=="TRADING" and x.get("quoteAsset")=="USDT" and x.get("isSpotTradingAllowed",True)}
    exclude={"USDCUSDT","FDUSDUSDT","TUSDUSDT","USDPUSDT","DAIUSDT"}
    rows=[]
    for t in tickers:
        sym=t.get("symbol","")
        if sym not in allowed or sym in exclude or sym.endswith(("UPUSDT","DOWNUSDT","BULLUSDT","BEARUSDT")): continue
        try:
            qv=float(t["quoteVolume"]); last=float(t["lastPrice"])
            if qv>=MIN_VOL and last>0: rows.append({"symbol":sym,"quote_volume":qv,"change24":float(t["priceChangePercent"]),"last":last})
        except (ValueError,KeyError,TypeError): pass
    return sorted(rows,key=lambda x:x["quote_volume"],reverse=True)[:MAX_UNIVERSE]

def analyze(t,rate):
    raw=api("/api/v3/klines",{"symbol":t["symbol"],"interval":"5m","limit":120})
    if len(raw)<60: return None
    high=[float(x[2]) for x in raw]; close=[float(x[4]) for x in raw]
    vol=[float(x[5]) for x in raw]; qvol=[float(x[7]) for x in raw]; taker=[float(x[10]) for x in raw]
    p=close[-1]; e9=ema(close,9); e21=ema(close,21); e50=ema(close,50); rv=vol[-1]/(sum(vol[-21:-1])/20 or 1)
    bp=taker[-1]/qvol[-1] if qvol[-1] else .5; r=rsi(close)
    r15=p/close[-4]-1; r30=p/close[-7]-1; breakout=p>max(high[-21:-1])
    checks=[(p>e9[-1],8,"Harga di atas EMA9"),(e9[-1]>e21[-1],12,"EMA9 > EMA21"),
      (e21[-1]>e50[-1],8,"EMA21 > EMA50"),(48<=r<=70,10,"RSI momentum"),
      (rv>=1.5,14,"RVOL tinggi"),(bp>=.55,12,"Taker buy dominan"),
      (r15>.002,8,"Momentum 15m positif"),(r30>.004,8,"Momentum 30m positif"),
      (breakout,12,"Breakout high 20 candle"),(t["change24"]>-8,4,"Perubahan 24h tidak terlalu lemah")]
    score=sum(points for ok,points,_ in checks if ok)
    return {"symbol":t["symbol"],"score":min(score,100),"status":"SETUP KUAT" if score>=MIN_SCORE else "WATCH",
      "price_usdt":p,"price_idr":p*rate,"change_24h_pct":t["change24"],"rsi_5m":round(r,2),
      "rvol":round(rv,2),"buy_pressure_pct":round(bp*100,1),"return_15m_pct":round(r15*100,3),
      "return_30m_pct":round(r30*100,3),"reasons":[msg for ok,_,msg in checks if ok],"analyzed_at":now()}

def prices(symbols):
    if not symbols: return {}
    wanted=set(symbols)
    return {x["symbol"]:float(x["price"]) for x in api("/api/v3/ticker/price") if x["symbol"] in wanted}

def equity(w,px,rate):
    value=sum(p["quantity"]*px.get(p["symbol"],p["entry_price_usdt"])*rate*(1-COST) for p in w["positions"])
    return float(w["cash_idr"])+value

def close(w,p,price,rate,reason):
    gross=p["quantity"]*price*rate; proceeds=gross*(1-COST); w["cash_idr"]+=proceeds
    pnl=proceeds-p["entry_total_idr"]
    w["trades"].append({"symbol":p["symbol"],"opened_at":p["opened_at"],"closed_at":now(),
      "entry_price_usdt":p["entry_price_usdt"],"exit_price_usdt":price,"quantity":p["quantity"],
      "entry_total_idr":round(p["entry_total_idr"],2),"exit_proceeds_idr":round(proceeds,2),
      "pnl_idr":round(pnl,2),"pnl_pct":round(pnl/p["entry_total_idr"]*100,3),
      "exit_reason":reason,"cost_per_side":COST})
    w["trades"]=w["trades"][-500:]
    print(f"[SELL PAPER] {p['symbol']} {reason} pnl={pnl:.0f} IDR")

def manage(w,rate):
    px=prices([p["symbol"] for p in w["positions"]]); keep=[]
    for p in w["positions"]:
        price=px.get(p["symbol"])
        if not price: keep.append(p); continue
        change=price/p["entry_price_usdt"]-1
        if change<=-SL: close(w,p,price,rate,"STOP_LOSS")
        elif change>=TP: close(w,p,price,rate,"TAKE_PROFIT")
        else:
            p["last_price_usdt"]=price; p["unrealized_pnl_pct"]=round(change*100,3); keep.append(p)
    w["positions"]=keep
    return px

def scan(rate):
    uni=universe(); print(f"[INFO] Scan {len(uni)} pairs")
    out=[]
    for i,t in enumerate(uni,1):
        try:
            x=analyze(t,rate)
            if x: out.append(x)
        except Exception as e: print(f"[WARN] {t['symbol']}: {type(e).__name__}: {e}",file=sys.stderr)
        if i%10==0: print(f"[INFO] {i}/{len(uni)}")
        time.sleep(.08)
    return sorted(out,key=lambda x:x["score"],reverse=True)[:20]

def entries(w,sigs,rate):
    opened={p["symbol"] for p in w["positions"]}
    for s in sigs:
        if len(w["positions"])>=MAX_POS: break
        if s["status"]!="SETUP KUAT" or s["symbol"] in opened: continue
        eq=equity(w,{},rate); allocation=min(MAX_ALLOC,eq*.20,float(w["cash_idr"]))
        if allocation<25000: break
        qty=allocation/(s["price_idr"]*(1+COST)); fill=s["price_usdt"]*(1+COST)
        debit=qty*s["price_idr"]*(1+COST)
        if debit>w["cash_idr"] or qty<=0: continue
        w["cash_idr"]-=debit
        w["positions"].append({"symbol":s["symbol"],"quantity":qty,"entry_price_usdt":fill,
          "market_entry_price_usdt":s["price_usdt"],"entry_price_idr":fill*rate,
          "entry_total_idr":round(debit,2),"allocation_idr":round(debit,2),
          "stop_loss_usdt":fill*(1-SL),"take_profit_usdt":fill*(1+TP),
          "opened_at":now(),"signal_score":s["score"],"last_price_usdt":s["price_usdt"]})
        opened.add(s["symbol"]); print(f"[BUY PAPER] {s['symbol']} allocation={debit:.0f} IDR")

def main():
    DATA.mkdir(exist_ok=True)
    w=load(WALLET,default_wallet()); w.setdefault("positions",[]); w.setdefault("trades",[]); w.setdefault("equity_history",[])
    w.setdefault("cash_idr",INITIAL); w.setdefault("initial_cash_idr",INITIAL)
    rate=fx_rate(); print(f"[INFO] USD/IDR {rate:.2f}")
    px=manage(w,rate); sigs=scan(rate); entries(w,sigs,rate)
    px.update(prices([p["symbol"] for p in w["positions"]]))
    eq=equity(w,px,rate); initial=float(w["initial_cash_idr"])
    closed=len(w["trades"]); wins=sum(1 for t in w["trades"] if t["pnl_idr"]>0)
    summary={"equity_idr":round(eq,2),"cash_idr":round(w["cash_idr"],2),
      "total_pnl_idr":round(eq-initial,2),"total_pnl_pct":round((eq/initial-1)*100,3) if initial else 0,
      "closed_pnl_idr":round(sum(t["pnl_idr"] for t in w["trades"]),2),
      "closed_trades":closed,"win_rate_pct":round(wins/closed*100,2) if closed else 0,
      "open_positions":len(w["positions"]),"updated_at":now(),"usd_idr":round(rate,2)}
    w["equity_history"].append({"timestamp":now(),"equity_idr":summary["equity_idr"],
      "cash_idr":summary["cash_idr"],"total_pnl_idr":summary["total_pnl_idr"],"total_pnl_pct":summary["total_pnl_pct"]})
    w["equity_history"]=w["equity_history"][-1000:]; w["updated_at"]=now(); w["last_run"]=summary
    save(WALLET,w)
    save(SIGNALS,{"generated_at":now(),"currency":"IDR","usd_idr":round(rate,2),
      "assumptions":{"usdt_approx_usd":True,"cost_per_side_pct":COST*100,
      "stop_loss_pct":SL*100,"take_profit_pct":TP*100,"signal_score_is_probability":False},"signals":sigs})
    print("[DONE]",json.dumps(summary,ensure_ascii=False))

if __name__=="__main__": main()

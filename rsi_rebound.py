import streamlit as st
import pandas as pd
import numpy as np
import yfinance as yf
from concurrent.futures import ThreadPoolExecutor

TICKERS = ["MSFT","NVDA","AAPL","AVGO","GOOGL","AMZN","META","QCOM","BAC","BARC.L"]

def indicators(d):
    d=d.copy().dropna(subset=["Open","High","Low","Close"])
    c=d.Close
    delta=c.diff()
    def smooth(x):
        a=x.to_numpy(dtype=float)
        out=np.full(len(a),np.nan)
        if len(a)>2:
            out[2]=np.mean(a[1:3])
            for i in range(3,len(a)): out[i]=(out[i-1]+a[i])/2
        return pd.Series(out,index=x.index)
    u=smooth(delta.clip(lower=0)); v=smooth(-delta.clip(upper=0))
    d["RSI"]=100*u/(u+v)
    d.loc[(u==0)&(v==0),"RSI"]=50
    d["SMA200"]=c.rolling(200).mean()
    d["SMA5"]=c.rolling(5).mean()
    return d

def test(d, threshold, cost):
    trades=[]; i=199
    while i<len(d)-1:
        s=d.iloc[i]
        if s.RSI<threshold and s.Close>s.SMA200:
            entry=i+1; price=d.Open.iloc[entry]
            j=entry
            while j<len(d)-1 and not d.Close.iloc[j]>d.SMA5.iloc[j]: j+=1
            if j>=len(d)-1:
                # Open trade is not a completed result; report separately in UI.
                break
            end=j+1
            ret=100*(d.Open.iloc[end]/price-1)-cost
            row={"Signal":str(d.index[i].date()),"Entry":str(d.index[entry].date()),"Exit":str(d.index[end].date()),"Return %":ret,"Days":end-entry,"Worst excursion %":100*(d.Low.iloc[entry:end].min()/price-1)}
            for n in (5,10,20):
                window=d.High.iloc[entry:entry+n]
                for target in (2,3,5):
                    row[f"{target}% in {n}d"]=float(window.max()/price-1>=target/100) if len(window)==n else np.nan
            trades.append(row); i=end
        else: i+=1
    return pd.DataFrame(trades)

@st.cache_data(ttl=1800)
def load(t):
    try:
        h=yf.Ticker(t).history(period="10y",auto_adjust=True)
        if len(h)<200: return None,None
        # Conservative: exclude today's bar, which may still be forming.
        tz="Europe/London" if t.endswith(".L") else "America/New_York"
        today=pd.Timestamp.now(tz=tz).date()
        h=h[h.index.date<today]
        return indicators(h),None
    except Exception as e: return None,str(e)

@st.cache_data(ttl=60)
def intraday(t):
    try:
        obj=yf.Ticker(t)
        regular=obj.history(period="1mo",interval="60m",auto_adjust=True,prepost=False)
        quotes=obj.history(period="5d",interval="1m",auto_adjust=True,prepost=True)
        if quotes.empty: return None,None
        return regular,quotes.dropna(subset=["Close"])
    except Exception:
        return None,None

def live_status(rsi, price, average, threshold):
    if not all(np.isfinite(x) for x in (rsi,price,average)): return "GREY — unavailable"
    if price<=average: return "RED — below daily trend"
    if rsi<threshold: return "GREEN — provisional setup"
    if rsi<20: return "AMBER — approaching"
    return "RED — no setup"

def live_table(histories,threshold):
    with ThreadPoolExecutor(max_workers=5) as pool:
        feeds=list(pool.map(intraday,TICKERS))
    rows=[]
    now=pd.Timestamp.now(tz="UTC")
    for t,(d,_),(hourly,q) in zip(TICKERS,histories,feeds):
        row={"Share":t,"Live daily status":"GREY — unavailable","Hourly status":"GREY — unavailable"}
        if d is None or q is None or q.empty or len(d)<200:
            rows.append(row); continue
        stamp=q.index[-1]
        if stamp.tzinfo is None:
            rows.append(row); continue
        price=float(q.Close.iloc[-1])
        age=(now-stamp.tz_convert("UTC")).total_seconds()/60
        row.update({"Latest price":round(price,2),"Quote time (UK)":stamp.tz_convert("Europe/London").strftime("%Y-%m-%d %H:%M %Z"),"Quote age min":round(age,1)})
        tz="Europe/London" if t.endswith(".L") else "America/New_York"
        local=stamp.tz_convert(tz)
        day=local.date()
        # Never append an older quote or a second bar for the same date.
        base=d[d.index.date<day]
        if len(base)>=200 and day>=d.index[-1].date():
            bar=pd.DataFrame({k:[price] for k in ["Open","High","Low","Close"]},index=[pd.Timestamp(day,tz=tz)])
            combined=indicators(pd.concat([base,bar]))
            last=combined.iloc[-1]
            row["Live daily RSI"]=round(last.RSI,2)
            row["Live daily status"]=live_status(last.RSI,price,last.SMA200,threshold) if 0<=age<=25 else "GREY — stale quote"
            row["Session"]=("Extended hours" if not t.endswith(".L") and (local.hour*60+local.minute<570 or local.hour*60+local.minute>=960) else "Regular-hours estimate")
        if hourly is not None and len(hourly)>3 and hourly.index.tz is not None:
            # Exclude the still-forming hourly candle.
            complete=hourly[hourly.index.tz_convert("UTC")+pd.Timedelta(hours=1)<=now]
            if len(complete)>3:
                h=indicators(complete).iloc[-1]
                hs=complete.index[-1].tz_convert("UTC")+pd.Timedelta(hours=1)
                row["Hourly RSI"]=round(h.RSI,2)
                row["Hourly bar end (UK)"]=hs.tz_convert("Europe/London").strftime("%Y-%m-%d %H:%M")
                row["Hourly status"]=live_status(h.RSI,price,d.SMA200.iloc[-1],threshold) if 0<=age<=25 and (now-hs).total_seconds()<=7200 else "GREY — stale bar or quote"
        rows.append(row)
    return pd.DataFrame(rows)

def render_signal_table(frame, columns):
    # Native HTML, independent of Streamlit's dataframe styling support.
    from html import escape
    palette={"GREEN":("#166534","🟢"),"AMBER":("#92400e","🟠"),"RED":("#991b1b","🔴"),"GREY":("#475569","⚪")}
    headers="".join("<th style='padding:9px;text-align:left'>"+escape(str(c))+"</th>" for c in columns)
    body=[]
    for _,row in frame.iterrows():
        cells=[]
        for c in columns:
            v=row.get(c)
            label="—" if pd.isna(v) else str(v)
            key=label.split(" ")[0]
            if c in ("Setup","Live daily status","Hourly status"):
                bg,emoji=palette.get(key,palette["GREY"])
                label=emoji+" "+label
                style=f"background-color:{bg};color:#ffffff;font-weight:700;border:2px solid transparent;"
            else:
                style=""
            cells.append(f"<td style='padding:9px;{style}'>{escape(label)}</td>")
        body.append("<tr>"+"".join(cells)+"</tr>")
    st.markdown("<div style='overflow-x:auto'><table style='width:100%;border-collapse:separate;border-spacing:3px'><thead><tr>"+headers+"</tr></thead><tbody>"+"".join(body)+"</tbody></table></div>",unsafe_allow_html=True)

def render_rsi():
    st.header("RSI(2) rebound scanner")
    st.caption("Separate from rock-bottom strategy. Daily confirmed RSI(2), not RSI(14) or composite ConnorsRSI. Above 200-day average and RSI below 10 qualifies; below 5 is more extreme. Latest completed prior-date bar only.")
    threshold=st.radio("Entry threshold",[10,5,2],horizontal=True,key="rsi_threshold")
    cost=st.number_input("Assumed round-trip cost (%)",min_value=0.0,max_value=5.0,value=0.30,step=0.05,key="rsi_cost")
    st.markdown("[Published Connors RSI(2) rules — StockCharts](https://chartschool.stockcharts.com/table-of-contents/trading-strategies-and-models/trading-strategies/rsi-2)")
    st.caption("Execution variant: next-session open for both entry and exit, rather than assuming a fill at the signal close. No fixed profit target in the published baseline.")
    with st.spinner("Calculating ten-year stock histories"):
        with ThreadPoolExecutor(max_workers=5) as pool: results=list(pool.map(load,TICKERS))
    rows=[]; details={}
    for t,(d,error) in zip(TICKERS,results):
        if d is None or len(d)<200:
            rows.append({"Share":t,"Setup":"Data unavailable"}); continue
        s=d.iloc[-1]; prev=d.iloc[-2]
        age=(pd.Timestamp.now(tz="UTC").date()-d.index[-1].date()).days
        valid=pd.notna(s.RSI) and pd.notna(s.SMA200)
        active=valid and s.Close>s.SMA200 and s.RSI<threshold
        label="GREEN — Buying setup" if active else ("RED — Below long-term trend" if s.Close<=s.SMA200 else ("AMBER — Approaching setup" if s.RSI<20 else "RED — No setup"))
        if not valid or age>4: label="GREY — Stale or incomplete data"
        b=test(d,threshold,cost); details[t]=b
        row={"Share":t,"As of":str(d.index[-1].date()),"Adjusted close (GBp for BARC.L; USD otherwise)":round(s.Close,2),"RSI(2)":round(s.RSI,2),"200-day average":round(s.SMA200,2),"5-day average":round(s.SMA5,2),"Setup":label,"Trades":len(b)}
        if len(b):
            r=b["Return %"]; row.update({"Win %":round(100*(r>0).mean(),1),"Profit factor":round(r[r>0].sum()/(-r[r<0].sum()),2) if (r<0).any() else None,"Mean net %":round(r.mean(),2),"Worst trade %":round(r.min(),2),"Median days":float(b.Days.median()),"3% in 10d %":round(100*b["3% in 10d"].mean(),1)})
        rows.append(row)
    st.markdown("🟢 **Green:** qualifying setup · 🟠 **Amber:** approaching setup · 🔴 **Red:** no setup · ⚪ **Grey:** unavailable or stale data")
    st.caption(f"Selected entry threshold: RSI below {threshold} (score, not percentage). Amber means RSI below 20 but not below the selected threshold, and price above its 200-day average. Amber is a custom early warning, not a Connors rule.")
    def colour_status(value):
        palette={"GREEN":"background-color: #166534; color: #ffffff; font-weight: bold","AMBER":"background-color: #92400e; color: #ffffff; font-weight: bold","RED":"background-color: #991b1b; color: #ffffff; font-weight: bold"}
        return palette.get(str(value).split(" ")[0],"background-color: #475569; color: #ffffff")
    frame=pd.DataFrame(rows)
    frame["_order"]=frame["Setup"].str.split().str[0].map({"GREEN":0,"AMBER":1,"RED":2}).fillna(3)
    frame=frame.sort_values("_order").drop(columns="_order")
    for row in frame.to_dict("records"):
        if str(row["Setup"]).startswith("GREEN"):
            st.success(f'{row["Share"]} — Buying setup | RSI(2): {row["RSI(2)"]:.2f}' + (" — Extremely oversold" if row["RSI(2)"]<5 else ""))
    render_signal_table(frame,["Share","RSI(2)","Setup","As of","200-day average"])
    with st.expander("Full daily readings and backtest statistics"):
        st.dataframe(frame,hide_index=True,use_container_width=True)
    st.subheader("Live and hourly early warnings")
    st.caption("Yahoo Finance quotes, cached for 60 seconds; actual exchange delay may be longer. Click refresh to rerun. Extended-hours quotes are provisional, not confirmed daily signals. Hourly RSI uses completed regular-session bars and the daily trend filter; it is not a tested Connors entry rule. Quotes older than 25 minutes are grey.")
    st.button("Refresh RSI readings",key="rsi_refresh")
    live=live_table(results,threshold)
    render_signal_table(live,["Share","Live daily RSI","Live daily status","Hourly RSI","Hourly status","Quote time (UK)","Quote age min"])
    with st.expander("Full intraday readings"):
        st.dataframe(live,hide_index=True,use_container_width=True)
    st.caption("Backtest: confirmed close signal, next open entry; first close above five-day average, next open exit. Non-overlapping trades per share. Adjusted historical prices; cost assumption excludes FX movements and taxes. Target-hit statistics measure subsequent highs independently of the original exit; not realised returns. Incomplete final trades are excluded from completed-trade statistics. No stop-loss in baseline, so losses can be large. Current watchlist introduces selection bias.")
    if details:
        t=st.selectbox("Inspect historical trades",list(details),key="rsi_detail")
        b=details[t]
        if len(b):
            st.dataframe(b.tail(20).round(2),hide_index=True,use_container_width=True)
            st.dataframe(pd.DataFrame([{"Target":f"{p}%","5 days":100*b[f"{p}% in 5d"].mean(),"10 days":100*b[f"{p}% in 10d"].mean(),"20 days":100*b[f"{p}% in 20d"].mean()} for p in (2,3,5)]).round(1),hide_index=True)
        else: st.info("No completed trades.")
    st.caption("A qualifying technical setup is not a buy recommendation. Verify earnings, material news and actual executable price.")

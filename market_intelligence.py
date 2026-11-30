"""Descriptive market evidence, not a calibrated forecast."""
import streamlit as st
import pandas as pd
import yfinance as yf

@st.cache_data(ttl=900, show_spinner=False)
def history(symbol):
    try:
        return yf.Ticker(symbol).history(period="5y", auto_adjust=True).dropna(subset=["Close"])
    except Exception:
        return pd.DataFrame()

@st.cache_data(ttl=900, show_spinner=False)
def options(symbol):
    try:
        t = yf.Ticker(symbol)
        expiry = t.options[0]
        chain = t.option_chain(expiry)
        def ratio(col):
            c = chain.calls[col].sum(min_count=1)
            p = chain.puts[col].sum(min_count=1)
            return round(p/c, 2) if pd.notna(c) and pd.notna(p) and c > 0 else None
        return expiry, ratio("volume"), ratio("openInterest")
    except Exception:
        return None, None, None

def metrics(h):
    if len(h) < 51:
        return None
    c = h.Close
    v = h.Volume
    baseline = v.iloc[-21:-1].mean()
    return {"Date": str(h.index[-1].date()), "Daily %": round(100*(c.iloc[-1]/c.iloc[-2]-1),2),
            "5-session %": round(100*(c.iloc[-1]/c.iloc[-6]-1),2),
            "Volume / prior 20 sessions": round(v.iloc[-1]/baseline,2) if baseline > 0 else None,
            "Above 20-day average": bool(c.iloc[-1]>c.tail(20).mean()),
            "Above 50-day average": bool(c.iloc[-1]>c.tail(50).mean()),
            "Prior 20-day low": round(h.Low.iloc[-21:-1].min(),2),
            "Prior 20-day high": round(h.High.iloc[-21:-1].max(),2)}

def rebounds(h):
    c = h.Close
    rows = []
    # Non-overlapping 20-session windows after a daily decline of at least 5%.
    i = 1
    while i < len(c)-20:
        if c.iloc[i]/c.iloc[i-1]-1 <= -.05:
            future = c.iloc[i+1:i+21]/c.iloc[i]-1
            rows.append([float(future.max()),float(future.min())])
            i += 21
        else:
            i += 1
    if not rows:
        return None
    return {"Historical events":len(rows), **{f"Reached +{p}% within 20 sessions":round(100*sum(r[0]>=p/100 for r in rows)/len(rows),1) for p in (2,3,5)}, "Median worst close %":round(100*pd.Series([r[1] for r in rows]).median(),2)}

def render_intelligence():
    st.header("Share Sniper | Market intelligence")
    st.caption("Evidence first. Yahoo Finance data may be delayed; current daily volume can be incomplete. No automatic directional forecast.")
    universe = ["NVDA","AVGO","GOOGL","AMD","MU","ARM","QCOM","META","AMZN","TSLA","APP","IBM","INTC","PLTR","BAC","SOFI","BARC.L"]
    symbol = st.selectbox("Investigate share", universe, key="intelligence_symbol")
    h = history(symbol)
    m = metrics(h)
    if m:
        st.dataframe(pd.DataFrame([m]), hide_index=True)
        st.write("Price and trend evidence: daily and five-session returns, moving averages and recent range. Relative volume measures activity, not institutional buying.")
        result = rebounds(h)
        if result:
            st.subheader("Historical rebound outcomes")
            st.dataframe(pd.DataFrame([result]), hide_index=True)
            st.caption("Five years of adjusted daily closes; non-overlapping 5% daily drops with 20 subsequent sessions. Descriptive sample, not a prediction or executable return.")
        else:
            st.info("Insufficient qualifying historical events.")
    else:
        st.warning("Price history unavailable or insufficient.")
    st.subheader("Options positioning")
    expiry, volume, oi = options(symbol)
    if expiry:
        st.write({"Nearest expiry":expiry,"Put/call volume ratio":volume,"Put/call open interest ratio":oi})
        st.caption("Ratios do not distinguish purchases from sales or hedges; nearest expiry only.")
    else:
        st.info("Options data unavailable.")
    st.subheader("Market breadth and macro context")
    if st.checkbox("Load sector and macro evidence", key="intelligence_breadth"):
        rows = []
        for s in ["NVDA","AVGO","GOOGL","AMD","MU","ARM","QCOM","META","AMZN","INTC","QQQ","SOXX","^VIX","^TNX","DX-Y.NYB"]:
            x = metrics(history(s))
            if x:
                rows.append({"Symbol":s,**x})
        if rows:
            frame = pd.DataFrame(rows)
            st.dataframe(frame, hide_index=True)
            sector = frame[frame.Symbol.isin(["NVDA","AVGO","GOOGL","AMD","MU","ARM","QCOM","META","AMZN","INTC"])]
            if len(sector):
                st.write(f"AI/tech sample advancing: {(sector['Daily %']>0).sum()} of {len(sector)} available shares (10 intended). Check dates for alignment.")
    st.subheader("Institutional and short positioning")
    st.info("Verified fund flows, institutional transactions and short interest are not yet connected. Price volume and ETF price changes are not substitutes for fund flows.")
    st.markdown("[SEC institutional filings](https://www.sec.gov/edgar/search/) · [FINRA short interest](https://www.finra.org/finra-data/browse-catalog/equity-short-interest) · [Cboe options statistics](https://www.cboe.com/us/options/market_statistics/)")
    st.caption("Analyst revisions and prospective forecast accuracy tracking are not yet connected. Missing evidence is not a neutral or bullish signal.")

from pathlib import Path

core_path = Path("share_sniper_core.py")
source = core_path.read_text(encoding="utf-8")

patches = [
    ('CORE_WATCHLIST = ["TSLA","NVDA","META","AMZN","GOOGL","AVGO","BARC.L","QCOM","BA","SPCX","DKS"]',
     'CORE_WATCHLIST = ["TSLA","NVDA","META","AMZN","GOOGL","AVGO","BARC.L","QCOM","BA","SPCX","DKS","APP","BAC","IBM","INTC","MSFT","AAPL"]'),
    ('    "DKS":"DICK\'S Sporting Goods",\n',
     '    "DKS":"DICK\'S Sporting Goods",\n    "APP":"AppLovin Corporation",\n    "BAC":"Bank of America",\n    "IBM":"International Business Machines",\n    "INTC":"Intel Corporation",\n    "MSFT":"Microsoft",\n    "AAPL":"Apple",\n'),
    ('    "DKS":"Special-event rebound candidate after the Foot Locker-driven sell-off. Do not chase the bounce: only actionable at $125 or below, and check that the post-crash floor/fundamentals are holding before buying.",\n',
     '    "DKS":"Special-event rebound candidate after the Foot Locker-driven sell-off. Do not chase the bounce: only actionable at $125 or below, and check that the post-crash floor/fundamentals are holding before buying.",\n    "APP":"High-volatility AI advertising rebound candidate. Preferred Sniper zone $280-$290. Green means investigate/check fundamentals, not automatic buy: confirm no materially worse SEC/regulatory or data-practice developments, AXON economics breakdown, or significant growth/e-commerce deterioration. Initial rebound objective roughly $325-$350; do not chase above the target zone.",\n    "BAC":"Large-cap US bank rebound watchlist. Preferred buy investigation zone $46-$47; check credit quality, regulatory news, earnings and whether a recovery is developing. A price in the zone is not an automatic buy signal.",\n    "IBM":"Mega-cap enterprise technology rebound watchlist. User-selected preferred buy zone $210-$220; potential rebound exit $245-$255. Investigate any move below the October lows for fresh business or market risks before buying; green indicates a zone to investigate, not an automatic buy.",\n    "AAPL":"Core mega-cap rebound candidate. Use the automatic historical target zone; assess earnings, valuation, demand and news before acting.",\n    "MSFT":"Core mega-cap rebound candidate. Provisional snipe zone $470-$472 based on Dec 1 intraday low; reassess if broken. Initial recovery objective $485-$490; price alone is not a buy signal. Check RSI, trend and news.",\n    "INTC":"MONITOR ONLY — speculative semiconductor turnaround, not a core stable rebound candidate. User-selected watch/buy-investigation zone $40-$48, based on its late-2025 price base. Reassess cash flow, foundry execution, guidance, market valuation and reason for any further fall before buying; GREEN is not an automatic buy instruction.",\n'),
    ('    "DKS": (120.0, 125.0),\n',
     '    "DKS": (120.0, 125.0),\n    "APP": (280.0, 290.0),\n    "BAC": (46.0, 47.0),\n    "IBM": (210.0, 220.0),\n    "INTC": (40.0, 48.0),\n    "MSFT": (470.0, 472.0),\n'),
]

for old, new in patches:
    if source.count(old) != 1:
        raise RuntimeError(f"APP patch mismatch: expected exactly one occurrence of {old[:40]!r}")
    source = source.replace(old, new, 1)

# Reload catalyst module from disk on Streamlit reruns after deployment.
import importlib
import sys
importlib.invalidate_caches()
if "market_catalysts" in sys.modules:
    importlib.reload(sys.modules["market_catalysts"])

exec(compile(source, "share_sniper_core.py", "exec"), globals(), globals())

import rsi_rebound
importlib.reload(rsi_rebound)
rsi_rebound.render_rsi()

# Market context follows all stock scanners and analysis.
from market_intelligence import render_intelligence
render_intelligence()
from market_catalysts import render_catalysts
with st.expander("Upcoming market catalysts · next 30 days", expanded=True):
    render_catalysts()

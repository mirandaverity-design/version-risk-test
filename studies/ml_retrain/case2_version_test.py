"""
Case 2: version-change test on an in-house ML trading-signal model.
Applies the paper's Basel-style approval standard and a Version-at-Risk measure
to a routine annual retrain of an XGBoost trend classifier.
Data: daily OHLCV for the 30 Dow Jones constituents, 2009-12-31 to 2020-09-29.
Usage:
  python case2_version_test.py path/to/dow_ohlc.npy      (public dataset: github.com/kannansingaravelu/datasets)
  python case2_version_test.py yahoo                      (downloads the same tickers and dates with yfinance)
"""
import sys, json
from math import comb
import numpy as np, pandas as pd
from xgboost import XGBClassifier

DATA = sys.argv[1]
if DATA == "yahoo":
    import yfinance as yf
    TICKERS = ["AAPL","AMGN","AXP","BA","CAT","CRM","CSCO","CVX","DIS","GS","HD","HON","IBM","INTC","JNJ",
               "JPM","KO","MCD","MMM","MRK","MSFT","NKE","PG","TRV","UNH","V","VZ","WBA","WMT"]
    ohlc = {}
    for t in TICKERS:
        d = yf.download(t, start="2009-12-31", end="2020-09-30", auto_adjust=True, progress=False)
        if hasattr(d.columns, "levels"):
            d.columns = d.columns.get_level_values(0)
        ohlc[t] = d[["Open", "High", "Low", "Close", "Volume"]]
else:
    ohlc = np.load(DATA, allow_pickle=True).item()

def features(d):
    f = pd.DataFrame(index=d.index)
    r = d.Close.pct_change()
    f["ret1"] = r
    for w in (5, 10, 21):
        f[f"ret{w}"] = d.Close.pct_change(w)
        f[f"vol{w}"] = r.rolling(w).std()
        f[f"vchg{w}"] = d.Volume.pct_change(w)
    f["oc"] = (d.Close - d.Open) / d.Open
    f["hl"] = (d.High - d.Low) / d.Close
    f["gap"] = d.Open / d.Close.shift(1) - 1
    f["fwd"] = r.shift(-1)                      # next-day return (label source, never a feature)
    return f

frames = []
for s, d in ohlc.items():
    if s == "DOW":                              # listed only from 2019; excluded
        continue
    f = features(pd.DataFrame(d)); f["sym"] = s
    frames.append(f)
df = pd.concat(frames).replace([np.inf, -np.inf], np.nan).dropna()
df["y"] = (df.fwd > 0).astype(int)
X_cols = [c for c in df.columns if c not in ("fwd", "sym", "y")]

TEST_START = "2019-07-01"
test = df[df.index >= TEST_START]
def train_set(end): return df[df.index <= end]

def action(p, lo=0.47, hi=0.53):
    return np.where(p >= hi, "LONG", np.where(p <= lo, "SHORT", "FLAT"))
LADDER = ["SHORT", "FLAT", "LONG"]

def fit_predict(end, seed):
    tr = train_set(end)
    m = XGBClassifier(n_estimators=300, max_depth=3, learning_rate=0.05, subsample=0.8,
                      colsample_bytree=0.8, random_state=seed, n_jobs=2, verbosity=0)
    m.fit(tr[X_cols], tr.y)
    return m.predict_proba(test[X_cols])[:, 1]

K = 3
seeds = [11, 22, 33]
base = np.column_stack([action(fit_predict("2017-12-31", s)) for s in seeds])   # version v
cand = np.column_stack([action(fit_predict("2018-12-31", s)) for s in seeds])   # version v' (annual retrain)

def modal(row):
    vals, cnt = np.unique(row, return_counts=True)
    best = vals[cnt == cnt.max()]
    # tie -> most cautious (FLAT, then SHORT)
    for pref in ("FLAT", "SHORT", "LONG"):
        if pref in best: return pref
base_modal = np.array([modal(r) for r in base])
cand_modal = np.array([modal(r) for r in cand])

from scipy.stats import binom
def cdf(x, n, p): return float(binom.cdf(x, n, p))
def zone(x, n, p):
    c = cdf(x, n, p); return ("GREEN" if c < 0.95 else "YELLOW" if c < 0.9999 else "RED"), c

def approval(idx):
    b, c, bm = base[idx], cand[idx], base_modal[idx]
    p0_raw = (b != bm[:, None]).mean()
    p0 = max(p0_raw, 0.01)
    X = int((c != bm[:, None]).sum()); N = c.size
    z, cum = zone(X, N, p0)
    multi = int(np.sum(np.abs(np.vectorize(LADDER.index)(cand_modal[idx]) - np.vectorize(LADDER.index)(bm)) >= 2))
    if multi >= 1: z = "RED"
    return dict(inputs=int(len(idx)), N=N, p0_raw=round(float(p0_raw), 4), p0_used=round(float(p0), 4),
                X=X, disagreement_rate=round(X / N, 4), cum_prob=round(float(cum), 6),
                multi_step_flips=multi, modal_flips=int((cand_modal[idx] != bm).sum()), zone=z)

rng = np.random.default_rng(2026)
n_all = len(test)
small = np.sort(rng.choice(n_all, 50, replace=False))           # a small institution's 50-input test
medium = np.sort(rng.choice(n_all, 300, replace=False))
results = {"sample_50_inputs": approval(small), "sample_300_inputs": approval(medium),
           "full_test_set": approval(np.arange(n_all))}

# Version-at-Risk: $1M notional per stock position; P&L = position x next-day return
pos = {"LONG": 1.0, "FLAT": 0.0, "SHORT": -1.0}
pb = np.vectorize(pos.get)(base_modal); pc = np.vectorize(pos.get)(cand_modal)
t = test.assign(pnl_diff=(pc - pb) * test.fwd.values * 1_000_000,
                pnl_base=pb * test.fwd.values * 1_000_000, pnl_cand=pc * test.fwd.values * 1_000_000)
daily = t.groupby(t.index)[["pnl_diff", "pnl_base", "pnl_cand"]].sum()
roll20 = daily.pnl_diff.rolling(20).sum().dropna()
boot = []
days = daily.pnl_diff.values
for _ in range(20000):
    boot.append(abs(rng.choice(days, 20, replace=True).sum()))
var = dict(book_notional_usd=29_000_000, test_days=int(len(daily)),
           share_of_stock_days_with_position_change=round(float((pb != pc).mean()), 4),
           cum_pnl_baseline_usd=round(float(daily.pnl_base.sum())), cum_pnl_candidate_usd=round(float(daily.pnl_cand.sum())),
           cum_pnl_difference_usd=round(float(daily.pnl_diff.sum())),
           version_at_risk_20d_99_bootstrap_usd=round(float(np.quantile(boot, 0.99))),
           version_at_risk_20d_95_bootstrap_usd=round(float(np.quantile(boot, 0.95))),
           max_abs_rolling_20d_difference_usd=round(float(roll20.abs().max())),
           max_abs_rolling_20d_date=str(roll20.abs().idxmax().date()))
out = dict(design=dict(model="XGBoost trend classifier, 3-action ladder SHORT/FLAT/LONG (p<=0.47 / between / p>=0.53)",
                       baseline="trained 2010-2017, seeds 11/22/33", candidate="retrained 2010-2018 (routine annual retrain), same seeds and hyperparameters",
                       test_period=f"{TEST_START} to {str(test.index.max().date())}", stocks=29,
                       test_inputs=n_all), approval=results, version_at_risk=var)
print(json.dumps(out, indent=1))
json.dump(out, open("case2_results.json", "w"), indent=1)

# Stress vs calm: does version disagreement and P&L divergence rise in stress?
t["dis"] = (pb != pc).astype(float)
stress = (t.index >= "2020-02-20") & (t.index <= "2020-05-29")
calm = ~stress
sub = {}
for name, m in (("calm", calm), ("stress_2020-02-20_to_2020-05-29", stress)):
    dd = t[m].groupby(t[m].index).pnl_diff.sum()
    sub[name] = dict(days=int(dd.size), position_change_rate=round(float(t[m].dis.mean()), 4),
                     mean_abs_daily_pnl_diff_usd=round(float(dd.abs().mean())),
                     p99_abs_daily_pnl_diff_usd=round(float(dd.abs().quantile(0.99))))
print(json.dumps(sub, indent=1))
out["stress_split"] = sub
json.dump(out, open("case2_results.json", "w"), indent=1)

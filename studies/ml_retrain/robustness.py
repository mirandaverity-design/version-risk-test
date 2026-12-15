import sys, json
import numpy as np, pandas as pd
from scipy.stats import binom
from xgboost import XGBClassifier
from math import comb
ohlc = np.load(sys.argv[1], allow_pickle=True).item()
def features(d):
    f = pd.DataFrame(index=d.index); r = d.Close.pct_change(); f["ret1"] = r
    for w in (5,10,21):
        f[f"ret{w}"]=d.Close.pct_change(w); f[f"vol{w}"]=r.rolling(w).std(); f[f"vchg{w}"]=d.Volume.pct_change(w)
    f["oc"]=(d.Close-d.Open)/d.Open; f["hl"]=(d.High-d.Low)/d.Close; f["gap"]=d.Open/d.Close.shift(1)-1
    f["fwd"]=r.shift(-1); return f
fr=[]
for s,d in ohlc.items():
    if s=="DOW": continue
    f=features(pd.DataFrame(d)); f["sym"]=s; fr.append(f)
df=pd.concat(fr).replace([np.inf,-np.inf],np.nan).dropna(); df["y"]=(df.fwd>0).astype(int)
Xc=[c for c in df.columns if c not in("fwd","sym","y")]
act=lambda p: np.where(p>=0.53,2,np.where(p<=0.47,0,1))   # 0 SHORT 1 FLAT 2 LONG
def fit(end,test,seed):
    tr=df[df.index<=end]
    m=XGBClassifier(n_estimators=300,max_depth=3,learning_rate=0.05,subsample=0.8,colsample_bytree=0.8,random_state=seed,n_jobs=2,verbosity=0)
    m.fit(tr[Xc],tr.y); return act(m.predict_proba(test[Xc])[:,1])
def modal(M):
    out=[]
    for r in M:
        v,c=np.unique(r,return_counts=True); best=v[c==c.max()]
        out.append(1 if 1 in best else (0 if 0 in best else 2))
    return np.array(out)
def zone(X,N,p):
    c=binom.cdf(X,N,p); return "GREEN" if c<0.95 else "YELLOW" if c<0.9999 else "RED"
rng=np.random.default_rng(7); rows=[]
for Y in range(2014,2020):
    test=df[(df.index>f"{Y+1}-01-01")&(df.index<=f"{Y+1}-12-31")]
    seeds=[11,22,33]
    B=np.column_stack([fit(f"{Y-1}-12-31",test,s) for s in seeds]); C=np.column_stack([fit(f"{Y}-12-31",test,s) for s in seeds])
    bm=modal(B); cm=modal(C)
    p0=max((B!=bm[:,None]).mean(),0.01); X=int((C!=bm[:,None]).sum()); N=C.size
    multi=int((np.abs(cm-bm)>=2).sum())
    z=zone(X,N,p0); z = "RED" if multi>=1 else z
    # input-level conservative test: modal flips vs baseline modal instability proxy
    pin=max(((B!=bm[:,None]).any(axis=1)).mean()/2,0.01)  # conservative per-input noise proxy
    flips=int((cm!=bm).sum()); zin=zone(flips,len(bm),pin)
    # empirical power of 50-input test (binomial zone only, without override)
    det=0; red=0
    for _ in range(300):
        idx=rng.choice(len(bm),50,replace=False)
        pp=max((B[idx]!=bm[idx,None]).mean(),0.01); xx=int((C[idx]!=bm[idx,None]).sum())
        zz=zone(xx,150,pp); det+=zz!="GREEN"; red+=zz=="RED"
    pos={0:-1,1:0,2:1}; pb=np.vectorize(pos.get)(bm); pc=np.vectorize(pos.get)(cm)
    dd=pd.Series((pc-pb)*test.fwd.values*1e6,index=test.index).groupby(level=0).sum().values
    boot=[abs(rng.choice(dd,20).sum()) for _ in range(10000)]
    rows.append(dict(change=f"retrain {Y}: train to {Y-1} -> to {Y}",test_year=Y+1,inputs=len(bm),p0=round(float(p0),4),
        disagreement=round(X/N,4),zone=z,two_step_flips=multi,input_level_flip_share=round(flips/len(bm),4),input_level_zone=zin,
        power50_at_least_yellow=round(det/300,3),power50_red=round(red/300,3),
        VaR99_20d_usd=round(float(np.quantile(boot,0.99)))))
    print(rows[-1],flush=True)
json.dump(rows,open('robustness_results.json','w'),indent=1)

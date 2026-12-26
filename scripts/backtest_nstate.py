"""メルマガ第1回（月足の3つの状態）の検証（手動のみ）。out/book/backtest_nstate.json
状態は前の月末までの月足だけで決める：上昇／上昇終了（下落だがN波動は未完成）／下落N（下落のN波動）"""
import json, numpy as np, pandas as pd
from book_core import clean, indicators
from backtest_mstate import mstate_series
from backtest_monthly_core import prev_state
import backtest_book as bb
NM = {'上昇': '上昇', '下落だけ': '上昇終了', '下落N': '下落N'}
def perf(r):
    e = (1 + r).cumprod(); y = (r.index[-1] - r.index[0]).days / 365.25
    return {'年率%': round((e.iloc[-1] ** (1 / y) - 1) * 100, 1), '最大の落ち込み%': round((e / e.cummax() - 1).min() * 100, 1)}
ix = pd.read_csv('../prices/ix.csv.gz', parse_dates=['date']); out = {}; W = {}
for t, d in ix.groupby('ticker'):
    df = clean(d); st, _, _ = mstate_series(df); s = prev_state(st, df.index).map(NM); W[t] = s
    r = df.close.pct_change().fillna(0); ms = pd.Series(st).map(NM); o = {'月数': len(ms), '下落N月': int((ms == '下落N').sum()), '下落N%': round((ms == '下落N').mean() * 100, 1)}
    for k in ('上昇', '上昇終了', '下落N'):
        z = r[s == k]; o[k] = {'日数': len(z), '1日の値動き%': round(z.abs().median() * 100, 2), '2%以上下げ%': round((z <= -.02).mean() * 100, 1), '2%以上上げ%': round((z >= .02).mean() * 100, 1), '1日平均の年換算%': round(z.mean() * 252 * 100, 1)}
    mr = df.close.resample('ME').last().pct_change(); p = ms.shift(1).reindex(mr.index); o['下落N中に下げた月%'] = round((mr[p == '下落N'] < 0).mean() * 100, 1)
    # 下落のN波動ごとの、そこからの下げ
    dep = []; g = (s != s.shift()).cumsum()
    for _, q in s.groupby(g):
        if q.iloc[0] == '下落N' and q.index[-1] != s.index[-1]: dep.append(df.low[q.index].min() / df.open[q.index[0]] - 1)
    o['回数'] = len(dep); o['2割以上'] = sum(x <= -.2 for x in dep); o['1〜2割'] = sum(-.2 < x <= -.1 for x in dep); o['1割未満'] = sum(x > -.1 for x in dep)
    v = s.notna(); a200 = (df.close > df.close.rolling(200).mean()).shift(1).fillna(False).astype(bool)
    for lab, w in (('ずっと持つ', 1.), ('下落Nの間だけ現金', (s != '下落N').astype(float)), ('下落Nの間だけ6割', (s != '下落N') * .4 + .6), ('下落Nと上昇終了は現金', (s == '上昇').astype(float)), ('200日線の上だけ', a200.astype(float)), ('200日線の上だけ・下落Nは6割', a200 * ((s != '下落N') * .4 + .6))):
        w = pd.Series(w, index=df.index); x = r * w - w.diff().abs().fillna(0) * .001
        o[lab] = perf(x[v]) | {'2010年以降': perf(x[v]['2010':])}
    o['今'] = NM.get(list(st.values())[-1]); o['前月末'] = s.iloc[-1]; out[t] = o; print(t, json.dumps(o, ensure_ascii=False, default=float))
for key in ('nk', 'sp'):
    X = {t: indicators(d) for t, d in bb.load(key).items() if len(d) > 600}; tk = {'nk': '^N225', 'sp': '^GSPC'}[key]
    ic = clean(ix[ix.ticker == tk])['close']; ok = ic > ic.rolling(200).mean(); R = []
    for t, x in X.items():
        c, o, d = x['close'].values, x['open'].values, x.index; k = W[tk].reindex(d).ffill().values
        sig = np.flatnonzero((x['close'] > x['hh60']).values & x['align'].values & ok.reindex(d).ffill().fillna(False).astype(bool).values)
        nx = bb.next_true(np.r_[False, (c < x['ma200'].values)[:-1]]); free = -1
        for i in sig:
            b = i + 1
            if b >= len(x) or b <= free or d[b] < pd.Timestamp(bb.BEGIN): continue
            j = nx[b + 1] if b + 1 < len(x) else -1; j2, p = (j, o[j]) if j >= 0 else (len(x) - 1, c[-1]); free = j2
            R.append((d[b], p / o[b] - 1 - bb.COST, k[b], x['low'].values[b:j2 + 1].min() / o[b] - 1))
    a = pd.DataFrame(R, columns=['d', 'r', 's', 'mae'])
    f = lambda z: {'回数': len(z)} if len(z) < 30 else {'回数': len(z), '勝率': round((z.r > 0).mean() * 100, 1), '平均': round(z.r.mean() * 100, 2), 'PF': round(z.r[z.r > 0].sum() / -z.r[z.r <= 0].sum(), 2), '途中の含み損の中央値': round(z.mae.median() * 100, 1), '年の数': int(z.d.dt.to_period('M').nunique())}
    out[key] = {lab: {k: f(z[z.s == k]) for k in ('上昇', '上昇終了', '下落N')} for lab, z in (('2016〜2021', a[a.d < bb.SPLIT]), ('2022〜2026', a[a.d >= bb.SPLIT]))}; print(key, json.dumps(out[key], ensure_ascii=False, default=float))
json.dump(out, open('../out/book/backtest_nstate.json', 'w'), ensure_ascii=False, default=float)

"""メルマガ（2026-12-21「売りの実戦講座 第2回」）の検証（手動のみ）。out/book/backtest_monthly.json
①今の買いルールの成績を、買った時の月足の状態（前の月末時点）で分ける ②指数の週足・日足の下落転換で売った損益を月足の状態で分ける"""
import json, numpy as np, pandas as pd
from book_core import clean, indicators
from nwave_core import trend, bars
from backtest_mstate import mstate_series
import backtest_book as bb
from backtest_sector_stat import stat

def prev_state(st, days):
    s = pd.Series(st); s.index = pd.PeriodIndex(s.index, freq='M') + 1          # 前の月末の状態を、その月に使う
    s = s.reindex(pd.period_range(s.index.min(), pd.Period(days[-1], 'M'))).ffill()
    return pd.Series(s.reindex(days.to_period('M')).values, index=days)

ix = pd.read_csv('../prices/ix.csv.gz', parse_dates=['date']); out = {}; IS = {}; sells = []
for t, d in ix.groupby('ticker'):
    df = clean(d); st, _, _ = mstate_series(df); IS[t] = prev_state(st, df.index)
    for nm, rule in (('週足', 'W-FRI'), ('日足', None)):
        b = bars(df, rule); ev = trend(b)['events']
        for a, z in zip(ev, ev[1:]):
            if a['to'] != '下落' or z['i'] == a['i']: continue
            p = min(a['line'], b.open.iloc[a['i']]); q = max(z['line'], b.open.iloc[z['i']]); day = b.index[a['i']]
            k = IS[t].loc[:day]; m = k.iloc[-1] if len(k) else None
            if isinstance(m, str): sells.append({'t': t, 'tf': nm, 'd': day, 'r': 1 - q / p - 0.001, 'm': 0., 'st': m})
S = pd.DataFrame(sells); S = S[S.t != '^RUT']
big = ((S.d >= '2000') & (S.d < '2004')) | ((S.d >= '2007') & (S.d < '2010'))
o2 = {}
for nm, z in S.groupby('tf'):
    for lab, f in (('月足が下落のN波動', z.st == '下落N'), ('月足が下落だけ', z.st == '下落だけ'), ('月足が上昇', z.st == '上昇')):
        o2[f'{nm}・{lab}'] = stat(z[f]); 
        if lab == '月足が下落のN波動': o2[f'{nm}・{lab}・2大暴落の時期'] = stat(z[f & big]); o2[f'{nm}・{lab}・それ以外'] = stat(z[f & ~big]); o2[f'{nm}・{lab}・2010年以降'] = stat(z[f & (z.d >= '2010')])
out['売り'] = o2; print(json.dumps(o2, ensure_ascii=False, indent=0))
for key in ('nk', 'sp'):
    X = {t: indicators(d) for t, d in bb.load(key).items() if len(d) > 600}
    C = pd.DataFrame({t: x['close'] for t, x in X.items()}).sort_index(); C = C[C.notna().mean(axis=1) >= .4]
    ew = (1 + C.pct_change(fill_method=None).clip(-.5, 1).mean(axis=1).fillna(0)).cumprod()
    tk = {'nk': '^N225', 'sp': '^GSPC'}[key]; ic = clean(ix[ix.ticker == tk])['close']; ok = (ic > ic.rolling(200).mean()).reindex(C.index).ffill().fillna(False).astype(bool)
    R = []
    for t, x in X.items():
        c, o, d = x['close'].values, x['open'].values, x.index
        own = prev_state(mstate_series(x[['open', 'high', 'low', 'close']])[0], d).values; im = IS[tk].reindex(d).ffill().values
        sig = np.flatnonzero((x['close'] > x['hh60']).values & x['align'].values & ok.reindex(d).fillna(False).astype(bool).values)
        nx = bb.next_true(np.r_[False, (c < x['ma200'].values)[:-1]]); e = ew.reindex(d).ffill().values; free = -1
        for i in sig:
            b = i + 1
            if b >= len(x) or b <= free or d[b] < pd.Timestamp(bb.BEGIN): continue
            j = nx[b + 1] if b + 1 <= len(x) - 1 else -1
            j2, p = (j, o[j]) if j >= 0 else (len(x) - 1, c[-1]); free = j2
            R.append({'d': d[b], 'r': p / o[b] - 1 - bb.COST, 'm': e[j2] / e[i] - 1, '指数': im[b], '銘柄': own[b]})
    a = pd.DataFrame(R); r = {}
    for lab, z in (('2016〜2021', a[a.d < bb.SPLIT]), ('2022〜2026', a[a.d >= bb.SPLIT])):
        r[lab] = {'全部': stat(z)} | {f'{w}の月足が{n}': stat(z[z[w].isin(v)]) for w in ('指数', '銘柄') for n, v in (('上昇', ['上昇']), ('下落', ['下落N', '下落だけ']))}
    out[key] = r; print(key, json.dumps(r, ensure_ascii=False, indent=0))
out['今'] = {t: s.iloc[-1] for t, s in IS.items()}; print(out['今'])
json.dump(out, open('../out/book/backtest_monthly.json', 'w'), ensure_ascii=False)

"""堀江氏のローソク足検証講座 第1回：15種類の形の検証（手動のみ）。out/book/backtest_candle.json
・形の決め方は、メルマガの図と説明に合わせた（書かれていない細かい値は一般的な値）。
・個別株：形が出た翌日の始値で買い、5・20営業日目の終値まで。同じ日の全銘柄の平均との差（超過）を出す。
・指数：メルマガと同じく、形が出た日の終値から。日付ごとに平均してから、偶然かどうか（t値、2以上が目安）を見る。"""
import json, numpy as np, pandas as pd
from book_core import clean, indicators
import backtest_book as bb
from backtest_sector_stat import stat

def patterns(x):
    o, h, l, c = (x[k] for k in ('open', 'high', 'low', 'close')); R = (h - l).replace(0, np.nan); B = (c - o).abs(); up, dn = c > o, c < o
    us, ls = h - np.maximum(o, c), np.minimum(o, c) - l; av = B.shift(1).rolling(20).mean(); big = B >= 1.5 * av; small = B <= .5 * av
    p = lambda s, k=1: s.shift(k); b1 = lambda s, k=1: s.shift(k, fill_value=False)
    dn10, up10 = c.shift(1) < c.shift(11), c.shift(1) > c.shift(11)      # 直前10日の向き
    P = {}
    P['ハンマー'] = (B <= .3 * R) & (ls >= 2 * B) & (us <= .1 * R) & dn10
    P['包み足（強気）'] = b1(dn) & up & (o <= p(c)) & (c >= p(o))
    P['はらみ線（強気）'] = b1(dn & big) & up & (o >= p(c)) & (c <= p(o)) & (B <= .5 * p(B))
    P['三川明けの明星'] = b1(dn & big, 2) & b1(small) & up & big & (c > (p(o, 2) + p(c, 2)) / 2) & (np.maximum(p(o), p(c)) <= (p(o, 2) + p(c, 2)) / 2)
    P['赤三兵'] = up & b1(up) & b1(up, 2) & (c > p(c)) & (p(c) > p(c, 2)) & (o.between(p(o), p(c))) & (p(o) >= p(o, 2)) & (p(o) <= p(c, 2)) & (B >= .7 * av)
    gd, gu = h < p(l), l > p(h)
    P['三空叩き込み'] = (gd.rolling(8).sum() >= 3) & gd & (c < c.shift(8)) & (gu.rolling(8).sum() == 0)
    P['トンカチ・流れ星'] = (B <= .3 * R) & (us >= 2 * B) & (ls <= .1 * R) & up10
    P['包み足（弱気）'] = b1(up) & dn & (o >= p(c)) & (c <= p(o))
    P['はらみ線（弱気）'] = b1(up & big) & dn & (o <= p(c)) & (c >= p(o)) & (B <= .5 * p(B))
    P['三川宵の明星'] = b1(up & big, 2) & b1(small) & dn & big & (c < (p(o, 2) + p(c, 2)) / 2) & (np.minimum(p(o), p(c)) >= (p(o, 2) + p(c, 2)) / 2)
    P['黒三兵・三羽烏'] = dn & b1(dn) & b1(dn, 2) & (c < p(c)) & (p(c) < p(c, 2)) & (o.between(p(c), p(o))) & (p(o) <= p(o, 2)) & (p(o) >= p(c, 2)) & (B >= .7 * av)
    P['三空踏み上げ'] = (gu.rolling(8).sum() >= 3) & gu & (c > c.shift(8)) & (gd.rolling(8).sum() == 0)
    P['大陽線'] = up & (B >= 2 * av) & (B >= .7 * R); P['大陰線'] = dn & (B >= 2 * av) & (B >= .7 * R)
    P['十字線'] = B <= .05 * R; P['コマ'] = (B > .05 * R) & (B <= .3 * R) & (us > B) & (ls > B)
    return pd.DataFrame(P).fillna(False).astype(bool)

def tval(z):
    d = z.groupby('d').e.mean(); w = d.resample('MS').mean().dropna()                   # 月ごとにまとめて重なりを減らす
    return round(float(w.mean() / (w.std() / np.sqrt(len(w)))), 1) if len(w) > 12 else None

out = {}; ix = pd.read_csv('../prices/ix.csv.gz', parse_dates=['date'])
for t, n in (('^N225', '日経平均'), ('^GSPC', 'S&P500')):
    x = indicators(clean(ix[ix.ticker == t])); x = x[x.index >= '1980']; P = patterns(x); c = x['close']; g = c / x['ma200'] - 1; r = {'本数': len(x), '始まり': str(x.index[0].date())}
    for k in ('ハンマー', '包み足（強気）', '三川明けの明星'):
        for lab, m in (('全部', g.notna()), ('上昇トレンド', g >= .02), ('下降トレンド', g <= -.02)):
            f = (c.shift(-20) / c - 1); s = f[P[k] & m].dropna(); r[f'{k} {lab}'] = {'回数': len(s), '20日後の勝率': round((s > 0).mean() * 100, 1), '平均': round(s.mean() * 100, 2), '超過': round((s.mean() - f.mean()) * 100, 2)}
    out[n] = r
print(json.dumps(out, ensure_ascii=False, indent=0))
for key in ('nk', 'sp'):
    X = {t: indicators(d) for t, d in bb.load(key).items() if len(d) > 300}; PT = {t: patterns(x) for t, x in X.items()}
    F = {}
    for h in (5, 20):
        r = pd.DataFrame({t: x['close'].shift(-h) / x['open'].shift(-1) - 1 for t, x in X.items()}).sort_index(); r = r[r.notna().mean(axis=1) >= .4].clip(-.8, 2); F[h] = (r, r.sub(r.mean(axis=1), axis=0))
    G = pd.DataFrame({t: x['close'] / x['ma200'] - 1 for t, x in X.items()}); res = {}
    for k in next(iter(PT.values())).columns:
        M = pd.DataFrame({t: p[k] for t, p in PT.items()}).reindex(F[20][0].index).fillna(False).astype(bool); q = {}
        for lab, m in (('全部', G.notna()), ('上昇トレンド', G >= .02), ('下降トレンド', G <= -.02)):
            for h in (5, 20):
                W = (M & m.reindex(M.index).fillna(False).astype(bool)); r, e = F[h]; s = pd.DataFrame({'r': r.reindex(M.index).where(W).stack(), 'e': e.reindex(M.index).where(W).stack()}).dropna(); s['d'] = s.index.get_level_values(0)
                for pl, z in (('2016〜2021', s[(s.d >= bb.BEGIN) & (s.d < bb.SPLIT)]), ('2022〜2026', s[s.d >= bb.SPLIT])):
                    if len(z) >= 30: q[f'{lab} {h}日 {pl}'] = [len(z), round((z.r > 0).mean() * 100, 1), round((z.e > 0).mean() * 100, 1), round(z.e.mean() * 100, 2), tval(z)]
        res[k] = q
    # 今の買いのルールに、合図の日の形を足す
    ic = ix[ix.ticker == {'nk': '^N225', 'sp': '^GSPC'}[key]].set_index('date')['close']; C = F[20][0].index; ok = ic > ic.rolling(200).mean(); R = []
    cl = pd.DataFrame({t: x['close'] for t, x in X.items()}).reindex(C.union(ok.index[-25:])).sort_index(); ew = (1 + cl.pct_change(fill_method=None).clip(-.5, 1).mean(axis=1).fillna(0)).cumprod()
    for t, x in X.items():
        c, o, d = x['close'].values, x['open'].values, x.index; e = ew.reindex(d).ffill().bfill().values; P = PT[t].values; free = -1
        sig = np.flatnonzero((x['close'] > x['hh60']).values & x['align'].values & ok.reindex(d).ffill().fillna(False).astype(bool).values); nx = bb.next_true(np.r_[False, (c < x['ma200'].values)[:-1]])
        for i in sig:
            b = i + 1
            if b >= len(x) or b <= free or d[b] < pd.Timestamp(bb.BEGIN): continue
            j = nx[b + 1] if b + 1 <= len(x) - 1 else -1; j2, p = (j, o[j]) if j >= 0 else (len(x) - 1, c[-1]); free = j2
            R.append({'d': d[b], 'r': p / o[b] - 1 - bb.COST, 'm': e[j2] / e[i] - 1} | dict(zip(PT[t].columns, P[i])) | {'陽線': c[i] > o[i]})
    a = pd.DataFrame(R)
    res['買いの合図の日の形'] = {pl: {'今のルール': stat(z)} | {k: stat(z[z[k]]) for k in [*PT[t].columns, '陽線'] if z[k].sum() >= 30} for pl, z in (('2016〜2021', a[a.d < bb.SPLIT]), ('2022〜2026', a[a.d >= bb.SPLIT]))}
    out[key] = res; print(key, json.dumps(res, ensure_ascii=False)[:9000])
json.dump(out, open('../out/book/backtest_candle.json', 'w'), ensure_ascii=False, default=float)

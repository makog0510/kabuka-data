"""週間セクター分析レポートの考え方を、採用中のルールに足すと成績が良くなるかの検証（手動のみ）。out/book/backtest_sector.json"""
import io, json, numpy as np, pandas as pd, requests
from book_core import clean, indicators
import backtest_book as bb

def jp_sector():
    """東証が公開している上場銘柄一覧の17業種区分"""
    r = requests.get('https://www.jpx.co.jp/markets/statistics-equities/misc/tvdivq0000001vg2-att/data_j.xlsx', timeout=60)
    print('JPX', r.status_code, len(r.content))
    t = pd.read_excel(io.BytesIO(r.content), dtype=str); print(list(t.columns))
    return {str(c).strip()[:4] + '.T': v for c, v in zip(t['コード'], t['17業種区分']) if v and v != '-'}

def stat(z):
    if len(z) < 30: return {'回数': len(z)}
    g, q = z.r[z.r > 0].sum(), -z.r[z.r <= 0].sum()
    return {'回数': len(z), '勝率': round((z.r > 0).mean() * 100, 1), '平均': round(z.r.mean() * 100, 2), 'PF': round(g / q, 2), '超過': round((z.r - z.m).mean() * 100, 2)}

mem = json.load(open('../out/members.json')); out = {}; J = jp_sector()
for key in ('nk', 'sp'):
    sec = {m['yf']: J.get(m['yf']) for m in mem['nk']} if key == 'nk' else {m['yf']: m.get('sector') for m in mem['sp']}
    print(key, '業種', pd.Series(sec).value_counts().to_dict())
    X = {t: indicators(d) for t, d in bb.load(key).items() if len(d) > 300}
    C = pd.DataFrame({t: x['close'] for t, x in X.items()}).sort_index(); C = C[C.notna().mean(axis=1) >= .4]
    H = pd.DataFrame({t: (x['close'] > x['hh250']) for t, x in X.items()}).reindex(C.index).fillna(False).astype(float)
    ret = C.pct_change(fill_method=None).clip(-.5, 1); ew = (1 + ret.mean(axis=1).fillna(0)).cumprod()
    s = pd.Series({t: sec.get(t) for t in C}).dropna(); s = s[s.map(s.value_counts()) >= 3]
    G = lambda D: D[s.index].T.groupby(s).mean().T
    nh5 = G(H).rolling(5).sum()                      # 業種の中で新高値を付けた割合（1週間）
    si = (1 + G(ret).fillna(0)).cumprod()
    rk = lambda D: D.rank(axis=1, pct=True, ascending=True)
    F = {'新高値の割合が上位3分の1の業種': rk(nh5) > 2 / 3, '新高値がゼロの業種': nh5 == 0,
         '業種の1週間の上昇率が上位3分の1': rk(si.pct_change(5)) > 2 / 3, '業種の3か月の上昇率が上位3分の1': rk(si.pct_change(63)) > 2 / 3, '業種の3か月の上昇率が下位3分の1': rk(si.pct_change(63)) <= 1 / 3}
    tot = H.sum(axis=1).rolling(5).sum()
    M = {'市場全体の新高値の件数が前の週より多い': tot > tot.shift(5), '市場全体の新高値の件数が前の週より少ない': tot < tot.shift(5)}
    ix = pd.read_csv('../prices/ix.csv.gz', parse_dates=['date']); piv = ix.pivot(index='date', columns='ticker', values='close')
    ic = piv[{'nk': '^N225', 'sp': '^GSPC'}[key]].dropna(); ok = (ic > ic.rolling(200).mean()).reindex(C.index).ffill().fillna(False).astype(bool)
    R = []
    for t, x in X.items():
        c, o, d = x['close'].values, x['open'].values, x.index
        okm = ok.reindex(d).fillna(False).astype(bool).values
        sig = np.flatnonzero((x['close'] > x['hh60']).values & x['align'].values & okm)
        nx = bb.next_true(np.r_[False, (c < x['ma200'].values)[:-1]]); e = ew.reindex(d).ffill().values; free = -1
        for i in sig:
            b = i + 1
            if b >= len(x) or b <= free or d[b] < pd.Timestamp(bb.BEGIN): continue
            j = nx[b + 1] if b + 1 <= len(x) - 1 else -1
            j2, p = (j, o[j]) if j >= 0 else (len(x) - 1, c[-1]); free = j2
            r = {'t': t, 'd': d[b], 'r': p / o[b] - 1 - bb.COST, 'm': e[j2] / e[i] - 1}
            for k, f in F.items(): r[k] = bool(f.at[d[i], s[t]]) if t in s.index and d[i] in f.index else None
            for k, f in M.items(): r[k] = bool(f.get(d[i], False))
            r['業種'] = s.get(t); R.append(r)
    a = pd.DataFrame(R); res = {}
    for lab, z in (('2016〜2021', a[a.d < bb.SPLIT]), ('2022〜2026', a[a.d >= bb.SPLIT])):
        res[lab] = {'今のルール': stat(z)} | {k: stat(z[z[k] == True]) for k in [*F, *M]}
    if key == 'sp':      # 指数に採用された日より後の買いだけ
        w = pd.read_html(io.StringIO(requests.get('https://en.wikipedia.org/wiki/List_of_S%26P_500_companies', headers={'User-Agent': 'kabuka-data (github.com/makog0510/kabuka-data)'}, timeout=60).text))[0]
        ad = dict(zip(w['Symbol'].str.replace('.', '-'), pd.to_datetime(w['Date added'], errors='coerce'))); B = a[[ad.get(q.t, pd.NaT) <= q.d for q in a.itertuples()]]
        for lab, z in (('2016〜2021', B[B.d < bb.SPLIT]), ('2022〜2026', B[B.d >= bb.SPLIT])):
            res[lab]['採用後だけ'] = {'今のルール': stat(z)} | {k: stat(z[z[k] == True]) for k in F}
    out[key] = res; print(key, json.dumps(res, ensure_ascii=False, indent=0))
    # 今週（最終日）の業種の状態
    last = pd.DataFrame({'新高値1週': (G(H).iloc[-5:].sum() * s.value_counts()).round(), '1週%': (si.pct_change(5).iloc[-1] * 100).round(1), '3か月%': (si.pct_change(63).iloc[-1] * 100).round(1)})
    out[key + '_now'] = last.sort_values('3か月%', ascending=False).to_dict('index'); print(last.sort_values('3か月%', ascending=False).to_string())
json.dump(out, open('../out/book/backtest_sector.json', 'w'), ensure_ascii=False)

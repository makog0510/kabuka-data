"""堀江氏の銘柄選択講座 第4回：GP/A（売上総利益÷総資産）の検証（手動のみ）。out/book/backtest_gpa.json
・米国株：SECに出された年次報告書の値を、提出日の翌日から使う（未来の数字は使わない）。最初に出された値を使う。
・日本株：Yahooの決算（約4年分だけ）。決算期末から100日後に使えたとみなす。期間が短いので参考。
・金融と不動産は、売上総利益の考え方が合わないので除く。"""
import json, os, time, numpy as np, pandas as pd, requests
from concurrent.futures import ThreadPoolExecutor
from book_core import indicators
import backtest_book as bb
from backtest_sector_stat import stat
UA = {'User-Agent': 'kabuka-data research kabuka-bot@users.noreply.github.com'}
REV = ['RevenueFromContractWithCustomerExcludingAssessedTax', 'Revenues', 'SalesRevenueNet', 'RevenueFromContractWithCustomerIncludingAssessedTax', 'SalesRevenueGoodsNet']
COS = ['CostOfRevenue', 'CostOfGoodsAndServicesSold', 'CostOfGoodsSold', 'CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization']

def pick(facts, tag, dur):
    """期末日 → (値, 最初の提出日)"""
    out = {}
    for e in facts.get(tag, {}).get('units', {}).get('USD', []):
        if not e['form'].startswith('10-K'): continue
        if dur and not 340 <= (pd.Timestamp(e['end']) - pd.Timestamp(e['start'])).days <= 380: continue
        if e['end'] not in out or e['filed'] < out[e['end']][1]: out[e['end']] = (e['val'], e['filed'])
    return out

def us(m, cik):
    c = cik.get(m['yf'].upper())
    if not c: return m['yf'], []
    for k in range(4):
        try:
            time.sleep(.5); r = requests.get(f'https://data.sec.gov/api/xbrl/companyfacts/CIK{c:010d}.json', headers=UA, timeout=60)
            if r.status_code == 200: break
        except Exception: pass
        time.sleep(3 * (k + 1))
    else: return m['yf'], []
    f = r.json()['facts'].get('us-gaap', {}); A = pick(f, 'Assets', False); G = pick(f, 'GrossProfit', True)
    R, S = [pick(f, t, True) for t in REV], [pick(f, t, True) for t in COS]; L = []
    for e, (a, fa) in A.items():
        if a <= 0: continue
        if e in G: g, fg = G[e]
        else:
            r0 = max((x[e] for x in R if e in x), default=None); s0 = max((x[e] for x in S if e in x), default=None)
            if not r0 or not s0: continue
            g, fg = r0[0] - s0[0], max(r0[1], s0[1])
        fd = max(fa, fg)
        if (pd.Timestamp(fd) - pd.Timestamp(e)).days > 200: continue      # 期末の報告書でない（翌年の報告書の再掲）
        L.append((e, fd, g / a))
    return m['yf'], sorted(L)

def jp(m):
    import yfinance as yf
    for k in range(3):
        try:
            t = yf.Ticker(m['yf']); i, b = t.income_stmt, t.balance_sheet
            if len(i) and len(b): break
        except Exception: pass
        time.sleep(3)
    else: return m['yf'], []
    if 'Gross Profit' not in i.index or 'Total Assets' not in b.index: return m['yf'], []
    g, a = i.loc['Gross Profit'], b.loc['Total Assets']
    return m['yf'], sorted((str(d.date()), str((d + pd.Timedelta(days=100)).date()), float(g[d] / a[d])) for d in g.index if d in a.index and g[d] == g[d] and a[d] == a[d] and a[d] > 0)

mem = json.load(open('../out/members.json')); out = {}; J = json.load(open('../out/book/sectors_jp.json'))
cik = {v['ticker'].upper(): v['cik_str'] for v in requests.get('https://www.sec.gov/files/company_tickers.json', headers=UA, timeout=60).json().values()}
print('SECの銘柄数', len(cik))
for key in ('sp', 'nk'):
    sec = {m['yf']: J.get(m['code']) if key == 'nk' else m.get('sector') for m in mem[key]}
    use = [m for m in mem[key] if sec[m['yf']] and not any(w in sec[m['yf']] for w in ('Financials', 'Real Estate', '銀行', '金融', '不動産'))]
    with ThreadPoolExecutor(4 if key == 'sp' else 2) as p: D = dict(p.map((lambda m: us(m, cik)) if key == 'sp' else jp, use))
    D = {t: v for t, v in D.items() if v}; print(key, '対象', len(use), '読めた', len(D))
    if key == 'sp':
        out['mag7'] = {t: {e: round(v * 100, 1) for e, _, v in D.get(t, [])[-7:]} for t in ('NVDA', 'AAPL', 'GOOGL', 'AMZN', 'META', 'MSFT', 'TSLA')}; print(json.dumps(out['mag7'], indent=0))
    X = {t: indicators(d) for t, d in bb.load(key).items() if len(d) > 300}
    C = pd.DataFrame({t: x['close'] for t, x in X.items()}).sort_index(); C = C[C.notna().mean(axis=1) >= .4]
    ew = (1 + C.pct_change(fill_method=None).clip(-.5, 1).mean(axis=1).fillna(0)).cumprod()
    lv, ch = {}, {}
    for t, L in D.items():
        if t not in C: continue
        a = pd.Series(np.nan, index=C.index); b = a.copy(); pe = pv = None
        for e, f, v in L:
            s = pd.Timestamp(f) + pd.Timedelta(days=1); m = (C.index >= s) & (C.index <= s + pd.Timedelta(days=460)); a[m] = v
            b[C.index >= s] = np.nan
            if pe and 300 < (pd.Timestamp(e) - pd.Timestamp(pe)).days < 430: b[m] = v - pv
            pe, pv = e, v
        lv[t], ch[t] = a, b
    V, H = pd.DataFrame(lv), pd.DataFrame(ch); s = pd.Series({t: sec[t] for t in V}); s = s[s.map(s.value_counts()) >= 5]
    rk = V.rank(axis=1, pct=True); rs = V[s.index].T.groupby(s).rank(pct=True).T
    print('GP/Aがある銘柄数', V.notna().sum(axis=1).groupby(V.index.year).median().to_dict())
    F = {'GP/Aが全体の上位3分の1': (rk, lambda v: v > 2/3), 'GP/Aが全体の下位3分の1': (rk, lambda v: v <= 1/3), 'GP/Aが同じ業種の上位3分の1': (rs, lambda v: v > 2/3), 'GP/Aが同じ業種の下位3分の1': (rs, lambda v: v <= 1/3),
         'GP/Aが前の年より上昇': (H, lambda v: v > 0), 'GP/Aが前の年より低下': (H, lambda v: v < 0), 'GP/Aが前の年より2ポイント以上上昇': (H, lambda v: v >= .02), 'GP/Aが前の年より2ポイント以上低下': (H, lambda v: v <= -.02)}
    ix = pd.read_csv('../prices/ix.csv.gz', parse_dates=['date']); ic = ix[ix.ticker == {'nk': '^N225', 'sp': '^GSPC'}[key]].set_index('date')['close']
    ok = (ic > ic.rolling(200).mean()).reindex(C.index).ffill().fillna(False).astype(bool); R = []
    for t, x in X.items():
        if t not in V: continue
        c, o, d = x['close'].values, x['open'].values, x.index
        sig = np.flatnonzero((x['close'] > x['hh60']).values & x['align'].values & ok.reindex(d).fillna(False).astype(bool).values)
        nx = bb.next_true(np.r_[False, (c < x['ma200'].values)[:-1]]); e = ew.reindex(d).ffill().values; free = -1
        for i in sig:
            b = i + 1
            if b >= len(x) or b <= free or d[b] < pd.Timestamp(bb.BEGIN): continue
            j = nx[b + 1] if b + 1 <= len(x) - 1 else -1
            j2, p = (j, o[j]) if j >= 0 else (len(x) - 1, c[-1]); free = j2
            if d[i] not in V.index or np.isnan(V.at[d[i], t]): continue
            r = {'t': t, 'd': d[b], 'r': p / o[b] - 1 - bb.COST, 'm': e[j2] / e[i] - 1}
            for k, (Q, f) in F.items(): v = Q.at[d[i], t] if t in Q else np.nan; r[k] = bool(f(v)) if v == v else None
            R.append(r)
    a = pd.DataFrame(R); res = {}
    for lab, z in (('2016〜2021', a[a.d < bb.SPLIT]), ('2022〜2026', a[a.d >= bb.SPLIT])):
        res[lab] = {'今のルール（GP/Aが分かる銘柄だけ）': stat(z)} | {k: stat(z[z[k] == True]) for k in F}
    # 差が偶然か：銘柄ごとにまとめて並べ替え（ブートストラップ）
    rng = np.random.default_rng(0); bs = {}
    pf = lambda q: q[q > 0].sum() / max(-q[q <= 0].sum(), 1e-9)
    for lab, z in (('2016〜2021', a[a.d < bb.SPLIT]), ('2022〜2026', a[a.d >= bb.SPLIT])):
        for A, B in (('GP/Aが全体の上位3分の1', 'GP/Aが全体の下位3分の1'), ('GP/Aが同じ業種の上位3分の1', 'GP/Aが同じ業種の下位3分の1'), ('GP/Aが前の年より上昇', 'GP/Aが前の年より低下')):
            g = [(q.r[q[A] == True].values, q.r[q[B] == True].values) for _, q in z.groupby('t')]
            if len(g) < 20: continue
            w = []
            for _ in range(1000):
                k = rng.integers(0, len(g), len(g)); w.append(pf(np.concatenate([g[i][0] for i in k])) > pf(np.concatenate([g[i][1] for i in k])))
            bs[f'{lab} {A}＞{B}'] = round(float(np.mean(w)), 3)
    res['上のほうが良い確率'] = bs
    # 堀江氏のやり方：業種の中で比べ、1年持つ（毎年6月末の翌日に組み替え。売買の合図は使わない）
    yr = []
    for y in range(2015, 2027):
        q = C.index[C.index <= pd.Timestamp(y, 6, 30)]; w = C.index[C.index <= pd.Timestamp(y + 1, 6, 30)]
        if not len(q) or w[-1] <= q[-1] or V.loc[q[-1]].notna().sum() < 60: continue
        P = C.ffill(); ret = (P.loc[w[-1]] / C.loc[q[-1]] - 1)[V.columns]; v, h = V.loc[q[-1]], H.loc[q[-1]]; r0, r1 = rk.loc[q[-1]], rs.loc[q[-1]]; u = ret.reindex(s.index); top = v[s.index].groupby(s).idxmax().dropna()
        yr.append({'始まり': str(q[-1].date()), '全体': ret[v.notna()].mean(), '上位3分の1': ret[r0 > 2/3].mean(), '下位3分の1': ret[r0 <= 1/3].mean(), '業種内上位': u[r1.reindex(u.index) > 2/3].mean(), '業種内下位': u[r1.reindex(u.index) <= 1/3].mean(),
                   '上昇': ret[h > 0].mean(), '低下': ret[h < 0].mean(), '業種首位が業種の中央値より上': float(np.mean([ret[t] > ret[s.index[s == k]].median() for k, t in top.items()])), '業種首位が株価も首位': int(sum(ret[s.index[s == k]].idxmax() == t for k, t in top.items())), '業種の数': len(top)})
    res['1年ごと'] = [{k: v if isinstance(v, (str, int)) else round(float(v) * 100, 1) for k, v in q.items()} for q in yr]
    now = {}
    for t in V: 
        if V[t].notna().iloc[-1]: now[t] = [round(V[t].iloc[-1] * 100, 1), None if np.isnan(H[t].iloc[-1]) else round(H[t].iloc[-1] * 100, 1), None if t not in rs or np.isnan(rs[t].iloc[-1]) else round(rs[t].iloc[-1], 2), D[t][-1][0]]
    res['今'] = now; out[key] = res; print(key, json.dumps({k: v for k, v in res.items() if k != '今'}, ensure_ascii=False, indent=0))
json.dump(out, open('../out/book/backtest_gpa.json', 'w'), ensure_ascii=False, default=float)

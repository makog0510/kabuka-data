"""堀江氏の銘柄選択講座 第5回：時価総額と決算日の検証（手動のみ）。out/book/backtest_final.json
・時価総額＝その日の終値×その時の発行済株式数（Yahoo。株式分割を直す。読めない・おかしい時は今の株数を使う）。
・決算日＝Yahooの過去の決算発表日。発表が引け後か寄り前かは時刻で分ける。
・信用倍率は、銘柄ごとの過去の値を無料で入手できないので検証しない。"""
import json, time, numpy as np, pandas as pd, yfinance as yf
from concurrent.futures import ThreadPoolExecutor
from book_core import indicators
import backtest_book as bb
from backtest_sector_stat import stat

def tryf(f):
    for k in range(3):
        try:
            v = f()
            if v is not None and len(v): return v
        except Exception as e: err = e
        time.sleep(2 * (k + 1))
    return None

def get(m):
    t = yf.Ticker(m['yf']); r = {'earn': [], 'sh': None, 'now': None}
    e = tryf(lambda: t.get_earnings_dates(limit=100))
    if e is not None: jp = m['yf'].endswith('.T'); r['earn'] = [(x.tz_localize(None).normalize(), 0 if jp else x.hour + x.minute / 60) for x in (e.index.tz_convert('Asia/Tokyo') if jp else e.index) if x == x]     # 日本株は時刻があいまいなので、発表日の前日までに売る
    s = tryf(lambda: t.get_shares_full(start='2015-06-01')); sp = None
    try: sp = t.splits
    except Exception: pass
    if s is not None:
        s = s[~s.index.duplicated(keep='last')].astype(float); s.index = s.index.tz_localize(None).normalize()
        if sp is not None and len(sp):
            for d, k in sp.items(): s[s.index < d.tz_localize(None).normalize()] *= k
        n = s.iloc[-1]; s = s[(s / n > .33) & (s / n < 3)]; r['now'] = n; r['sh'] = s.groupby(level=0).last().rolling(5, min_periods=1).median()
    return m['yf'], r

def simulate(X, ok, ew, C, D, cap, avoid=0, exit10=None):
    """avoid：決算の何営業日前から新規の買いを見送るか。exit10：決算の前日の終値で利益がこの割合未満なら売る（None＝しない）"""
    R = []
    for t, x in X.items():
        c, o, d = x['close'].values, x['open'].values, x.index; n = len(x)
        # react[k]＝決算が株価に最初に反映される日の位置
        react = sorted({int(d.searchsorted(a, 'left')) + (1 if h >= D['close_h'] and d.searchsorted(a) < n and d[min(d.searchsorted(a), n - 1)] == a else 0) for a, h in D[t]['earn'] if d[0] < a <= d[-1]})
        react = np.array([k for k in react if k < n], int); m200 = x['ma200'].values
        nxr = np.full(n + 1, 10**9)
        if len(react): p = np.searchsorted(react, np.arange(n)); nxr = np.r_[np.where(p < len(react), react[np.minimum(p, len(react) - 1)], 10**9), 10**9]
        sig = np.flatnonzero((x['close'] > x['hh60']).values & x['align'].values & ok.reindex(d).fillna(False).astype(bool).values)
        nx = bb.next_true(np.r_[False, (c < m200)[:-1]]); e = ew.reindex(d).ffill().values; free = -1; first = react[0] if len(react) else 10**9
        for i in sig:
            b = i + 1
            if b >= n or b <= free or d[b] < pd.Timestamp(bb.BEGIN): continue
            if len(react) == 0 or b < first: continue                       # 決算日が分からない期間は、どの条件でも除く
            dist = nxr[b] - b                                               # 買う日から決算の反映日まで
            if avoid and dist <= avoid: continue
            j = nx[b + 1] if b + 1 <= n - 1 else -1
            j2, p = (j, o[j]) if j >= 0 else (n - 1, c[-1]); why = '200日線'
            if exit10 is not None:
                for k in react[(react > b) & (react <= j2)]:
                    if c[k - 1] / o[b] - 1 < exit10: j2, p, why = k - 1, c[k - 1], '決算前'; break
            free = j2; kk = react[(react > b) & (react <= j2)]
            r = {'t': t, 'd': d[b], 'r': p / o[b] - 1 - bb.COST, 'm': e[j2] / e[i] - 1, 'dist': dist, 'cap': cap.at[d[i], t] if t in cap and d[i] in cap.index else np.nan, 'newhigh': bool(c[i] > x['hhall'].values[i]), 'why': why, 'n': j2 - b, 'er': [c[min(k + D['two'], n - 1)] / c[k - 1] - 1 for k in kk], 'eg': [c[k - 1] / o[b] - 1 for k in kk], 'ea': [p / o[min(k, n - 1)] - 1 for k in kk]}
            R.append(r)
    return pd.DataFrame(R)

P = (('2016〜2021', lambda a: a[a.d < bb.SPLIT]), ('2022〜2026', lambda a: a[a.d >= bb.SPLIT]))
pf = lambda q: float(q[q > 0].sum() / max(-q[q <= 0].sum(), 1e-9))
def st(z):
    s = stat(z)
    if len(z) >= 30: s |= {'中央値': round(z.r.median() * 100, 2), '上位1割を除くPF': round(pf(z.r.sort_values().iloc[:int(len(z) * .9)]), 2), '2倍以上になった割合': round((z.r >= 1).mean() * 100, 1), '最悪': round(z.r.min() * 100, 1), '日数': round(z.n.mean(), 1), '1日あたり': round(z.r.sum() / z.n.sum() * 100, 3)}
    return s

def main():
    mem = json.load(open('../out/members.json')); out = {}
    for key in ('sp', 'nk'):
        with ThreadPoolExecutor(3) as p: D = dict(p.map(get, mem[key]))
        D['close_h'] = 15.0 if key == 'nk' else 15.9; D['two'] = 1 if key == 'nk' else 0       # 日本株は発表日と翌日の2日分の値動き
        ne = [len(v['earn']) for k, v in D.items() if k not in ('close_h', 'two')]; print(key, '決算日の数', pd.Series(ne).describe().round(1).to_dict(), '株数あり', sum(v['now'] is not None for k, v in D.items() if k not in ('close_h', 'two')))
        print('決算の時刻', pd.Series([round(h) for k, v in D.items() if k not in ('close_h', 'two') for _, h in v['earn']]).value_counts().head(8).to_dict())
        X = {t: indicators(d) for t, d in bb.load(key).items() if len(d) > 300 and t in D}
        C = pd.DataFrame({t: x['close'] for t, x in X.items()}).sort_index(); C = C[C.notna().mean(axis=1) >= .4]
        ew = (1 + C.pct_change(fill_method=None).clip(-.5, 1).mean(axis=1).fillna(0)).cumprod()
        cap = pd.DataFrame({t: C[t] * D[t]['sh'].reindex(C.index.union(D[t]['sh'].index)).ffill().bfill().reindex(C.index) for t in C if D[t]['sh'] is not None and len(D[t]['sh'])}) / (1e8 if key == 'nk' else 1e9)   # 億円／10億ドル
        print('時価総額の確認', {t: round(float(cap[t].dropna().iloc[-1])) for t in (['NVDA', 'AAPL', 'MU'] if key == 'sp' else ['7203.T', '9983.T', '6920.T']) if t in cap}, {str(q)[:10]: round(float(cap['6920.T'].asof(pd.Timestamp(q)))) for q in ('2019-06-28', '2020-06-30', '2021-06-30')} if key == 'nk' and '6920.T' in cap else '')
        ix = pd.read_csv('../prices/ix.csv.gz', parse_dates=['date']); ic = ix[ix.ticker == {'nk': '^N225', 'sp': '^GSPC'}[key]].set_index('date')['close']
        ok = (ic > ic.rolling(200).mean()).reindex(C.index).ffill().fillna(False).astype(bool)
        A = simulate(X, ok, ew, C, D, cap); res = {}; big = 5000 if key == 'nk' else 50; rk = cap.rank(axis=1, pct=True)
        A['crk'] = [rk.at[max(rk.index[rk.index < q.d]), q.t] if q.t in rk else np.nan for q in A.itertuples()]
        V = {'決算をまたぐ（今のルール）': A, '決算の5営業日前から買わない': simulate(X, ok, ew, C, D, cap, avoid=5), '決算の10営業日前から買わない': simulate(X, ok, ew, C, D, cap, avoid=10),
             '利益10%未満なら決算前に売る': simulate(X, ok, ew, C, D, cap, exit10=.10), '損が出ていたら決算前に売る': simulate(X, ok, ew, C, D, cap, exit10=0.0), '決算の前に必ず売る': simulate(X, ok, ew, C, D, cap, exit10=99),
             '5営業日前から買わない＋利益10%未満なら決算前に売る': simulate(X, ok, ew, C, D, cap, avoid=5, exit10=.10)}
        for lab, f in P:
            a = f(A); res[lab] = {k: st(f(v)) for k, v in V.items()}
            res[lab] |= {'買ってから5営業日以内に決算': st(a[a.dist <= 5]), '決算まで6営業日以上': st(a[a.dist > 5])}
            u = '5000億円' if key == 'nk' else '500億ドル'
            res[lab] |= {f'時価総額{u}未満': st(a[a.cap < big]), f'時価総額{u}以上': st(a[a.cap >= big]), '時価総額が小さい3分の1': st(a[a.crk <= 1/3]), '時価総額が中くらい': st(a[(a.crk > 1/3) & (a.crk <= 2/3)]), '時価総額が大きい3分の1': st(a[a.crk > 2/3]),
                         '上場来高値（2015年以降の最高値）': st(a[a.newhigh]), '最高値＋時価総額が基準未満': st(a[a.newhigh & (a.cap < big)]), '最高値＋基準未満＋決算まで6営業日以上': st(a[a.newhigh & (a.cap < big) & (a.dist > 5)])}
            # 保有中の決算：発表前の損益ごとに、決算の日の値動きと、その後の売りまでの値動き
            z = pd.DataFrame([(g, r, q) for gs, rs, qs in zip(a.eg, a.er, a.ea) for g, r, q in zip(gs, rs, qs)], columns=['g', 'r', 'q'])
            res[lab]['保有中の決算'] = {k: {'回数': len(w), '決算の日の平均%': round(w.r.mean() * 100, 2), '10%以上の下げ%': round((w.r <= -.1).mean() * 100, 1), '10%以上の上げ%': round((w.r >= .1).mean() * 100, 1), 'その後の平均%': round(w.q.mean() * 100, 2), 'その後の中央値%': round(w.q.median() * 100, 2)} for k, w in (('損', z[z.g < 0]), ('利益0〜10%', z[(z.g >= 0) & (z.g < .1)]), ('利益10%以上', z[z.g >= .1]))}
            rng = np.random.default_rng(0)
            def prob(p, q):
                g = {t: (p.r[p.t == t].values, q.r[q.t == t].values) for t in set(p.t) | set(q.t)}; g = list(g.values()); w = []
                for _ in range(1000): k = rng.integers(0, len(g), len(g)); w.append(pf(np.concatenate([g[i][0] for i in k])) > pf(np.concatenate([g[i][1] for i in k])))
                return round(float(np.mean(w)), 3)
            res[lab]['良い確率'] = {'小さい3分の1＞大きい3分の1': prob(a[a.crk <= 1/3], a[a.crk > 2/3]), f'{u}未満＞以上': prob(a[a.cap < big], a[a.cap >= big]), '5日前から買わない＞今': prob(f(V['決算の5営業日前から買わない']), a), '決算まで6日以上＞5日以内': prob(a[a.dist > 5], a[a.dist <= 5]), '10%未満は決算前に売る＞今': prob(f(V['利益10%未満なら決算前に売る']), a), '最高値＞それ以外': prob(a[a.newhigh], a[~a.newhigh])}
        if key == 'sp':      # 指数に入った日より後の買いだけで見る（後で大きくなって採用された会社の偏りを減らす）
            import io, requests
            w = pd.read_html(io.StringIO(requests.get('https://en.wikipedia.org/wiki/List_of_S%26P_500_companies', headers={'User-Agent': 'kabuka-data (github.com/makog0510/kabuka-data)'}, timeout=60).text))[0]
            ad = dict(zip(w['Symbol'].str.replace('.', '-'), pd.to_datetime(w['Date added'], errors='coerce'))); print('採用日あり', sum(q == q for q in ad.values()))
            B = A[[ad.get(q.t, pd.NaT) <= q.d for q in A.itertuples()]]
            for lab, f in P:
                a = f(B); res[lab]['採用後だけ'] = {'全体': st(a), '500億ドル未満': st(a[a.cap < big]), '500億ドル以上': st(a[a.cap >= big]), '小さい3分の1': st(a[a.crk <= 1/3]), '中くらい': st(a[(a.crk > 1/3) & (a.crk <= 2/3)]), '大きい3分の1': st(a[a.crk > 2/3]), '決算5日以内': st(a[a.dist <= 5]), '決算6日以上': st(a[a.dist > 5]), '最高値': st(a[a.newhigh])}
        res['時価総額の今'] = {'基準未満の銘柄数': int((cap.ffill().iloc[-1] < big).sum()), '全体': cap.shape[1]}
        out[key] = res
    json.dump(out, open('../out/book/backtest_final.json', 'w'), ensure_ascii=False, default=float)
if __name__ == '__main__': main()

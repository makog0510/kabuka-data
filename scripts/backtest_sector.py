"""週間セクター分析レポートの考え方を、採用中のルールに足すと成績が良くなるかの検証（手動のみ）。out/book/backtest_sector.json"""
import json, re, numpy as np, pandas as pd, requests
from book_core import clean, indicators
import backtest_book as bb

def jp_sector():
    h = requests.get('https://indexes.nikkei.co.jp/nkave/index/component?idx=nk225', headers={'User-Agent': 'Mozilla/5.0'}, timeout=60).text
    t = re.sub(r'<script.*?</script>', '', h, flags=re.S)
    IND = ['医薬品', '電気機器', '自動車', '精密機器', '通信', '銀行', 'その他金融', '証券', '保険', '水産', '食品', '小売業', 'サービス', '鉱業', '繊維', 'パルプ・紙', '化学', '石油', 'ゴム', '窯業', '鉄鋼', '非鉄・金属', '商社', '建設', '機械', '造船', 'その他製造', '不動産', '鉄道・バス', '陸運', '海運', '空運', '倉庫', '電力', 'ガス']
    pat = re.compile(r'>\s*(' + '|'.join(map(re.escape, IND)) + r')\s*(?:（[^<]*|\([^<]*)?<|scode=([0-9A-Z]{4})')
    out, cur = {}, None
    for m in pat.finditer(t):
        if m.group(1): cur = m.group(1)
        else: out[m.group(2) + '.T'] = cur
    if len({v for v in out.values() if v}) < 20:
        i = t.find('scode='); print('見本', t[max(0, i - 1500):i + 300])
    return out

def stat(z):
    if len(z) < 30: return {'回数': len(z)}
    g, q = z.r[z.r > 0].sum(), -z.r[z.r <= 0].sum()
    return {'回数': len(z), '勝率': round((z.r > 0).mean() * 100, 1), '平均': round(z.r.mean() * 100, 2), 'PF': round(g / q, 2), '超過': round((z.r - z.m).mean() * 100, 2)}

mem = json.load(open('../out/members.json')); out = {}
for key in ('nk', 'sp'):
    sec = jp_sector() if key == 'nk' else {m['yf']: m.get('sector') for m in mem['sp']}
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
            r = {'d': d[b], 'r': p / o[b] - 1 - bb.COST, 'm': e[j2] / e[i] - 1}
            for k, f in F.items(): r[k] = bool(f.at[d[i], s[t]]) if t in s.index and d[i] in f.index else None
            for k, f in M.items(): r[k] = bool(f.get(d[i], False))
            r['業種'] = s.get(t); R.append(r)
    a = pd.DataFrame(R); res = {}
    for lab, z in (('2016〜2021', a[a.d < bb.SPLIT]), ('2022〜2026', a[a.d >= bb.SPLIT])):
        res[lab] = {'今のルール': stat(z)} | {k: stat(z[z[k] == True]) for k in [*F, *M]}
    out[key] = res; print(key, json.dumps(res, ensure_ascii=False, indent=0))
    # 今週（最終日）の業種の状態
    last = pd.DataFrame({'新高値1週': (G(H).iloc[-5:].sum() * s.value_counts()).round(), '1週%': (si.pct_change(5).iloc[-1] * 100).round(1), '3か月%': (si.pct_change(63).iloc[-1] * 100).round(1)})
    out[key + '_now'] = last.sort_values('3か月%', ascending=False).to_dict('index'); print(last.sort_values('3か月%', ascending=False).to_string())
json.dump(out, open('../out/book/backtest_sector.json', 'w'), ensure_ascii=False)

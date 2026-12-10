"""N波動の上昇転換で買った場合の売り方の比較（検証用。結果を表示するだけ）。
買い：週足（または月足）が下落→上昇に変わった足で、転換の線を超えた所（寄り付きが上なら寄り付き）。
売り方1（転換まで保有）：向きが下落に変わった足で、転換の線を割った所（寄り付きが下なら寄り付き。月足の終値の戻しは終値）。損切りも同じ線。
売り方2（N計算値）：上の売り方1に加えて、N計算値（押し安値＋（戻り高値−局面の安値））に届いたらそこで売る。
"""
import sys, json
import numpy as np, pandas as pd
from nwave_core import trend, bars


def trades(df, rule, close_back):
    b = bars(df, rule)
    if len(b) < 12:
        return []
    r = trend(b, close_back=close_back)
    o, h, l, c = b.open.values, b.high.values, b.low.values, b.close.values
    ev = r['events']; out = []
    for k, e in enumerate(ev):
        if e['to'] != '上昇':
            continue
        i = e['i']
        if b.index[i] < pd.Timestamp('2016-07-01'):
            continue
        entry = c[i] if e.get('close') else max(e['line'], o[i])
        p0 = ev[k - 1]['i'] if k > 0 else 0
        a_i = p0 + int(np.argmin(l[p0:i + 1])) if i > p0 else i
        if a_i >= i:
            continue
        b_i = a_i + int(np.argmax(h[a_i:i]))
        c_lo = l[b_i:i].min() if i > b_i else l[b_i]
        A, B, C = l[a_i], h[b_i], c_lo
        N = C + (B - A)
        nxt = ev[k + 1] if k + 1 < len(ev) else None
        end = nxt['i'] if nxt else len(b) - 1
        if nxt:
            x1 = c[end] if nxt.get('close') else min(nxt['line'], o[end])
        else:
            x1 = c[end]
        x2, j2 = x1, end
        if N > entry:
            for j in range(i + 1, end + 1):
                if h[j] >= N and not (nxt and j == end and l[j] < nxt['line'] and o[j] < N):
                    x2 = max(N, o[j]); j2 = j; break
        out.append({'d': str(b.index[i].date()), 'entry': entry, 'r1': x1 / entry - 1, 'n1': end - i, 'open1': nxt is None,
                    'r2': x2 / entry - 1, 'n2': j2 - i, 'tgt': N / entry - 1, 'stop': (e['line'] if False else None)})
    return out


def summary(ts, key):
    if not ts:
        return {}
    r = np.array([t['r' + key] for t in ts]); n = np.array([t['n' + key] for t in ts])
    win = r[r > 0]; los = r[r <= 0]
    return {'回数': len(r), '勝率%': round(len(win) / len(r) * 100, 1), '平均%': round(r.mean() * 100, 2), '中央値%': round(np.median(r) * 100, 2),
            '最大の勝ち%': round(r.max() * 100, 1), '最大の負け%': round(r.min() * 100, 1),
            '利益÷損失': round(win.sum() / -los.sum(), 2) if los.sum() < 0 else None, '平均保有本数': round(n.mean(), 1)}


def run(series, label):
    res = {}
    for tfk, rule, cb in (('週足', 'W-FRI', False), ('月足', 'ME', True)):
        allt = []
        for name, df in series.items():
            allt += trades(df, rule, cb)
        res[tfk] = {'売り方1 転換まで保有': summary(allt, '1'), '売り方2 N計算値で利確': summary(allt, '2'),
                    'N計算値までの距離 中央値%': round(float(np.median([t['tgt'] for t in allt])) * 100, 1) if allt else None,
                    'まだ保有中': sum(t['open1'] for t in allt)}
    print(label, json.dumps(res, ensure_ascii=False, indent=1))
    return res


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'stocks':
        out = {}
        for key in ('nk', 'sp'):
            px = pd.read_csv(f'../prices/{key}.csv.gz', parse_dates=['date'])
            ser = {t: d.set_index('date')[['open', 'high', 'low', 'close']].astype(float).dropna() for t, d in px.groupby('ticker')}
            out[key] = run(ser, key)
        json.dump(out, open('../out/backtest.json', 'w'), ensure_ascii=False, indent=1)

"""検証用：月足の状態ごとに、週足・日足が上昇に変わった後どうなったか（結果を表示するだけ）。
月足の状態（転換の前月末までの月足で判定。その時点のデータだけを使う）：
  下落N  … 月足が下落で、下落のN波動が完成している（記事の「下落のN波動の最中」）
  下落だけ … 月足が下落だが、下落のN波動はまだ（記事の「上昇トレンドが終了しただけ」）
結果：
  安値割れ … 月足が上昇に変わる前に、それまでの局面の最安値（月足が下落に変わってからの最安値）を割った
  月足も上昇 … 安値を割らずに、月足が上昇に変わった
  未決 … どちらもまだ（集計から除く）
"""
import sys, json
import pandas as pd
from nwave_core import trend, bars


def mstate_series(df):
    mb = bars(df, 'ME')
    st = {}
    for j in range(12, len(mb)):
        r = trend(mb.iloc[:j + 1], close_back=True)
        if r['trend'] == '下落':
            st[mb.index[j]] = '下落N' if r.get('n_done') else '下落だけ'
        elif r['trend'] == '上昇':
            st[mb.index[j]] = '上昇'
    full = trend(mb, close_back=True)
    ups = []
    downs = []
    for e in full['events']:
        i = e['i']
        if e['to'] == '上昇':
            if e.get('close'):
                continue   # 月末の終値で取り戻した「騙し」の戻しは、底打ちの確認に数えない
            else:
                lo = mb.index[i - 1] if i > 0 else df.index[0] - pd.Timedelta(days=1)
                seg = df[(df.index > lo) & (df.index <= mb.index[i])]
                hit = seg[seg['high'] > e['line']]
                d = hit.index[0] if len(hit) else mb.index[i]
            ups.append(d)
        else:
            downs.append(mb.index[i])
    return st, ups, downs


def run_one(df, start='2016-07-01'):
    st, mups, mdowns = mstate_series(df)
    out = []
    for tfk, rule in (('週足', 'W-FRI'), ('日足', None)):
        b = bars(df, rule) if rule else df
        r = trend(b, close_back=False)
        for e in r['events']:
            if e['to'] != '上昇':
                continue
            d = b.index[e['i']]
            if d < pd.Timestamp(start):
                continue
            prev_m = [m for m in st if m < d.to_period('M').to_timestamp()]  # 前月末まで
            if not prev_m:
                continue
            s = st[prev_m[-1]] if prev_m[-1] in st else None
            if s not in ('下落N', '下落だけ'):
                continue
            mdn = [m for m in mdowns if m <= prev_m[-1]]
            if not mdn:
                continue
            phase_start = mdn[-1].to_period('M').to_timestamp()
            bottom = df.loc[phase_start:d, 'low'].min()
            mu = [x for x in mups if x > d]
            mu_d = mu[0] if mu else None
            after = df.loc[df.index > d]
            brk = after[after['low'] < bottom]
            brk_d = brk.index[0] if len(brk) else None
            if brk_d is not None and (mu_d is None or brk_d < mu_d):
                res = '安値割れ'
            elif mu_d is not None:
                res = '月足も上昇'
            else:
                res = '未決'
            b126 = bool(len(brk) and brk_d <= (after.index[min(125, len(after) - 1)] if len(after) else d))
            out.append({'b126': b126 if len(after) >= 126 or b126 else None, 'tf': tfk, 'date': str(d.date()), 'mstate': s, 'res': res, 'bottom': round(float(bottom), 2),
                        'brk': str(brk_d.date()) if brk_d is not None else None, 'mup': str(mu_d.date()) if mu_d is not None else None})
    return out


def summarize(rows, label):
    df = pd.DataFrame(rows)
    if df.empty:
        print(label, 'なし'); return {}
    res = {}
    for (tf, s), g in df[df.res != '未決'].groupby(['tf', 'mstate']):
        n = len(g); f = (g.res == '安値割れ').sum()
        res[f'{tf}・{s}'] = {'回数': int(n), '安値割れ': int(f), '安値割れ%': round(f / n * 100, 1), '月足も上昇': int(n - f), '月足も上昇%': round((n - f) / n * 100, 1)}
    for (tf, s), g in df[df.b126.notna()].groupby(['tf', 'mstate']):
        res[f'{tf}・{s}']['半年以内に安値割れ%'] = round(g.b126.astype(bool).mean() * 100, 1)
        res[f'{tf}・{s}']['半年の回数'] = int(len(g))
    und = df[df.res == '未決'].groupby(['tf', 'mstate']).size().to_dict()
    print(label, json.dumps(res, ensure_ascii=False, indent=1), '未決', {f'{a}・{b}': int(v) for (a, b), v in und.items()})
    return res


if __name__ == '__main__':
    if sys.argv[1] == 'stocks':
        allres = {}
        for key in ('nk', 'sp'):
            px = pd.read_csv(f'../prices/{key}.csv.gz', parse_dates=['date'])
            rows = []
            for t, d in px.groupby('ticker'):
                df = d.set_index('date')[['open', 'high', 'low', 'close']].astype(float).dropna()
                df = df[(df.high >= df.low) & (df.close > 0)]
                if len(df) < 600:
                    continue
                try:
                    rows += [dict(x, t=t) for x in run_one(df)]
                except Exception as ex:
                    print('skip', t, ex)
            allres[key] = summarize(rows, key)
        json.dump(allres, open('../out/backtest_mstate.json', 'w'), ensure_ascii=False, indent=1)

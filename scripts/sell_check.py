"""検証用（2026-12-28）：堀江メルマガ「売りの実戦講座 第3回」。
売り：週足・日足で下落のN波動が完成した値段（1波動目の安値割れ。窓を開けて下げた時は始値）。
買い戻し：売った後、その足で上昇に変わった値段（直近の戻り高値超え。窓を開けて上げた時は始値）。
月足の状態は、売った日の前の月末の月足で判定（5つ）。日足の売りは、前の週末の週足が下落のN波動かも見る。
結果は out/sell_check.json。
"""
import json
import numpy as np
import pandas as pd
import yfinance as yf
from nwave_core import trend, bars


def get(t):
    d = yf.download(t, start='1960-01-01', auto_adjust=False, progress=False, threads=False)
    if isinstance(d.columns, pd.MultiIndex):
        d.columns = d.columns.get_level_values(0)
    d = d.rename(columns=str.lower)[['open', 'high', 'low', 'close']].astype(float).dropna()
    d = d[d.close > 0]
    d['high'] = d[['high', 'close', 'open']].max(axis=1)
    d['low'] = d[['low', 'close', 'open']].min(axis=1)
    d.index = pd.to_datetime(d.index).tz_localize(None)
    # 古い時期の、始値・高値・安値が終値と同じ足ばかりの期間は除く（形が判定できない）
    flat = (d.high == d.low).rolling(60).mean()
    ok = flat < 0.2
    if ok.any():
        d = d[d.index >= ok[ok].index[0]]
    print(t, d.index[0].date(), d.index[-1].date(), len(d))
    return d


def sells(b):
    """足 b での売り（下落のN波動の完成）と買い戻し"""
    r = trend(b, close_back=False)
    ev, sw = r['events'], r['swings']
    o, h, l = b.open.values, b.high.values, b.low.values
    out = []
    for n, e in enumerate(ev):
        if e['to'] != '下落':
            continue
        t0 = e['i']
        p0 = ev[n - 1]['i'] if n > 0 else 0
        end = ev[n + 1]['i'] if n + 1 < len(ev) else len(b)      # 次に上昇に変わる足
        k = p0 + int(h[p0:t0 + 1].argmax())
        w1 = next((s for s in sw if s[2] > k and s[0] == 'L'), None)
        if not w1:
            continue
        lv, wi = w1[1], w1[2]
        j = next((x for x in range(max(wi + 1, t0), end) if l[x] < lv), None)
        if j is None:
            continue
        px = min(o[j], lv)
        if n + 1 < len(ev):
            c = ev[n + 1]
            cj = c['i']
            cp = max(o[cj], c['line'])
            ret = (px - cp) / px * 100
            out.append((j, cj, px, cp, ret))
        else:
            out.append((j, None, px, None, None))
    return out


def classify(mb, upto):
    sub = mb[mb.index <= upto]
    if len(sub) < 13:
        return None
    r = trend(sub, close_back=False)   # 記事の分け方（月末の終値の戻しは使わない。リーマン時の日付が記事と一致）
    if r['trend'] == '下落':
        return '下落のN波動中' if r.get('n_done') else '上昇トレンド終了'
    if r['trend'] == '上昇':
        if not r.get('n_done'):
            return '戻り高値超え'
        k = r['n_start'][1]
        return '高値を更新中' if sub.high.iloc[-1] >= sub.high.iloc[k:].max() else '上昇トレンドの調整中'
    return None


def wclassify(wb, upto, cache):
    if upto in cache:
        return cache[upto]
    sub = wb[wb.index <= upto]
    v = None
    if len(sub) >= 30:
        r = trend(sub, close_back=False)
        v = bool(r['trend'] == '下落' and r.get('n_done'))
    cache[upto] = v
    return v


ORDER = ['高値を更新中', '上昇トレンドの調整中', '上昇トレンド終了', '下落のN波動中', '戻り高値超え']


def summ(rows):
    if not rows:
        return {'回数': 0}
    a = np.array(rows)
    w = a[a > 0]; ls = a[a <= 0]
    return {'回数': int(len(a)), '利益の回数': int(len(w)), '勝率%': round(len(w) / len(a) * 100, 1),
            '利益の平均%': round(float(w.mean()), 2) if len(w) else None,
            '損失の平均%': round(float(ls.mean()), 2) if len(ls) else None,
            '1回あたり%': round(float(a.mean()), 2)}


import sys
IDX = (('日経平均', '^N225'), ('S&P500', '^GSPC'), ('ナスダック100', '^NDX'), ('SOX指数', '^SOX'))
if __name__ == '__main__' and len(sys.argv) > 1 and sys.argv[1] == 'rut':
    IDX = (('ラッセル2000', '^RUT'),)
if __name__ == '__main__' and len(sys.argv) > 1 and sys.argv[1] != 'rut':
    pass
elif __name__ == '__main__':
    res = {'週足': {}, '日足': {}, '指数別': {}, '月足×週足': {}, '今': {}}
    allw = {s: [] for s in ORDER}; alld = {s: [] for s in ORDER}
    mw = {}
    for name, t in IDX:
        df = get(t)
        mb = bars(df, 'ME'); wb = bars(df, 'W-FRI')
        mcache = {}
        wcache = {}
        per = {'週足': {s: [] for s in ORDER}, '日足': {s: [] for s in ORDER}}
        for tf, b in (('週足', wb), ('日足', df)):
            for j, cj, px, cp, ret in sells(b):
                d = b.index[j]
                pm = (d.to_period('M') - 1).to_timestamp('M')
                if pm not in mcache:
                    mcache[pm] = classify(mb, pm)
                st = mcache[pm]
                if st is None or ret is None:
                    continue
                per[tf][st].append(ret)
                (allw if tf == '週足' else alld)[st].append(ret)
                if tf == '日足':
                    pw = d - pd.Timedelta(days=(d.weekday() + 3) % 7 or 7)   # 前の週の金曜
                    wv = wclassify(wb, pw, wcache)
                    if wv is not None:
                        key = ('月足N' if st == '下落のN波動中' else '月足それ以外') + '・' + ('週足N' if wv else '週足それ以外')
                        mw.setdefault(key, []).append(ret)
                        if st == '上昇トレンドの調整中':
                            mw.setdefault('月足調整中・' + ('週足N' if wv else '週足それ以外'), []).append(ret)
        res['指数別'][name] = {tf: {s: summ(per[tf][s]) for s in ORDER} for tf in per}
        res['今'][name] = {'11月末の月足': classify(mb, pd.Timestamp('2026-11-30')), '12月末の月足': classify(mb, pd.Timestamp('2026-12-31')), '期間': f'{df.index[0].date()}〜{df.index[-1].date()}'}
        print(name, 'done')
    res['週足'] = {s: summ(allw[s]) for s in ORDER}
    res['日足'] = {s: summ(alld[s]) for s in ORDER}
    res['月足×週足'] = {k: summ(v) for k, v in mw.items()}
    json.dump(res, open('../out/sell_check_rut.json' if len(sys.argv) > 1 else '../out/sell_check.json', 'w'), ensure_ascii=False, indent=1)
    print(json.dumps({k: res[k] for k in ('週足', '日足', '月足×週足', '今')}, ensure_ascii=False, indent=1))


def lehman():
    df = get('^GSPC'); mb = bars(df, 'ME')
    out = {}
    sub = mb[mb.index <= '2010-06-30']
    for cb in (True, False):
        r = trend(sub, close_back=cb)
        out['swings_cb' + str(cb)] = [(s[0], round(float(s[1]), 1), str(sub.index[s[2]].date())) for s in r['swings'] if sub.index[s[2]] >= pd.Timestamp('2007-01-01')]
        out['events_cb' + str(cb)] = [(str(sub.index[e['i']].date()), e['to'], round(e['line'], 1)) for e in r['events'] if sub.index[e['i']] >= pd.Timestamp('2007-01-01')]
        out['ndone_cb' + str(cb)] = [r.get('n_done'), r.get('n_start'), r.get('waves')]
    for m in mb.index[(mb.index >= '2007-06-01') & (mb.index <= '2010-01-31')]:
        sub = mb[mb.index <= m]
        r = trend(sub, close_back=True)
        out[str(m.date())] = [classify(mb, m), r['trend'], r.get('n_done'), r.get('line'), [(str(sub.index[e['i']].date()), e['to'], round(e['line'], 1)) for e in r['events'][-2:]]]
    json.dump(out, open('../out/sell_lehman.json', 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == '__main__' and len(sys.argv) > 1 and sys.argv[1] == 'lehman':
    lehman()

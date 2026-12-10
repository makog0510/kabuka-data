"""N波動の向きと転換（月足・週足・日足）。堀江投資塾「月足の下落N波動」記事（2026年12月）の定義に合わせた判定。
・戻りに入った（安値の確定）：その足の高値が前の足の高値を超え、安値の足から今の足までに陽線が1本以上ある。
・押しに入った（高値の確定）：その足の安値が前の足の安値を割り、高値の足から今の足までに陰線が1本以上ある。
・下落への転換：上昇中に (a) 直前の押し安値を割った、または (b) 高値を切り下げたあとに、押しの安値を割った。
・上昇への転換：下落中に (a) 直前の戻り高値を超えた、または (b) 安値を切り上げたあとに、戻りの高値を超えた。
・下落（上昇）のN波動の完成：局面の高値（安値）から1波動目の安値（高値）を付け、戻した後に、その1波動目の安値（高値）を割った（超えた）。
ファイルの読み書きだけで、ネットには接続しない。
使い方: python3 -I nwave_trend.py <daily_prices.csv.gz> <ndx_history.csv> <出力 nwave.json>
"""
import json, sys
import pandas as pd

D = lambda t: t.strftime('%Y-%m-%d')


def trend(b, close_back=False, last_closed=True):
    """last_closed=False のときは、最後の足（まだ終わっていない月）で終値による戻しを判定しない"""
    o, h, l, c, idx = b['open'].values, b['high'].values, b['low'].values, b['close'].values, b.index
    n = len(b)
    leg = 'up' if c[min(5, n - 1)] >= c[0] else 'down'
    ext = 0                       # 今の足の向きの山（谷）の位置
    swings = []                   # 確定した山・谷 [('H'|'L', 値, 位置)]
    tr = None; ev = []
    pb = False                    # 今の脚で、山（谷）の後に反対向きの動きが出たか（(b) の準備）
    for j in range(1, n):
        lastH = next((s for s in reversed(swings) if s[0] == 'H'), None)
        lastL = next((s for s in reversed(swings) if s[0] == 'L'), None)
        # 転換（足の中の順番は分からないので先に見る）
        if close_back and ev and ev[-1]['i'] < j and (last_closed or j < n - 1):
            bl = ev[-1]['line']
            if tr == 'down' and c[j] > bl:
                ev.append({'i': j, 'to': '上昇', 'line': float(bl), 'close': True}); tr = 'up'
                continue
            if tr == 'up' and c[j] < bl:
                ev.append({'i': j, 'to': '下落', 'line': float(bl), 'close': True}); tr = 'down'
                continue
        if tr != 'up':
            lineA = lastH[1] if lastH else None
            lineB = h[ext] if (leg == 'up' and pb and lastL and l[lastL[2]:].min() >= lastL[1]) else None
            cand = [x for x in (lineA, lineB) if x is not None]
            if cand and h[j] > min(cand) and (tr is not None or lastH):
                ev.append({'i': j, 'to': '上昇', 'line': float(min(cand))}); tr = 'up'
                flipped = True
            else:
                flipped = False
        else:
            flipped = False
        if tr != 'down' and not flipped:
            lineA = lastL[1] if lastL else None
            lineB = l[ext] if (leg == 'down' and pb and lastH and h[lastH[2]:].max() <= lastH[1]) else None
            cand = [x for x in (lineA, lineB) if x is not None]
            if cand and l[j] < max(cand) and (tr is not None or lastL):
                ev.append({'i': j, 'to': '下落', 'line': float(max(cand))}); tr = 'down'

        # 山・谷の確定（記事の戻り・押しの判定）
        if leg == 'up':
            if h[j] >= h[ext]:
                ext = j; pb = False
            else:
                if l[j] < l[j - 1]:
                    pb = True
                if l[j] < l[j - 1] and (c[ext:j + 1] < o[ext:j + 1]).any():
                    swings.append(('H', h[ext], ext))
                    ext = ext + 1 + int(l[ext + 1:j + 1].argmin()); leg = 'down'
                    pb = bool((h[ext + 1:j + 1] > h[ext:j]).any()) if j > ext else False
        else:
            if l[j] <= l[ext]:
                ext = j; pb = False
            else:
                if h[j] > h[j - 1]:
                    pb = True
                if h[j] > h[j - 1] and (c[ext:j + 1] > o[ext:j + 1]).any():
                    swings.append(('L', l[ext], ext))
                    ext = ext + 1 + int(h[ext + 1:j + 1].argmax()); leg = 'up'
                    pb = bool((l[ext + 1:j + 1] < l[ext:j]).any()) if j > ext else False
    # 今の状態
    lastH = next((s for s in reversed(swings) if s[0] == 'H'), None)
    lastL = next((s for s in reversed(swings) if s[0] == 'L'), None)
    out = {'trend': {'up': '上昇', 'down': '下落', None: '—'}[tr], 'events': ev, 'close': float(c[-1]), 'date': D(idx[-1])}
    if tr == 'down':
        lineA = (lastH[1], lastH[2]) if lastH else None
        lineB = (h[ext], ext) if (leg == 'up' and pb and lastL and l[lastL[2]:].min() >= lastL[1]) else None
        best = min([x for x in (lineA, lineB) if x], key=lambda x: x[0]) if (lineA or lineB) else None
        out.update(line=best and float(best[0]), line_i=best and best[1], line_kind='B' if (best and lineB and best == lineB) else 'A')
    elif tr == 'up':
        lineA = (lastL[1], lastL[2]) if lastL else None
        lineB = (l[ext], ext) if (leg == 'down' and pb and lastH and h[lastH[2]:].max() <= lastH[1]) else None
        best = max([x for x in (lineA, lineB) if x], key=lambda x: x[0]) if (lineA or lineB) else None
        out.update(line=best and float(best[0]), line_i=best and best[1], line_kind='B' if (best and lineB and best == lineB) else 'A')
    # N波動：局面の起点（下落なら転換前の最後の山、上昇なら最後の谷）から数える
    if ev:
        t0 = ev[-1]['i']
        p0 = ev[-2]['i'] if len(ev) > 1 else 0   # 1つ前の転換（局面の山・谷はその後から探す）
        if tr == 'down':
            k = p0 + int(h[p0:t0 + 1].argmax())
            after = [s for s in swings if s[2] > k]
            w1 = next((s for s in after if s[0] == 'L'), None)
            seg_low = l[k:].min()
            done = bool(w1 and l[w1[2] + 1:].min() < w1[1])
            out.update(n_start=(float(h[k]), k), waves=len(after) + 1, n_done=done,
                       n_line=(float(w1[1]), w1[2]) if (w1 and not done) else ((float(seg_low), k + int(l[k:].argmin())) if not w1 else None))
        else:
            k = p0 + int(l[p0:t0 + 1].argmin())
            after = [s for s in swings if s[2] > k]
            w1 = next((s for s in after if s[0] == 'H'), None)
            seg_hi = h[k:].max()
            done = bool(w1 and h[w1[2] + 1:].max() > w1[1])
            out.update(n_start=(float(l[k]), k), waves=len(after) + 1, n_done=done,
                       n_line=(float(w1[1]), w1[2]) if (w1 and not done) else ((float(seg_hi), k + int(h[k:].argmax())) if not w1 else None))
    out['idx'] = idx
    out['swings'] = swings
    return out


def bars(df, rule):
    if rule is None:
        return df
    return df.resample(rule).agg({'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last'}).dropna()


def real_day(df, b, i, test):
    """足（週・月）の i 本目の中で、条件を最初に満たした日を日足から探す"""
    t = b.index[i]
    lo = b.index[i - 1] + pd.Timedelta(days=1) if i > 0 else df.index[0]
    seg = df.loc[lo:t]
    for d, r in seg.iterrows():
        if test(r):
            return D(d)
    return D(t)


MARKETS = (('nas', 'ndx', 'ナスダック100'), ('spx', '^GSPC', 'S&P500'), ('nk', '^N225', '日経225'), ('sox', '^SOX', 'SOX（半導体）'), ('gold', 'GC=F', '金（先物）'))
TFS = (('m', 'ME', '月足'), ('w', 'W-FRI', '週足'), ('d', None, '日足'))


def load(csv_path, ndx_path):
    allp = pd.read_csv(csv_path, usecols=['ticker', 'date', 'open', 'high', 'low', 'close'])
    out = {}
    for key, tk, name in MARKETS:
        if tk == 'ndx':
            d = pd.read_csv(ndx_path)
            d = d.rename(columns=str.lower)[['date', 'open', 'high', 'low', 'close']]
        else:
            d = allp[allp.ticker == tk][['date', 'open', 'high', 'low', 'close']].copy()
        d['date'] = pd.to_datetime(d['date'])
        out[key] = d.drop_duplicates('date', keep='last').sort_values('date').set_index('date').astype(float).dropna()
    return out


def build(csv_path, ndx_path):
    data = load(csv_path, ndx_path)
    rows = []
    for key, tk, name in MARKETS:
        df = data[key]
        for tfk, rule, tfn in TFS:
            b = bars(df, rule)
            r = trend(b, close_back=(tfk == 'm'))
            ev = r['events'][-1] if r['events'] else None
            up = r['trend'] == '上昇'
            row = {'id': f'{key}_{tfk}', 'market': name, 'mkey': key, 'tf': tfn, 'tfk': tfk, 'trend': r['trend'],
                   'date': D(df.index[-1]), 'close': round(float(df['close'].iloc[-1]), 2)}
            if ev:
                ln = ev['line']
                row['turn_line'] = round(ln, 2)
                row['turn_close'] = bool(ev.get('close'))
                if tfk == 'm':
                    row['close_line'] = round(ln, 2)   # 月足の終値でこの値を取り戻すと、向きが元に戻る（騙し）
                if ev.get('close'):
                    row['turn_date'] = D(df.loc[:b.index[ev['i']]].index[-1])   # 月末の終値で取り戻した
                else:
                    row['turn_date'] = real_day(df, b, ev['i'], (lambda x: x['high'] > ln) if ev['to'] == '上昇' else (lambda x: x['low'] < ln))
            if r.get('line') is not None:
                lv = r['line']
                row['line'] = round(lv, 2)
                row['line_date'] = real_day(df, b, r['line_i'], (lambda x: x['low'] <= lv + 0.01) if up else (lambda x: x['high'] >= lv - 0.01))
                row['line_kind'] = r['line_kind']
                row['gap'] = round((lv / row['close'] - 1) * 100, 1)
            if r.get('n_start'):
                sv, si = r['n_start']
                row['n_start'] = round(sv, 2)
                row['n_start_date'] = real_day(df, b, si, (lambda x: x['low'] <= sv + 0.01) if up else (lambda x: x['high'] >= sv - 0.01))
                row['waves'] = r['waves']; row['n_done'] = '完成' if r['n_done'] else 'まだ'
                if r.get('n_line'):
                    nv, ni = r['n_line']
                    row['n_line'] = round(nv, 2)
                    row['n_line_date'] = real_day(df, b, ni, (lambda x: x['high'] >= nv - 0.01) if up else (lambda x: x['low'] <= nv + 0.01))
                    row['n_gap'] = round((nv / row['close'] - 1) * 100, 1)
            rows.append(row)
    return rows


if __name__ == '__main__':
    rows = build(sys.argv[1], sys.argv[2])
    json.dump(rows, open(sys.argv[3], 'w'), ensure_ascii=False)
    for x in rows:
        print(x['market'], x['tf'], x['trend'], '転換', x.get('turn_date'), x.get('turn_line'), '| 次の転換', x.get('line'), x.get('line_date'), x.get('line_kind'), x.get('gap'),
              '| 局面の起点', x.get('n_start'), x.get('n_start_date'), '波動', x.get('waves'), 'N', x.get('n_done'), x.get('n_line'), x.get('n_line_date'), x.get('n_gap'))

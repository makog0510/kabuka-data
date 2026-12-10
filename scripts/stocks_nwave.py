"""個別株のN波動（月足・週足・日足）と、月足・週足が上昇の銘柄の割合を出す。
判定は指数と同じ nwave_core.trend（堀江投資塾の記事の定義）。
出力:
  out/stocks_nwave.json  銘柄ごとの今の向き・向きが変わった日・次に向きが変わる値
  out/breadth.json       今の割合（日経225・S&P500）
  out/breadth_hist.csv   月末ごとの割合（2017年から。2015〜16年は向きを決めるための助走。今の構成銘柄で数えた値）
"""
import json, sys
import pandas as pd
from nwave_core import trend, bars, real_day, D

TFS = (('m', 'ME'), ('w', 'W-FRI'), ('d', None))
PRICES = '../prices'
MK = {'nk': '日経225', 'sp': 'S&P500'}


def month_closed(last_day):
    return last_day >= (last_day + pd.offsets.BMonthEnd(0))


def one(df):
    res, states = {}, {}
    closed = month_closed(df.index[-1])
    for tfk, rule in TFS:
        b = bars(df, rule)
        if len(b) < 8:
            return None, None
        r = trend(b, close_back=(tfk == 'm'), last_closed=closed)
        ev = r['events'][-1] if r['events'] else None
        x = {'t': r['trend']}
        if ev:
            ln = ev['line']
            x['tl'] = round(ln, 2)
            if ev.get('close'):
                x['tc'] = True
                x['td'] = D(df.loc[:b.index[ev['i']]].index[-1])
            else:
                x['td'] = real_day(df, b, ev['i'], (lambda q: q['high'] > ln) if ev['to'] == '上昇' else (lambda q: q['low'] < ln))
            if len(r['events']) > 1:
                x['prev'] = r['events'][-2]['to']
        if r.get('line') is not None:
            x['ln'] = round(r['line'], 2)
            x['g'] = round((r['line'] / float(df['close'].iloc[-1]) - 1) * 100, 1)
        if r.get('n_start'):
            x['wv'] = r['waves']; x['nd'] = bool(r['n_done'])
        res[tfk] = x
        if tfk in ('m', 'w'):
            s = pd.Series(index=b.index, dtype=object)
            for e in r['events']:
                s.iloc[e['i']:] = e['to']
            states[tfk] = s
    return res, states


def main(members_path, out_dir):
    members = json.load(open(members_path))
    rows, breadth, hist = [], {}, []
    for key, lst in members.items():
        px = pd.read_csv(f'{PRICES}/{key}.csv.gz', parse_dates=['date'])
        last_all = px['date'].max()
        m_states, w_states = {}, {}
        cnt = {tf: {'up': 0, 'n': 0} for tf in 'mwd'}
        for mem in lst:
            d = px[px['ticker'] == mem['yf']]
            if len(d) < 200:
                continue
            df = d.set_index('date')[['open', 'high', 'low', 'close']].astype(float).dropna()
            df = df[(df['high'] >= df['low']) & (df['close'] > 0)]
            res, st = one(df)
            if not res:
                continue
            stale = (last_all - df.index[-1]).days > 7      # 売買停止などで値が止まっている
            row = {'code': mem['code'], 'name': mem['name'], 'mkt': key, 'close': round(float(df['close'].iloc[-1]), 2),
                   'date': D(df.index[-1]), **res}
            if mem.get('sector'):
                row['sector'] = mem['sector']
            if stale:
                row['stale'] = True
            rows.append(row)
            if not stale:
                for tf in 'mwd':
                    if res[tf]['t'] in ('上昇', '下落'):
                        cnt[tf]['n'] += 1; cnt[tf]['up'] += res[tf]['t'] == '上昇'
            m_states[mem['code']] = st['m']; w_states[mem['code']] = st['w']
        breadth[key] = {'market': MK[key], 'date': D(last_all), 'members': len(lst), 'counted': cnt['m']['n'],
                        **{f'{tf}_up': cnt[tf]['up'] for tf in 'mwd'}, **{f'{tf}_n': cnt[tf]['n'] for tf in 'mwd'},
                        **{f'{tf}_pct': round(cnt[tf]['up'] / cnt[tf]['n'] * 100, 1) if cnt[tf]['n'] else None for tf in 'mwd'}}
        # 月末ごとの割合（2017年から。2015〜16年は向きを決めるための助走）
        ends = pd.date_range('2017-01-31', last_all, freq='ME')
        for me in ends:
            mu = mn = wu = wn = 0
            for c, s in m_states.items():
                v = s.get(me)
                if isinstance(v, str):
                    mn += 1; mu += v == '上昇'
            for c, s in w_states.items():
                ss = s.loc[:me]
                v = ss.iloc[-1] if len(ss) and (me - ss.index[-1]).days < 7 else None
                if isinstance(v, str):
                    wn += 1; wu += v == '上昇'
            hist.append({'mkt': key, 'month': me.strftime('%Y-%m'), 'm_pct': round(mu / mn * 100, 1) if mn else None, 'm_n': mn,
                         'w_pct': round(wu / wn * 100, 1) if wn else None, 'w_n': wn})
    json.dump(rows, open(f'{out_dir}/stocks_nwave.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    json.dump(breadth, open(f'{out_dir}/breadth.json', 'w'), ensure_ascii=False)
    pd.DataFrame(hist).to_csv(f'{out_dir}/breadth_hist.csv', index=False)
    for k, v in breadth.items():
        print(v)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'out/members.json', sys.argv[2] if len(sys.argv) > 2 else 'out')

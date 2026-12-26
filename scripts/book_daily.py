"""『株ドリル』のルールで、毎日、日経225・S&P500の全銘柄と5つの指数を判定する。
採用したルール（検証は backtest_book.py。2016〜2021年で選び、2022年以降で確かめた）
  買い：①株価＞25日線＞75日線＞200日線 ②終値が直近60日の高値を超えた ③日経平均（米国株はS&P500）が200日線の上
  売り：終値が200日線を割った（損切りも利益確定も同じ線）
出力（out/book/）
  signals.json  今日の新しい合図・候補・指数の状態（通知とページのもと）
  log.json      運用を始めてから出した「買い」の記録と、その後（売りの合図はここにある銘柄だけに出す）
  screen.csv    全銘柄の判定表（株式調査プラグインなどで使う共有ファイル）
  charts.json   一覧に載せる銘柄の日足（約半年分）
"""
import io, json, os
import numpy as np
import pandas as pd
from book_core import clean, indicators
from nwave_core import trend, bars as nbars

O = '../out/book'; START = '2026-12-23'      # この日より後の終値から記録を始める
MK = {'nk': ('日経225', '^N225', '日経平均'), 'sp': ('S&P500', '^GSPC', 'S&P500')}
IXN = {'^N225': '日経平均', '^GSPC': 'S&P500', '^NDX': 'ナスダック100', '^SOX': '半導体（SOX）', '^RUT': 'ラッセル2000'}
r2 = lambda v: None if v is None or not np.isfinite(v) else round(float(v), 2)
ymd = lambda t: str(pd.Timestamp(t).date())


def state(x, ok):
    """ルールどおりに売買していたら、今どうなっているか。"""
    c, h, m, a = x['close'].values, x['hh60'].values, x['ma200'].values, x['align'].values
    on, i0 = False, None; last = None
    for i in range(len(x)):
        if on and c[i] < m[i]:
            on = False; last = ('売り', i)
        elif not on and a[i] and c[i] > h[i] and ok[i]:
            on = True; i0 = i; last = ('買い', i)
    return on, i0, last


def row(x, on, i0, last):
    z = x.iloc[-1]; c = z['close']; n = len(x) - 1
    d = {'date': ymd(x.index[-1]), 'close': r2(c), 'chg': r2((c / x['close'].iloc[-2] - 1) * 100),
         'ma25': r2(z['ma25']), 'ma75': r2(z['ma75']), 'ma200': r2(z['ma200']), 'align': bool(z['align']), 'up200': bool(z['up200']),
         'hh60': r2(z['hh60']), 'to_high': r2((z['hh60'] / c - 1) * 100), 'gap200': r2((z['ma200'] / c - 1) * 100),
         'big': bool(z['big']), 'newhigh': bool(c > z['hhall']), 'near_high': r2((c / max(z['hhall'], c) - 1) * 100),
         'hold': on, 'since': ymd(x.index[i0]) if on else None, 'since_close': r2(x['close'].iloc[i0]) if on else None,
         'new': last[0] if last and last[1] == n else None}
    # 次の取引で買いの合図が出る終値（並びがそろい、まだ合図が出ていない銘柄）
    d['trigger'] = r2(x['high'].iloc[-60:].max())
    return d


def bars(x, n=130):
    y = x.iloc[-n:]
    f = lambda s: [r2(v) for v in s]
    return {'d': [ymd(t) for t in y.index], 'o': f(y['open']), 'h': f(y['high']), 'l': f(y['low']), 'c': f(y['close']),
            'm25': f(y['ma25']), 'm75': f(y['ma75']), 'm200': f(y['ma200'])}


US = {'Industrials': '資本財', 'Financials': '金融', 'Information Technology': '情報技術', 'Health Care': 'ヘルスケア', 'Consumer Discretionary': '一般消費財', 'Consumer Staples': '生活必需品',
      'Utilities': '公益', 'Real Estate': '不動産', 'Materials': '素材', 'Communication Services': '通信サービス', 'Energy': 'エネルギー'}


def jp_sectors(codes):
    """東証の17業種区分。読めない日は前回の控えを使う。"""
    f = f'{O}/sectors_jp.json'; old = json.load(open(f)) if os.path.exists(f) else {}
    try:
        import requests
        r = requests.get('https://www.jpx.co.jp/markets/statistics-equities/misc/tvdivq0000001vg2-att/data_j.xlsx', timeout=60)
        t = pd.read_excel(io.BytesIO(r.content), dtype=str)
        new = {str(c).strip()[:4]: v for c, v in zip(t['コード'], t['17業種区分']) if v and v != '-'}
        new = {c: new[c] for c in codes if c in new}
        if len(new) > 200:
            old = {**old, **new}; json.dump(old, open(f, 'w'), ensure_ascii=False)
    except Exception as e:
        print('東証の業種一覧を読めないので控えを使う', e)
    return old


def sector_rank(close, sec):
    """業種ごとの平均株価の3か月（63営業日）の上昇率と、強い（上位3分の1）・弱い（下位3分の1）"""
    C = pd.DataFrame(close).sort_index(); C = C[C.notna().mean(axis=1) >= .4]
    s = pd.Series({t: sec.get(t) for t in C}).dropna(); s = s[s.map(s.value_counts()) >= 3]
    r = C.pct_change(fill_method=None).clip(-.5, 1)[s.index].T.groupby(s).mean().T.fillna(0)
    x = (1 + r).cumprod(); m3 = x.pct_change(63).iloc[-1]; w1 = x.pct_change(5).iloc[-1]; k = m3.rank(pct=True)
    return {a: {'name': a, 'm3': r2(m3[a] * 100), 'w1': r2(w1[a] * 100), 'n': int((s == a).sum()), 'lv': '強い' if k[a] > 2 / 3 else '弱い' if k[a] <= 1 / 3 else '中くらい'} for a in m3.sort_values(ascending=False).index}


def next_earnings(yf_code, day):
    """次の決算発表日（Yahoo。予想日のことがある）と、合図の翌営業日から数えた営業日数。分からなければ None"""
    try:
        import yfinance as yf
        e = [pd.Timestamp(v) for v in (yf.Ticker(yf_code).calendar or {}).get('Earnings Date', [])]
        e = sorted(v for v in e if v > pd.Timestamp(day))
        if not e: return None, None
        buy = pd.Timestamp(day) + pd.offsets.BDay(1)
        return ymd(e[0]), int(np.busday_count(buy.date(), e[0].date()))
    except Exception as x:
        print('決算日を読めない', yf_code, x); return None, None


def main():
    os.makedirs(O, exist_ok=True)
    members = json.load(open('../out/members.json'))
    ix = pd.read_csv('../prices/ix.csv.gz', parse_dates=['date'])
    IX, idx, charts = {}, [], {}
    for t, nm in IXN.items():
        x = indicators(clean(ix[ix.ticker == t])); IX[t] = x
        on, i0, last = state(x.iloc[-3000:], np.ones(3000, bool))
        q = row(x.iloc[-3000:], on, i0, last); q.update(id=t, name=nm, above200=q['close'] > q['ma200'])
        yr = x.index.year; q['py_high'] = r2(x['high'][yr == yr[-1] - 1].max()); q['py_low'] = r2(x['low'][yr == yr[-1] - 1].min())   # 98ページの年足の線
        z = x[['open', 'high', 'low', 'close']]; closed = z.index[-1] >= z.index[-1] + pd.offsets.BMonthEnd(0)
        mr = trend(nbars(z, 'ME'), close_back=True, last_closed=closed); q['month'] = mr['trend']
        q['month3'] = '上昇トレンド' if mr['trend'] == '上昇' else '下落のN波動' if mr.get('n_done') else '上昇トレンド終了'
        idx.append(q); charts[t] = bars(x)
    rows, lastd, SR = [], {}, {}
    mt = {f"{e['mkt']}_{e['code']}": e['m'].get('t') for e in json.load(open('../out/stocks_nwave.json'))}
    jps = jp_sectors([m['code'] for m in members['nk']])
    for key, lst in members.items():
        px = pd.read_csv(f'../prices/{key}.csv.gz', parse_dates=['date']); lastd[key] = ymd(px['date'].max())
        ic = IX[MK[key][1]]; okm = (ic['close'] > ic['ma200'])
        g = dict(tuple(px.groupby('ticker')))
        close, sec = {}, {}
        for m in lst:
            if m['yf'] not in g: continue
            d = clean(g[m['yf']])
            if len(d) < 260 or (px['date'].max() - d.index[-1]).days > 0: continue      # 最終日の値が無い銘柄は判定しない
            close[m['code']] = d['close']; sec[m['code']] = jps.get(m['code']) if key == 'nk' else US.get(m.get('sector'))
            x = indicators(d); ok = okm.reindex(x.index, method='ffill').fillna(False).values
            on, i0, last = state(x, ok); q = row(x, on, i0, last)
            q.update(id=f"{key}_{m['code']}", code=m['code'], name=m['name'], mkt=key, sector=sec[m['code']], month=mt.get(f"{key}_{m['code']}"))
            q['ready'] = bool(q['align'] and not on)
            rows.append(q); charts[q['id']] = x
        SR[key] = sector_rank(close, sec)
        for q in rows:
            if q['mkt'] != key: continue
            v = SR[key].get(q['sector'], {}); q['sec_lv'] = v.get('lv'); q['sec_m3'] = v.get('m3')
            q['caution'] = [w for w, f in (('業種が弱い', q['sec_lv'] == '弱い'), ('月足が下落', q['month'] == '下落')) if f] if key == 'nk' else []
    rank = lambda q: (len(q['caution']), q['sec_lv'] != '強い', not q['newhigh'], not q['big'], -(q['gap200'] or -99))
    # 記録（運用開始後の買い）と売りの合図
    lp = f'{O}/log.json'; log = json.load(open(lp)) if os.path.exists(lp) else []
    by = {q['id']: q for q in rows + idx}; open_ = {e['id']: e for e in log if not e.get('sell')}
    for q in rows + idx:
        i = q['id']
        if q['new'] == '買い' and q['date'] > START and i not in open_:
            log.append({'id': i, 'name': q['name'], 'code': q.get('code', i), 'mkt': q.get('mkt', 'ix'), 'buy': q['date'], 'price': q['close'], 'line': q['ma200']})
    for e in log:
        q = by.get(e['id'])
        if not q or e.get('sell'): continue
        e.update(last=q['close'], last_date=q['date'], line=q['ma200'], ret=r2((q['close'] / e['price'] - 1) * 100))
        if q['close'] < q['ma200'] and q['date'] > e['buy']:
            e['sell'] = q['date']; e['sell_price'] = q['close']
    json.dump(log, open(lp, 'w'), ensure_ascii=False, indent=0)
    out = {'made': pd.Timestamp.now(tz='Asia/Tokyo').strftime('%Y-%m-%d %H:%M'), 'last': lastd, 'index': idx, 'market': {}, 'log': log}
    keep = set()
    for key in members:
        r = [q for q in rows if q['mkt'] == key]; ixq = next(q for q in idx if q['id'] == MK[key][1])
        buy = [q for q in r if q['new'] == '買い']
        for q in buy:                                    # 決算の直前の買いは、米国株だけ成績が悪い（backtest_final.py）
            q['earn'], q['earn_days'] = next_earnings(next(m['yf'] for m in members[key] if m['code'] == q['code']), q['date'])
            if key == 'sp' and q['earn_days'] is not None and q['earn_days'] <= 5: q['caution'].append('決算まで5営業日以内')
        buy = sorted(buy, key=rank)
        ready = sorted([q for q in r if q['ready'] and q['to_high'] is not None and (q['trigger'] / q['close'] - 1) <= 0.03], key=lambda q: q['trigger'] / q['close'])
        sell = [e for e in log if e.get('sell') == lastd[key] and e['mkt'] == key]
        held = sorted([q for q in r if q['hold']], key=lambda q: q['since'], reverse=True)
        out['market'][key] = {'name': MK[key][0], 'index': MK[key][2], 'date': lastd[key], 'ok': bool(ixq['close'] > ixq['ma200']), 'n': len(r), 'month': ixq['month'], 'month3': ixq['month3'], 'sectors': list(SR[key].values()),
                              'align_n': sum(q['align'] for q in r), 'above200_n': sum(q['close'] > q['ma200'] for q in r),
                              'buy': buy, 'sell': sell, 'ready': ready[:15], 'ready_n': len(ready), 'recent': held[:12], 'held_n': len(held)}
        keep |= {q['id'] for q in buy[:20] + ready[:15] + held[:12]} | {e['id'] for e in log if e['mkt'] == key}
    json.dump(out, open(f'{O}/signals.json', 'w'), ensure_ascii=False)
    json.dump({k: (v if isinstance(v, dict) else bars(v)) for k, v in charts.items() if isinstance(v, dict) or k in keep}, open(f'{O}/charts.json', 'w'), separators=(',', ':'))
    pd.DataFrame(rows)[['mkt', 'code', 'name', 'sector', 'sec_lv', 'sec_m3', 'month', 'date', 'close', 'chg', 'ma25', 'ma75', 'ma200', 'align', 'up200', 'hh60', 'trigger', 'gap200', 'big', 'newhigh', 'hold', 'since', 'since_close', 'new', 'ready']]\
        .to_csv(f'{O}/screen.csv', index=False, encoding='utf-8-sig')
    for k, v in out['market'].items():
        print(k, v['date'], '地合い', v['ok'], '銘柄', v['n'], '並び', v['align_n'], '買い', [q['code'] for q in v['buy']], '候補', v['ready_n'], '保有中', v['held_n'])
    for q in idx: print(q['name'], q['date'], q['close'], q['ma200'], q['align'], q['hold'], q['since'], q['new'])


if __name__ == '__main__':
    main()

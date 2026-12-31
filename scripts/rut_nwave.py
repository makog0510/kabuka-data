"""ラッセル2000（指数 ^RUT）のN波動（2027-01-01、ユーザーの依頼）。
  python rut_nwave.py rows  ../out/rut_nwave.json   … 毎日：ボードの「N波動の向き」の表と同じ形の3行（rut_m・rut_w・rut_d）
  python rut_nwave.py check ../out/rut_check.json   … 検証：データの確かさ（IWMとの照合）と、【買い】のルールの成績
計算は nwave_core（ボードと同じ定義）。失敗しても前回のファイルを残す。
"""
import json, sys
import numpy as np
import pandas as pd
import yfinance as yf
from nwave_core import trend, bars, real_day, D

TFS = (('m', 'ME', '月足'), ('w', 'W-FRI', '週足'), ('d', None, '日足'))


def get(t, start='1987-01-01'):
    d = yf.download(t, start=start, auto_adjust=False, progress=False, threads=False)
    if isinstance(d.columns, pd.MultiIndex):
        d.columns = d.columns.get_level_values(0)
    d = d.rename(columns=str.lower)[['open', 'high', 'low', 'close']].astype(float).dropna()
    d = d[d.close > 0]
    d.index = pd.to_datetime(d.index).tz_localize(None)
    d = d[~d.index.duplicated(keep='last')].sort_index()
    return d


def clean(d):
    """始値・高値・安値が終値と同じ足ばかりの古い期間を除き、高値・安値を終値で補う"""
    d = d.copy()
    d['high'] = d[['high', 'close', 'open']].max(axis=1)
    d['low'] = d[['low', 'close', 'open']].min(axis=1)
    flat = (d.high == d.low).rolling(60).mean()
    ok = flat < 0.2
    if ok.any():
        d = d[d.index >= ok[ok].index[0]]
    return d


def rows_for(df, key='rut', name='ラッセル2000'):
    rows = []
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
                row['close_line'] = round(ln, 2)
            if ev.get('close'):
                row['turn_date'] = D(df.loc[:b.index[ev['i']]].index[-1])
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


def up_signals(df, tfk, start):
    """上昇への転換の合図。bottom＝前の下落への転換からの最安値。real＝次の日から126営業日、底を割らなかった。
    hold＝合図の値で買い、その足で下落に変わるまで持った損益%（売りの線の売り方）"""
    rule = {'m': 'ME', 'w': 'W-FRI'}[tfk]
    b = bars(df, rule)
    r = trend(b, close_back=(tfk == 'm'))
    ev = r['events']
    out = []
    for n, e in enumerate(ev):
        if e['to'] != '上昇' or n == 0:
            continue
        i = e['i']
        prev = ev[n - 1]['i']
        lo_start = b.index[prev - 1] if prev > 0 else df.index[0]
        if e.get('close'):
            d = df.loc[:b.index[i]].index[-1]
            px = float(df.loc[d, 'close'])
        else:
            ln = e['line']
            d = pd.Timestamp(real_day(df, b, i, lambda x: x['high'] > ln))
            px = max(float(df.loc[d, 'open']), ln)
        if d < pd.Timestamp(start):
            continue
        bottom = float(df.loc[(df.index > lo_start) & (df.index <= d), 'low'].min())
        after = df[df.index > d]
        real = None if len(after) < 126 else bool(after.iloc[:126].low.min() >= bottom)
        hold = None
        if n + 1 < len(ev):
            e2 = ev[n + 1]
            if e2.get('close'):
                d2 = df.loc[:b.index[e2['i']]].index[-1]; px2 = float(df.loc[d2, 'close'])
            else:
                ln2 = e2['line']
                d2 = pd.Timestamp(real_day(df, b, e2['i'], lambda x: x['low'] < ln2)); px2 = min(float(df.loc[d2, 'open']), ln2)
            hold = (px2 / px - 1) * 100
        out.append({'date': str(d.date()), 'close_back': bool(e.get('close')), 'px': round(px, 2), 'bottom': round(bottom, 2),
                    'real': real, 'hold%': None if hold is None else round(hold, 2)})
    return out


def summ(sig):
    s = [x for x in sig if x['real'] is not None]
    h = [x['hold%'] for x in sig if x['hold%'] is not None]
    res = {'回数': len(sig), '本物の底': f"{sum(x['real'] for x in s)}/{len(s)}",
           '本物の底%': round(sum(x['real'] for x in s) / len(s) * 100, 1) if s else None}
    if h:
        a = np.array(h)
        res.update({'持ち続けた回数': len(h), '平均%': round(float(a.mean()), 2), '勝率%': round(float((a > 0).mean() * 100), 1),
                    '利益÷損失': round(float(a[a > 0].sum() / -a[a <= 0].sum()), 2) if (a <= 0).any() else None,
                    '最大の負け%': round(float(a.min()), 2)})
    return res


def check(out):
    rut = clean(get('^RUT'))
    iwm = clean(get('IWM', '2000-01-01'))
    res = {'データ': {'RUT': {'最初': str(rut.index[0].date()), '最後': str(rut.index[-1].date()), '日数': len(rut), '最後の終値': round(float(rut.close.iloc[-1]), 2)},
                    'IWM': {'最初': str(iwm.index[0].date()), '最後': str(iwm.index[-1].date()), '日数': len(iwm)}}}
    j = pd.DataFrame({'r': rut.close, 'i': iwm.close}).dropna()
    rr = j.pct_change().dropna()
    res['データ']['IWMとの照合'] = {'重なる日数': len(j), '日々の騰落率の相関': round(float(rr.r.corr(rr.i)), 4),
                                '騰落率の差が1%を超えた日': int(((rr.r - rr.i).abs() > 0.01).sum()),
                                '比率（RUT÷IWM）の最初と最後': [round(float(j.r.iloc[0] / j.i.iloc[0]), 3), round(float(j.r.iloc[-1] / j.i.iloc[-1]), 3)]}
    # 欠けた日・おかしな足
    res['データ']['高値<安値の足'] = int((rut.high < rut.low).sum())
    res['データ']['前日比±15%超の日'] = [str(x.date()) for x in rut.close.pct_change().abs()[lambda s: s > 0.15].index]
    # 今の向き
    res['今'] = rows_for(rut)
    res['今_IWM'] = [{k: x.get(k) for k in ('id', 'trend', 'turn_date', 'line', 'n_done')} for x in rows_for(iwm, 'iwm', 'IWM')]
    # ルールの成績（ボードの4指数と同じ「2016年7月〜」と、データの最初から）
    for st in ('2016-07-01', str(rut.index[0].date())):
        key = '2016年7月〜' if st.startswith('2016') else 'データの最初から'
        res[key] = {}
        for tfk, nm in (('w', '週足'), ('m', '月足')):
            sig = up_signals(rut, tfk, st)
            res[key][nm] = summ(sig)
            if tfk == 'm':
                res[key]['月足（騙しの戻しを除く）'] = summ([x for x in sig if not x['close_back']])
                res[key]['月足（月末の終値で戻した騙しだけ）'] = summ([x for x in sig if x['close_back']])
            res[key][nm + '_一覧'] = sig
    # IWMで同じ計算（以前の見張りはIWMだった）
    res['IWM_2016年7月〜'] = {nm: summ(up_signals(iwm, tfk, '2016-07-01')) for tfk, nm in (('w', '週足'), ('m', '月足'))}
    # 週足の合図の日付がRUTとIWMで一致するか（2016年7月〜）
    a = {x['date'] for x in up_signals(rut, 'w', '2016-07-01')}
    b2 = {x['date'] for x in up_signals(iwm, 'w', '2016-07-01')}
    res['週足の合図の日付'] = {'RUTだけ': sorted(a - b2), 'IWMだけ': sorted(b2 - a), '両方': len(a & b2)}
    json.dump(res, open(out, 'w'), ensure_ascii=False, indent=1, default=str)
    print(json.dumps({k: v for k, v in res.items() if '一覧' not in str(k)}, ensure_ascii=False, indent=1, default=str)[:15000])


if __name__ == '__main__':
    mode, out = sys.argv[1], sys.argv[2]
    try:
        if mode == 'rows':
            rows = rows_for(clean(get('^RUT')))
            json.dump(rows, open(out, 'w'), ensure_ascii=False)
            print(json.dumps(rows, ensure_ascii=False))
        else:
            check(out)
    except Exception as ex:
        import traceback; traceback.print_exc()
        print('rut_nwave 失敗（前回のファイルを残す）:', ex)
        if mode != 'rows':
            sys.exit(1)

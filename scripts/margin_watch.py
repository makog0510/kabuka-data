"""毎日：ナスダック100が上昇・SOXが4%以上下落した週と、米国の信用取引残高（FINRA）の12か月高値からの減少を out/margin_watch.json に書く。
検証（2026-12-27、1994年5月〜、半年後が確定した10回）：信用残（その週の前月）が12か月高値から1割以上減っていた5回は、5回とも半年後にナスダック100が10%以上下落。減っていなかった4回は4回とも上昇。
失敗しても他の処理を止めない（前回のファイルを残す）。
"""
import io, json, sys
import pandas as pd
import requests
import yfinance as yf


def weekly(t):
    d = yf.download(t, period='2y', auto_adjust=False, progress=False, threads=False)
    if isinstance(d.columns, pd.MultiIndex):
        d.columns = d.columns.get_level_values(0)
    c = d['Close'].dropna()
    c.index = pd.to_datetime(c.index).tz_localize(None)
    return c.resample('W-FRI').last().dropna(), c.index[-1]


def margin():
    r = requests.get('https://www.finra.org/sites/default/files/2021-03/margin-statistics.xlsx',
                     headers={'User-Agent': 'Mozilla/5.0'}, timeout=60)
    r.raise_for_status()
    for df in pd.read_excel(io.BytesIO(r.content), sheet_name=None).values():
        cols = [str(c) for c in df.columns]
        dc = [c for c in cols if 'Debit' in c]
        mc = [c for c in cols if 'Month' in c or 'Year' in c or 'Date' in c]
        if dc and mc:
            s = pd.Series(pd.to_numeric(df[dc[0]], errors='coerce').values,
                          index=pd.to_datetime(df[mc[0]], errors='coerce', format='mixed')).dropna()
            s = s[~s.index.isna()].sort_index()
            s.index = s.index.to_period('M')
            return s[~s.index.duplicated()]
    raise RuntimeError('FINRAの列が見つからない')


def main(out):
    m = margin()
    dd = (m / m.rolling(12, min_periods=12).max() - 1) * 100
    n, nlast = weekly('^NDX')
    s, slast = weekly('^SOX')
    w = pd.DataFrame({'n': n, 's': s}).dropna()
    w['nr'] = w.n.pct_change() * 100
    w['sr'] = w.s.pct_change() * 100
    last_day = min(nlast, slast)
    # 終わった週だけ（金曜まで。最後の週は、最新の日が金曜か、その週の後に日付がある時だけ）
    fri = w.index[-1]
    now = pd.Timestamp.utcnow().tz_localize(None)
    if not (last_day >= fri or now >= fri + pd.Timedelta(days=1)):
        w = w.iloc[:-1]
    rows = []
    for d, r in w.tail(30).iterrows():
        pm = pd.Period(d, 'M') - 1
        v = dd.get(pm)
        rows.append({'week_end': str(d.date()), 'ndx_pct': round(float(r.nr), 2), 'sox_pct': round(float(r.sr), 2),
                     'hit': bool(r.nr > 0 and r.sr <= -4),
                     'margin_month': str(pm), 'margin_drop': None if v is None or pd.isna(v) else round(float(-v), 1)})
    hits = [x for x in rows if x['hit']]
    res = {'margin_month': str(m.index[-1]), 'margin': float(m.iloc[-1]),
           'margin_hi12': float(m.iloc[-12:].max()), 'margin_hi12_month': str(m.iloc[-12:].idxmax()),
           'margin_drop': round(float(-dd.iloc[-1]), 1), 'margin_drop_ge10': bool(-dd.iloc[-1] >= 10),
           'last_week': rows[-1] if rows else None, 'hits_26w': hits[-6:],
           'danger': bool(any(x['hit'] and (x['margin_drop'] or 0) >= 10 for x in rows[-1:])),
           'updated': pd.Timestamp.utcnow().isoformat()}
    json.dump(res, open(out, 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    try:
        main(sys.argv[1] if len(sys.argv) > 1 else '../out/margin_watch.json')
    except Exception as ex:
        print('margin_watch 失敗（前回のファイルを残す）:', ex)

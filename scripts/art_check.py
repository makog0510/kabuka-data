"""検証用（2026-12-27）：堀江氏の記事6本のうち、データで確かめられるもの。結果は out/art_check.json と表示。
A ナスダック100が上昇・SOXが4%以上下落した週と、信用残（FINRA）の12か月高値からの減少
B 日経平均の12月後半（12/15→大納会）。12/15時点で1年の高値から10%以上下げていた年かどうか
C ナスダック100の年初一括と毎月積立。前年末の月足の状態別。SOXは下落N年に「月足の上昇を確かめてから買う」
D 月足が下落のN波動の時、日足・週足・月足で上昇に変わった後、半年（126営業日）以内に最安値を割った割合
"""
import io, json, sys
import numpy as np
import pandas as pd
import requests
import yfinance as yf
from nwave_core import trend, bars

OUT = {}


def get(t, start='1960-01-01'):
    d = yf.download(t, start=start, auto_adjust=False, progress=False, threads=False)
    if isinstance(d.columns, pd.MultiIndex):
        d.columns = d.columns.get_level_values(0)
    d = d.rename(columns=str.lower)[['open', 'high', 'low', 'close']].astype(float).dropna()
    d = d[(d.close > 0)]
    # 古い時期は始値などが欠けて同値のことがある。高値・安値は終値で補う
    d['high'] = d[['high', 'close', 'open']].max(axis=1)
    d['low'] = d[['low', 'close', 'open']].min(axis=1)
    d.index = pd.to_datetime(d.index).tz_localize(None)
    print(t, d.index[0].date(), d.index[-1].date(), len(d))
    return d


def margin():
    url = 'https://www.finra.org/sites/default/files/2021-03/margin-statistics.xlsx'
    r = requests.get(url, headers={'User-Agent': 'Mozilla/5.0'}, timeout=60)
    r.raise_for_status()
    x = pd.read_excel(io.BytesIO(r.content), sheet_name=None)
    for name, df in x.items():
        cols = [str(c) for c in df.columns]
        dc = [c for c in cols if 'Debit' in c]
        mc = [c for c in cols if 'Month' in c or 'Year' in c or 'Date' in c]
        if dc and mc:
            s = pd.Series(pd.to_numeric(df[dc[0]], errors='coerce').values,
                          index=pd.to_datetime(df[mc[0]], errors='coerce', format='mixed')).dropna()
            s = s[~s.index.isna()].sort_index()
            s.index = s.index.to_period('M')
            s = s[~s.index.duplicated()]
            print('FINRA', name, s.index[0], s.index[-1], len(s))
            return s
    raise RuntimeError('FINRA列が見つからない')


def part_a(ndx, sox):
    wn, ws = bars(ndx, 'W-FRI'), bars(sox, 'W-FRI')
    w = pd.DataFrame({'n': wn.close, 'nlow': wn.low, 's': ws.close}).dropna()
    w['nr'] = w.n.pct_change() * 100
    w['sr'] = w.s.pct_change() * 100
    w['f26'] = (w.n.shift(-26) / w.n - 1) * 100
    w['mdd'] = [(w.nlow.iloc[i + 1:i + 27].min() / w.n.iloc[i] - 1) * 100 if i + 26 < len(w) else np.nan for i in range(len(w))]
    try:
        m = margin()
        hi12 = m.rolling(12, min_periods=12).max()
        dd = (m / hi12 - 1) * 100
        w['mdrop'] = [dd.get(pd.Period(d, 'M') - 1, np.nan) for d in w.index]
    except Exception as ex:
        print('FINRA失敗', ex)
        w['mdrop'] = np.nan
    w = w[w.index >= '1994-05-01']
    up = w[w.nr > 0]
    hit = up[up.sr <= -4]
    rows = []
    for d, r in hit.iterrows():
        rows.append({'週末': str(d.date()), 'NDX%': round(r.nr, 2), 'SOX%': round(r.sr, 2),
                     '半年後%': None if np.isnan(r.f26) else round(r.f26, 1),
                     '最大下落%': None if np.isnan(r.mdd) else round(r.mdd, 1),
                     '信用残減少%': None if np.isnan(r.mdrop) else round(-r.mdrop, 1)})
    done = hit.dropna(subset=['f26'])
    big = done[done.mdrop <= -10]
    small = done[done.mdrop > -10]
    base = w.dropna(subset=['f26'])
    up2 = up.dropna(subset=['f26', 'mdrop'])
    up2 = up2[up2.index >= '1998-01-01']
    m10 = up2[up2.mdrop <= -10]
    res = {'NDX上昇週': int(len(up)), 'SOXも上昇': int((up.sr > 0).sum()), '該当週': int(len(hit)), '一覧': rows,
           '確定': int(len(done)), '半年後下落': int((done.f26 < 0).sum()),
           '信用残1割以上減': {'回数': int(len(big)), '半年後-10%以下': int((big.f26 <= -10).sum())},
           '信用残1割未満減': {'回数': int(len(small)), '半年後上昇': int((small.f26 > 0).sum())},
           '全週で半年後-20%以下%': round((base.f26 <= -20).mean() * 100, 1), '全週数': int(len(base)),
           '1998以降_信用残1割減かつNDX上昇の週': int(len(m10)),
           'うちSOX-4%以下': {'週': int((m10.sr <= -4).sum()), '半年後-10%以下': int(((m10.sr <= -4) & (m10.f26 <= -10)).sum())},
           'それ以外': {'週': int((m10.sr > -4).sum()), '半年後-10%以下': int(((m10.sr > -4) & (m10.f26 <= -10)).sum())}}
    try:
        res['信用残_直近'] = {str(k): float(v) for k, v in m.tail(14).items()}
        res['信用残_直近の12か月高値からの減少%'] = round(float(-dd.iloc[-1]), 1)
    except Exception:
        pass
    OUT['A'] = res


def part_b(nk):
    c = nk.close
    rows = []
    for y in range(1966, 2027):
        cy = c[str(y)]
        if cy.empty:
            continue
        s = cy[cy.index <= f'{y}-12-15']
        if s.empty or cy.index[-1].month != 12:
            continue
        d15 = s.index[-1]
        end = cy.index[-1]
        win = c[(c.index > d15 - pd.Timedelta(days=365)) & (c.index <= d15)]
        dd = (c[d15] / win.max() - 1) * 100
        s25 = cy[cy.index < f'{y}-12-25']
        r = {'年': y, '高値から%': round(dd, 1), '後半%': round((c[end] / c[d15] - 1) * 100, 2),
             '大納会': str(end.date())}
        if len(s25):
            r['12/25から%'] = round((c[end] / c[s25.index[-1]] - 1) * 100, 2)
        rows.append(r)
    df = pd.DataFrame(rows)
    fin = df[df.年 <= 2025]
    dn = fin[fin['高値から%'] <= -10]
    ot = fin[fin['高値から%'] > -10]
    OUT['B'] = {'年数': int(len(fin)), '後半上昇': int((fin['後半%'] > 0).sum()),
                '下げていた年': {'年数': int(len(dn)), '上昇': int((dn['後半%'] > 0).sum()), '中央値': round(float(dn['後半%'].median()), 2)},
                'それ以外': {'年数': int(len(ot)), '上昇': int((ot['後半%'] > 0).sum()), '中央値': round(float(ot['後半%'].median()), 2)},
                '2026': rows[-1] if rows and rows[-1]['年'] == 2026 else None}


def mstate_at(mb, upto):
    sub = mb[mb.index <= upto]
    if len(sub) < 13:
        return None, None
    r = trend(sub, close_back=True)
    if r['trend'] == '下落':
        return ('下落N' if r.get('n_done') else '下落だけ'), r
    return r['trend'], r


def month_up_events(df):
    mb = bars(df, 'ME')
    full = trend(mb, close_back=True)
    ups = []
    for e in full['events']:
        if e['to'] != '上昇' or e.get('close'):
            continue
        i = e['i']
        lo = mb.index[i - 1] if i > 0 else df.index[0] - pd.Timedelta(days=1)
        seg = df[(df.index > lo) & (df.index <= mb.index[i])]
        h = seg[seg['high'] > e['line']]
        ups.append((h.index[0] if len(h) else mb.index[i], e['line']))
    return ups


def part_c(ndx, sox):
    res = {}
    for name, df in (('NDX', ndx), ('SOX', sox)):
        mb = bars(df, 'ME')
        ups = month_up_events(df)
        rows = []
        for y in range(df.index[0].year + 2, 2027):
            cy = df.loc[str(y)] if str(y) in df.index.year.astype(str) else df.iloc[0:0]
            if len(cy) < 200:
                continue
            st, _ = mstate_at(mb, pd.Timestamp(f'{y - 1}-12-31'))
            if st is None:
                continue
            p0 = cy.close.iloc[0]
            pe = cy.close.iloc[-1]
            lump = (pe / p0 - 1) * 100
            firsts = cy.groupby(cy.index.month).head(1).close
            dca = (pe * (1 / firsts).mean() - 1) * 100
            dmin = (cy.low.min() / p0 - 1) * 100
            r = {'年': y, '前年末': st, '一括%': round(lump, 1), '積立%': round(dca, 1), '途中の最大下落%': round(dmin, 1)}
            u = [d for d, _ in ups if d.year == y]
            if u:
                bd = u[0]
                bp = cy.loc[cy.index >= bd].close.iloc[0]
                r['月足上昇確認日'] = str(bd.date())
                r['確認後に一括%'] = round((pe / bp - 1) * 100, 1)
                r['確認後の最大下落%'] = round((cy.loc[cy.index > bd].low.min() / bp - 1) * 100, 1)
            rows.append(r)
        d = pd.DataFrame(rows)
        summ = {}
        for st, g in d[d.年 <= 2025].groupby('前年末'):
            summ[st] = {'年数': int(len(g)), '一括マイナス': int((g['一括%'] < 0).sum()),
                        '一括>積立': int((g['一括%'] > g['積立%']).sum()),
                        '一括平均%': round(float(g['一括%'].mean()), 1)}
        res[name] = {'状態別': summ, '下落Nの年': [r for r in rows if r['前年末'] == '下落N'],
                     '2026': rows[-1] if rows and rows[-1]['年'] == 2026 else None,
                     '一括>積立_全体': f"{int((d[d.年<=2025]['一括%'] > d[d.年<=2025]['積立%']).sum())}/{int((d.年<=2025).sum())}"}
        # 今の月足の状態（11月末まで・12月の途中を含む）
        st11, r11 = mstate_at(mb, pd.Timestamp('2026-11-30'))
        stn, rn = mstate_at(mb, mb.index[-1])
        res[name]['今'] = {'11月末': st11, '最新(12月途中)': stn, '線': rn.get('line') if rn else None, '線の種類': rn.get('line_kind') if rn else None}
    OUT['C'] = res


def part_d(name, df, start='1990-01-01'):
    mb = bars(df, 'ME')
    full = trend(mb, close_back=True)
    downs = [mb.index[e['i']] for e in full['events'] if e['to'] == '下落']
    st_cache = {}

    def state_before(d):
        pm = (d.to_period('M') - 1).to_timestamp('M')
        if pm not in st_cache:
            st_cache[pm] = mstate_at(mb, pm)[0]
        return st_cache[pm], pm

    ev = []
    for tf, rule in (('日足', None), ('週足', 'W-FRI')):
        b = bars(df, rule) if rule else df
        r = trend(b, close_back=False)
        for e in r['events']:
            if e['to'] != '上昇':
                continue
            d = b.index[e['i']]
            if rule:   # 週足は、その週で線を超えた日
                seg = df[(df.index > d - pd.Timedelta(days=7)) & (df.index <= d)]
                h = seg[seg.high > e['line']]
                d = h.index[0] if len(h) else seg.index[-1]
            ev.append((tf, d))
    for d, _ in month_up_events(df):
        ev.append(('月足', d))
    rows = []
    for tf, d in ev:
        if d < pd.Timestamp(start):
            continue
        st, pm = state_before(d)
        if st != '下落N':
            continue
        md = [x for x in downs if x <= pm]
        if not md:
            continue
        ps = md[-1].to_period('M').to_timestamp()
        bottom = df.loc[ps:d, 'low'].min()
        after = df[df.index > d]
        if len(after) < 126:
            rows.append({'tf': tf, 'date': str(d.date()), 'b126': None})
            continue
        w = after.iloc[:126]
        b126 = bool((w.low < bottom).any())
        cd = df.loc[:d].close.iloc[-1]
        rows.append({'tf': tf, 'date': str(d.date()), 'b126': b126, 'dist%': round((cd / bottom - 1) * 100, 1)})
    x = pd.DataFrame(rows)
    res = {}
    for tf in ('日足', '週足', '月足'):
        g = x[(x.tf == tf) & x.b126.notna()] if len(x) else x
        if len(g) == 0:
            res[tf] = {'回数': 0}
            continue
        res[tf] = {'回数': int(len(g)), '半年以内に安値割れ': int(g.b126.astype(bool).sum()),
                   '割合%': round(g.b126.astype(bool).mean() * 100, 1),
                   '底からの距離中央値%': round(float(g['dist%'].median()), 1)}
    res['月足の日付'] = [r for r in rows if r['tf'] == '月足']
    res['未確定'] = [r for r in rows if r['b126'] is None]
    OUT.setdefault('D', {})[name] = res


if __name__ == '__main__' and len(sys.argv) > 1 and sys.argv[1] == 'c':
    OUT = json.load(open('../out/art_check.json'))
    part_c(get('^NDX'), get('^SOX'))
    json.dump(OUT, open('../out/art_check.json', 'w'), ensure_ascii=False, indent=1, default=str)
    print(json.dumps(OUT['C'], ensure_ascii=False, indent=1, default=str))
elif __name__ == '__main__':
    ndx = get('^NDX'); sox = get('^SOX'); nk = get('^N225')
    for f in (lambda: part_a(ndx, sox), lambda: part_b(nk), lambda: part_c(ndx, sox)):
        try:
            f()
        except Exception as ex:
            import traceback; traceback.print_exc()
    for name, t, st in (('金', 'GC=F', '2000-01-01'), ('銀', 'SI=F', '2000-01-01'), ('SOX', '^SOX', '1994-01-01'),
                        ('NDX', '^NDX', '1986-01-01'), ('SPX', '^GSPC', '1960-01-01'), ('日経', '^N225', '1966-01-01')):
        try:
            df = {'^SOX': sox, '^NDX': ndx, '^N225': nk}.get(t)
            if df is None:
                df = get(t)
            part_d(name, df, start=st)
        except Exception:
            import traceback; traceback.print_exc()
    json.dump(OUT, open('../out/art_check.json', 'w'), ensure_ascii=False, indent=1, default=str)
    print(json.dumps(OUT, ensure_ascii=False, indent=1, default=str)[:20000])

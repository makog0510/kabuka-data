"""検証用：インバース（−1倍）ETFの目減り。^RUT の日々の騰落から−1倍を毎日つくり直した値と、実際の RWM（ProShares Short Russell2000）を比べる。"""
import json
import numpy as np
import pandas as pd
import yfinance as yf


def close(t, start):
    d = yf.download(t, start=start, auto_adjust=True, progress=False, threads=False)
    if isinstance(d.columns, pd.MultiIndex):
        d.columns = d.columns.get_level_values(0)
    c = d['Close'].dropna(); c.index = pd.to_datetime(c.index).tz_localize(None)
    return c


rut = close('^RUT', '1990-01-01')
rwm = close('RWM', '2007-01-01')
r = rut.pct_change().dropna()
res = {}
# 理論上の目減り（費用なし）：毎日−1倍にした時の1日あたりの差（対数で）。log(1-r) と -log(1+r) の差
gap = np.log(1 - r) + np.log(1 + r)
for name, a, b in (('直近1年', '2026-01-01', '2026-12-31'), ('2025年', '2025-01-01', '2025-12-31'), ('2020年（コロナ）', '2020-01-01', '2020-12-31'), ('2008年（リーマン）', '2008-01-01', '2008-12-31'), ('1990年〜全体', '1990-01-01', '2026-12-31')):
    g = gap[a:b]; rr = r[a:b]
    res[name] = {'日数': int(len(g)), '1日の値動きの大きさ%': round(float(rr.std() * 100), 2),
                 '値動きによる目減り_1日%': round(float(-g.mean() * 100), 4),
                 '値動きによる目減り_1年%': round(float((1 - np.exp(g.sum() / len(g) * 252)) * 100), 1)}
# 実際の RWM：指数の−1倍の理想と比べた差（費用・金利・値動きの目減りを全部含む）
j = pd.DataFrame({'rut': rut, 'rwm': rwm}).dropna()
for name, a, b in (('直近1年', '2026-01-01', '2026-12-31'), ('2025年', '2025-01-01', '2025-12-31'), ('2020年', '2020-01-01', '2020-12-31')):
    s = j[a:b]
    if len(s) < 50: continue
    ideal_simple = -(s.rut.iloc[-1] / s.rut.iloc[0] - 1) * 100        # 期間の指数の下げ×−1（単純）
    act = (s.rwm.iloc[-1] / s.rwm.iloc[0] - 1) * 100
    daily = (1 - s.rut.pct_change().fillna(0)).prod() * 100 - 100   # 毎日−1倍（費用なし）
    res['RWM_' + name] = {'指数の騰落%': round(float((s.rut.iloc[-1] / s.rut.iloc[0] - 1) * 100), 1),
                          '単純な−1倍%': round(float(ideal_simple), 1), '毎日−1倍（費用なし）%': round(float(daily), 1),
                          '実際のRWM%': round(float(act), 1)}
json.dump(res, open('../out/inv_decay.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps(res, ensure_ascii=False, indent=1))

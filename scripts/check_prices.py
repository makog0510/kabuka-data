"""確認用：保存した株価に異常がないかを調べて、記録（ログ）に出すだけ。"""
import pandas as pd
for key in ('nk', 'sp'):
    px = pd.read_csv(f'prices/{key}.csv.gz', parse_dates=['date']).sort_values(['ticker', 'date'])
    px['chg'] = px.groupby('ticker')['close'].pct_change()
    print(f'== {key} 銘柄', px.ticker.nunique(), '期間', px.date.min().date(), '〜', px.date.max().date())
    for d in ('2025-12-10', '2024-08-05', '2020-03-16'):
        x = px[px.date == d]['chg']
        print(d, '値上がり', int((x > 0).sum()), '値下がり', int((x < 0).sum()), '変わらず', int((x == 0).sum()))
    big = px[(px.chg.abs() > 0.35)]
    print('1日で35%以上動いた日（データの誤りの疑い）:', len(big))
    print(big[['ticker', 'date', 'close', 'chg']].tail(30).to_string())
    bad = px[(px.high < px.low) | (px.close > px.high * 1.001) | (px.close < px.low * 0.999)]
    print('高値・安値の矛盾:', len(bad))
    n = px.groupby('ticker').date.min()
    print('2016年より後から始まる銘柄:', int((n > '2016-01-31').sum()))
    for t in (['8035.T', '7203.T', '9984.T', '6857.T'] if key == 'nk' else ['NVDA', 'AAPL']):
        print(t); print(px[px.ticker == t][['date', 'open', 'high', 'low', 'close']].tail(3).to_string(index=False))
        print(px[(px.ticker == t) & (px.date.between('2025-12-03', '2025-12-10'))][['date', 'close']].to_string(index=False))

"""指数の日足を取って prices/ix.csv.gz に保存する（GitHub Actions の中で動かす）。"""
import os
import pandas as pd
import yfinance as yf
os.makedirs('prices', exist_ok=True)
IX = ['^N225', '^GSPC', '^NDX', '^SOX', '^RUT', '1306.T']      # 1306.T = TOPIX連動ETF
parts = []
for t in IX:
    d = yf.download(t, start='1985-01-01', auto_adjust=False, actions=False, progress=False)
    if isinstance(d.columns, pd.MultiIndex):
        d.columns = d.columns.get_level_values(0)
    d = d[['Open', 'High', 'Low', 'Close']].dropna()
    d.columns = ['open', 'high', 'low', 'close']; d.index = pd.to_datetime(d.index).tz_localize(None).normalize(); d.index.name = 'date'
    d = d.reset_index(); d.insert(0, 'ticker', t); parts.append(d)
    print(t, len(d), d['date'].min(), d['date'].max(), d['close'].iloc[-1] if len(d) else None)
a = pd.concat(parts, ignore_index=True)
if a['ticker'].nunique() < 4:
    raise SystemExit('指数のデータが足りない')
a.to_csv('prices/ix.csv.gz', index=False, float_format='%.4f', compression='gzip')

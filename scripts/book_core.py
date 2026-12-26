"""『株ドリル』（元機関投資家トレーダー堀江）の売買ルールを数式にした共通部品。
買いの条件（147ページ）：株価 > 25日線 > 75日線 > 200日線 の並びで、直近の高値を超えた時。
売りの条件（147・66ページ）：前の足の安値割れ、25日線割れ、200日線割れ など。
計算はすべて、その日の取引が終わった時点で分かっている値だけを使う（先の値は使わない）。
"""
import numpy as np
import pandas as pd


def clean(d):
    df = d.set_index('date')[['open', 'high', 'low', 'close']].astype(float).dropna()
    df = df[(df['high'] >= df['low']) & (df['close'] > 0) & (df['open'] > 0)]
    return df[~df.index.duplicated(keep='last')].sort_index()


def prev_week_low(df):
    """その日から見て「前の週」の安値。"""
    wk = df.index.to_period('W-FRI')
    lows = df['low'].groupby(wk).min().shift(1)
    return pd.Series(lows.reindex(wk).values, index=df.index)


def indicators(df):
    x = df.copy()
    c = x['close']
    for n in (25, 75, 200):
        x[f'ma{n}'] = c.rolling(n).mean()
    x['up200'] = x['ma200'] > x['ma200'].shift(20)                       # 200日線が上向き
    x['align'] = (c > x['ma25']) & (x['ma25'] > x['ma75']) & (x['ma75'] > x['ma200'])   # 強い並び
    for n in (20, 60, 250):
        x[f'hh{n}'] = x['high'].shift(1).rolling(n).max()                 # 前日までのn日間の高値
    x['hhall'] = x['high'].shift(1).cummax()                              # 手元のデータの中の最高値
    body = (c / x['open'] - 1)
    x['big'] = (body > 0) & (body >= 1.5 * body.abs().shift(1).rolling(20).mean()) & \
               ((x['high'] - c) <= 0.35 * (x['high'] - x['low']))         # 大陽線（実体が普段の1.5倍以上・上ヒゲが短い）
    x['pwl'] = prev_week_low(x)
    return x

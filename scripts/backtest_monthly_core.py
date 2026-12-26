import pandas as pd
def prev_state(st, days):
    s = pd.Series(st); s.index = pd.PeriodIndex(s.index, freq='M') + 1          # 前の月末の状態を、その月に使う
    s = s.reindex(pd.period_range(s.index.min(), pd.Period(days[-1], 'M'))).ffill()
    return pd.Series(s.reindex(days.to_period('M')).values, index=days)


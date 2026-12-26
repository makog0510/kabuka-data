"""『株ドリル』の売買ルールの検証（手動のみ）。結果は out/book/backtest.json。
・買い＝終値で高値を超えた翌営業日の始値。売り＝売りの線を割った日の「線の値」（始値が線より下なら始値）、
  終値で判定する売り方は翌営業日の始値。
・売買の費用として往復0.2%を引く。
・ルール選びは2016〜2021年だけで行い、2022年以降は「答え合わせ」に使う。
・今の構成銘柄を使うので、成績は実際より良く出る（途中で除外・倒産した銘柄が入っていない）。
  そのため、同じ日に全銘柄を平均的に持った場合との差（超過）も出す。
"""
import json, os, sys
import numpy as np
import pandas as pd
from book_core import clean, indicators

COST = 0.002
SPLIT = np.datetime64('2022-01-01')
BEGIN = np.datetime64('2016-01-01')


def next_true(flag):
    """flag[j] が True になる、j>=i の最初の位置（無ければ -1）"""
    n = len(flag); out = np.full(n + 1, -1)
    for i in range(n - 1, -1, -1):
        out[i] = i if flag[i] else out[i + 1]
    return out


def load(key):
    px = pd.read_csv(f'../prices/{key}.csv.gz', parse_dates=['date'])
    return {t: clean(d) for t, d in px.groupby('ticker')}


def portfolio(pre, xn, hh, al, mk, slots=10, seed=0, begin=BEGIN):
    """資金を slots 等分して、合図が出た順に買う（同じ日に多い時はくじ引き）。日ごとの資産の動きを出す。"""
    rng = np.random.default_rng(seed); ev = {}
    for t, (x, ex, e, mok) in pre.items():
        s = (x['close'] > x[hh]).values & x['ma200'].notna().values
        if al: s &= x['align'].values
        if mk: s &= mok
        dt = x.index.values
        for i in np.flatnonzero(s):
            if i + 1 < len(x) and dt[i + 1] >= begin:
                ev.setdefault(dt[i + 1], []).append((t, i + 1))
    days = np.unique(np.concatenate([x.index.values for x, *_ in pre.values()])); days = days[days >= begin]
    pos = {t: {d: k for k, d in enumerate(x.index.values)} for t, (x, *_) in pre.items()}
    cash, hold, eq, tr = 1.0, {}, [], []
    for d in days:
        for t in list(hold):
            q, b, j, p = hold[t]
            if j >= 0 and pre[t][0].index.values[j] == d:
                cash += q * p * (1 - COST / 2); tr.append(p / pre[t][0]['open'].values[b] - 1 - COST); del hold[t]
        val = cash + sum(q * pre[t][0]['close'].values[max(pos[t].get(d, -1), 0)] if d in pos[t] else q * lastp.get(t, 0) for t, (q, *_ ) in hold.items())
        c = [z for z in ev.get(d, []) if z[0] not in hold]
        rng.shuffle(c)
        for t, b in c[:slots - len(hold)]:
            b = int(b); x, ex, *_ = pre[t]; o = x['open'].values[b]; amt = min(cash, val / slots)
            if amt <= 0: break
            nx, price = ex[xn]; j = nx[b + 1] if b + 1 < len(x) else -1
            hold[t] = (amt * (1 - COST / 2) / o, b, j, price[j] if j >= 0 else None); cash -= amt
        lastp = {t: pre[t][0]['close'].values[pos[t][d]] if d in pos[t] else (eq and lastp.get(t, 0)) for t in hold}
        eq.append(cash + sum(q * lastp[t] for t, (q, *_ ) in hold.items()))
    e = pd.Series(eq, index=pd.to_datetime(days)); r = np.array(tr)
    return {'年率%': round((e.iloc[-1] ** (365.25 / (e.index[-1] - e.index[0]).days) - 1) * 100, 1),
            '最大の落ち込み%': round((e / e.cummax() - 1).min() * 100, 1), '売買回数': len(r), 'PF': round(r[r > 0].sum() / -r[r <= 0].sum(), 2),
            '年別%': {str(y): round(v * 100, 1) for y, v in (e.groupby(e.index.year).last() / e.groupby(e.index.year).last().shift(1).fillna(1) - 1).items()}}


def run(key):
    ser = {t: d for t, d in load(key).items() if len(d) > 300}
    close = pd.DataFrame({t: d['close'] for t, d in ser.items()}).sort_index()
    close = close[close.notna().mean(axis=1) >= 0.4]                          # 大半の銘柄に値がある日だけ
    ew = (1 + close.pct_change(fill_method=None).clip(-0.5, 1).mean(axis=1).fillna(0)).cumprod()       # 全銘柄の平均
    ix = pd.read_csv('../prices/ix.csv.gz', parse_dates=['date'])          # 地合い＝日経平均／S&P500 が200日線の上（毎日の判定と同じ）
    ixc = ix[ix.ticker == {'nk': '^N225', 'sp': '^GSPC'}[key]].set_index('date')['close']
    mkt_ok = (ixc > ixc.rolling(200).mean()).reindex(close.index).ffill()
    pre = {}
    for t, d in ser.items():
        x = indicators(d); n = len(x)
        o, l, c = x['open'].values, x['low'].values, x['close'].values
        ex = {}
        for name, line in (('前日の安値', x['low'].shift(1).values), ('前の週の安値', x['pwl'].values)):
            hit = l < line
            ex[name] = (next_true(hit), np.minimum(o, line))
        for name, col in (('25日線', 'ma25'), ('75日線', 'ma75'), ('200日線', 'ma200')):
            f = np.r_[False, (c < x[col].values)[:-1]]                       # 前日の終値で割った → 今日の始値で売る
            ex[name] = (next_true(f), o)
        pre[t] = (x, ex, ew.reindex(x.index).ffill().values, mkt_ok.reindex(x.index).fillna(False).astype(bool).values)
    res = []
    for hh in ('hh20', 'hh60', 'hh250', 'hhall'):
        for al in (False, True):
            for mk in (False, True):
                for big in (False, True):
                    sig = {}
                    for t, (x, ex, e, mok) in pre.items():
                        s = (x['close'] > x[hh]).values & x['ma200'].notna().values
                        if al: s &= x['align'].values
                        if mk: s &= mok
                        if big: s &= x['big'].values
                        sig[t] = np.flatnonzero(s)
                    for xn in ('前日の安値', '前の週の安値', '25日線', '75日線', '200日線'):
                        R = []
                        for t, idx in sig.items():
                            x, ex, e, mok = pre[t]
                            o, c, dt = x['open'].values, x['close'].values, x.index.values
                            nx, price = ex[xn]; n = len(x); free = -1
                            for i in idx:
                                b = i + 1
                                if b >= n or b <= free or dt[b] < BEGIN:
                                    continue
                                j = nx[b + 1] if b + 1 <= n - 1 else -1      # 売りの判定は買った翌日から
                                if j < 0:
                                    j2, p, op = n - 1, c[-1], True
                                else:
                                    j2, p, op = j, price[j], False
                                R.append((dt[b], p / o[b] - 1 - COST, e[j2] / e[i] - 1, j2 - b, op))
                                free = j2
                        a = pd.DataFrame(R, columns=['d', 'r', 'm', 'n', 'open'])
                        row = {'高値': hh, '並び': al, '地合い': mk, '大陽線': big, '売り方': xn}
                        for lab, z in (('選', a[a.d < SPLIT]), ('答', a[a.d >= SPLIT])):
                            if len(z) < 30:
                                continue
                            g, q = z.r[z.r > 0].sum(), -z.r[z.r <= 0].sum()
                            top = z.r.sort_values(ascending=False)
                            cut = top.iloc[max(1, len(top) // 100):]            # 大当たり上位1%を除く
                            row.update({f'{lab}_回数': len(z), f'{lab}_勝率': round((z.r > 0).mean() * 100, 1),
                                        f'{lab}_平均': round(z.r.mean() * 100, 2), f'{lab}_PF': round(g / q, 2),
                                        f'{lab}_PF大当たり除く': round(cut[cut > 0].sum() / -cut[cut <= 0].sum(), 2),
                                        f'{lab}_超過': round((z.r - z.m).mean() * 100, 2), f'{lab}_日数': round(z.n.mean(), 1),
                                        f'{lab}_最悪': round(z.r.min() * 100, 1),
                                        f'{lab}_年別': {str(y): round(v * 100, 2) for y, v in z.groupby(z.d.dt.year).r.mean().items()}})
                        res.append(row)
    pf = {}
    for xn in ('前の週の安値', '25日線', '75日線', '200日線'):
        z = [portfolio(pre, xn, 'hh60', True, True, seed=k) for k in range(5)]
        pf[xn] = {k: float(np.median([q[k] for q in z])) for k in ('年率%', '最大の落ち込み%', '売買回数', 'PF')} | {'年別%': z[0]['年別%']}
    b = ew[ew.index >= pd.Timestamp(BEGIN)]
    pf['全銘柄を平均で持ち続け'] = {'年率%': round(((b.iloc[-1] / b.iloc[0]) ** (365.25 / (b.index[-1] - b.index[0]).days) - 1) * 100, 1), '最大の落ち込み%': round((b / b.cummax() - 1).min() * 100, 1)}
    print(key, json.dumps(pf, ensure_ascii=False, indent=0))
    return res, pf


def index_test():
    """指数：①並び＋60日高値で買い、75日線・200日線割れで売り ②前年の高値超えで買い、前年の安値割れで売り（98ページ） ③200日線の上だけ持つ"""
    p = '../prices/ix.csv.gz'
    if not os.path.exists(p):
        return {}
    out = {}
    for t, d in pd.read_csv(p, parse_dates=['date']).groupby('ticker'):
        x = indicators(clean(d)); c = x['close'].values; r = np.r_[0, c[1:] / c[:-1] - 1]
        yr = x.index.year; yh = pd.Series(yr, index=x.index).map(x['high'].groupby(yr).max().shift(1)); yl = pd.Series(yr, index=x.index).map(x['low'].groupby(yr).min().shift(1))
        def hold(buy, sell):
            h = np.zeros(len(c), bool); on = False
            for i in range(len(c)):
                h[i] = on
                if not on and buy[i]: on = True
                elif on and sell[i]: on = False
            return h
        rules = {'並び＋60日高値→75日線割れ': hold((x['align'] & (x['close'] > x['hh60'])).values, (x['close'] < x['ma75']).values),
                 '並び＋60日高値→200日線割れ': hold((x['align'] & (x['close'] > x['hh60'])).values, (x['close'] < x['ma200']).values),
                 '前年の高値超え→前年の安値割れ': hold((x['close'] > yh).values, (x['close'] < yl).values),
                 '200日線の上だけ': hold((x['close'] > x['ma200']).values, (x['close'] < x['ma200']).values),
                 'ずっと持つ': np.ones(len(c), bool)}
        out[t] = {'始まり': str(x.index[260].date())}
        yrs = (x.index[-1] - x.index[260]).days / 365.25
        for k, h in rules.items():
            g = np.where(h, r, 0)[260:]; sw = np.abs(np.diff(h[260:].astype(int))).sum(); e = np.cumprod(1 + g)
            out[t][k] = {'年率%': round(((e[-1] * (1 - COST / 2) ** sw) ** (1 / yrs) - 1) * 100, 1), '最大の落ち込み%': round((e / np.maximum.accumulate(e) - 1).min() * 100, 1), '売買': int(sw), '持っていた割合%': round(h[260:].mean() * 100)}
    print(json.dumps(out, ensure_ascii=False, indent=0))
    return out


if __name__ == '__main__':
    os.makedirs('../out/book', exist_ok=True)
    out = {}
    for key in ('nk', 'sp'):
        if not os.path.exists(f'../prices/{key}.csv.gz'):
            continue
        out[key], out[key + '_pf'] = run(key)
        t = pd.DataFrame(out[key])
        cols = ['高値', '並び', '地合い', '大陽線', '売り方', '選_回数', '選_勝率', '選_PF', '選_超過', '答_回数', '答_勝率', '答_平均', '答_PF', '答_PF大当たり除く', '答_超過', '答_日数']
        pd.set_option('display.width', 250, 'display.max_rows', 400, 'display.max_columns', 40)
        print(key); print(t.sort_values('選_PF', ascending=False)[cols].head(30).to_string())
        print(t[t['並び'] & t['地合い'] & ~t['大陽線']][cols].to_string())
    out['ix'] = index_test()
    json.dump(out, open('../out/book/backtest.json', 'w'), ensure_ascii=False)

"""日経225とS&P500の構成銘柄の日足（始値・高値・安値・終値）を取って prices/ に保存する。
GitHub Actions の中で動かす。前回分（キャッシュ）があれば、最近の分だけ取り直してつなぐ。
株式分割などで過去の値が変わった銘柄は、全期間を取り直す。
"""
import io, json, os, re, sys, time
import pandas as pd
import requests
import yfinance as yf

START = '2015-01-01'
UA = {'User-Agent': 'Mozilla/5.0 (kabuka-data; daily N-wave check)'}
os.makedirs('prices', exist_ok=True)
os.makedirs('out', exist_ok=True)


def nk225():
    html = requests.get('https://indexes.nikkei.co.jp/nkave/index/component?idx=nk225', headers=UA, timeout=60).text
    rows = re.findall(r'scode=([0-9A-Z]{4})[^>]*>\s*([^<]+?)\s*</a>', html)
    seen, out = set(), []
    for code, name in rows:
        if code not in seen:
            seen.add(code); out.append({'code': code, 'yf': code + '.T', 'name': name})
    if not 220 <= len(out) <= 230:
        raise SystemExit(f'日経225の銘柄数がおかしい: {len(out)}')
    return out


def sp500():
    out = []
    try:
        html = requests.get('https://en.wikipedia.org/wiki/List_of_S%26P_500_companies', headers=UA, timeout=60).text
        t = pd.read_html(io.StringIO(html), attrs={'id': 'constituents'})[0]
        for _, r in t.iterrows():
            s = str(r['Symbol']).strip()
            out.append({'code': s, 'yf': s.replace('.', '-'), 'name': str(r['Security']).strip(), 'sector': str(r['GICS Sector']).strip()})
        src = 'wikipedia'
    except Exception as e:
        print('Wikipedia から取れないので予備の一覧を使う:', e)
        t = pd.read_csv('https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv')
        for _, r in t.iterrows():
            s = str(r['Symbol']).strip()
            out.append({'code': s, 'yf': s.replace('.', '-'), 'name': str(r['Security']).strip(), 'sector': str(r['GICS Sector']).strip()})
        src = 'datasets'
    if not 495 <= len(out) <= 510:
        raise SystemExit(f'S&P500の銘柄数がおかしい: {len(out)}')
    print('S&P500 一覧:', src, len(out))
    return out


def dl(tickers, start):
    """まとめて取る。取れなかった銘柄は1つずつ取り直す。"""
    frames = {}
    for i in range(0, len(tickers), 80):
        chunk = tickers[i:i + 80]
        for attempt in range(3):
            try:
                d = yf.download(chunk, start=start, auto_adjust=False, actions=False, group_by='ticker',
                                threads=True, progress=False)
                break
            except Exception as e:
                print('取得失敗、やり直し', e); time.sleep(10 * (attempt + 1))
        else:
            continue
        for t in chunk:
            try:
                x = d[t] if len(chunk) > 1 else d
                x = x[['Open', 'High', 'Low', 'Close']].dropna()
                if len(x):
                    frames[t] = x
            except KeyError:
                pass
        time.sleep(2)
    miss = [t for t in tickers if t not in frames]
    for t in miss:
        try:
            x = yf.download(t, start=start, auto_adjust=False, actions=False, progress=False)
            if isinstance(x.columns, pd.MultiIndex):
                x.columns = x.columns.get_level_values(0)
            x = x[['Open', 'High', 'Low', 'Close']].dropna()
            if len(x):
                frames[t] = x
        except Exception as e:
            print('1銘柄の取得失敗', t, e)
        time.sleep(1)
    return frames


def to_long(frames):
    parts = []
    for t, x in frames.items():
        y = x.copy(); y.columns = ['open', 'high', 'low', 'close']
        y.index = pd.to_datetime(y.index).tz_localize(None).normalize(); y.index.name = 'date'
        y = y.reset_index(); y.insert(0, 'ticker', t)
        parts.append(y)
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=['ticker', 'date', 'open', 'high', 'low', 'close'])


def update(key, members):
    path = f'prices/{key}.csv.gz'
    tickers = [m['yf'] for m in members]
    old = pd.read_csv(path, parse_dates=['date']) if os.path.exists(path) else None
    if old is None or old.empty:
        new = to_long(dl(tickers, START))
        full_redo = []
    else:
        last = old['date'].max()
        recent = to_long(dl(tickers, (last - pd.Timedelta(days=20)).strftime('%Y-%m-%d')))
        # 重なる日の終値が2%以上ずれていたら、分割などで過去の値が変わったとみて全期間を取り直す
        m = recent.merge(old, on=['ticker', 'date'], suffixes=('', '_o'))
        m['diff'] = (m['close'] / m['close_o'] - 1).abs()
        full_redo = sorted(set(m.loc[m['diff'] > 0.02, 'ticker']) | (set(tickers) - set(old['ticker'])))
        keep = old[~old['ticker'].isin(full_redo) & old['ticker'].isin(tickers)]
        keep = keep[~keep.set_index(['ticker', 'date']).index.isin(recent.set_index(['ticker', 'date']).index)]
        new = pd.concat([keep, recent[~recent['ticker'].isin(full_redo)]], ignore_index=True)
        if full_redo:
            print(key, '全期間を取り直す銘柄:', full_redo)
            new = pd.concat([new, to_long(dl(full_redo, START))], ignore_index=True)
    new = new.drop_duplicates(['ticker', 'date'], keep='last').sort_values(['ticker', 'date'])
    new.to_csv(path, index=False, float_format='%.4f', compression='gzip')
    got = set(new['ticker'])
    lack = [t for t in tickers if t not in got]
    print(key, '銘柄', len(got), '/', len(tickers), '行', len(new), '最終日', new['date'].max(), '欠け', lack)
    return {'n': len(tickers), 'got': len(got), 'missing': lack, 'last': str(new['date'].max())[:10], 'redo': full_redo}


if __name__ == '__main__':
    lists = {'nk': nk225(), 'sp': sp500()}
    json.dump(lists, open('out/members.json', 'w'), ensure_ascii=False)
    info = {k: update(k, v) for k, v in lists.items()}
    json.dump(info, open('out/fetch_info.json', 'w'), ensure_ascii=False)

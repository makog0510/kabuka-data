"""ページに載せるデータ data.json を作る。使い方: python3 build_page.py <売上加速ボードのranking.json または -> <出力フォルダ>
通知に使う要約 notice.json も作る。"""
import json, os, sys
B = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'out', 'book')
rank, dst = sys.argv[1], sys.argv[2]
os.makedirs(dst, exist_ok=True)
s = json.load(open(f'{B}/signals.json')); ch = json.load(open(f'{B}/charts.json'))
acc = {}
if rank != '-':
    t = open(rank, encoding='utf-8').read(); i = min(k for k in (t.find('{"rows"'), t.find('[{')) if k >= 0)
    r = json.JSONDecoder().raw_decode(t[i:])[0]; r = r['rows'] if isinstance(r, dict) else r
    for x in r:
        acc[('nk_' if x['market'] == 'jp' else 'sp_') + str(x['ticker'])] = x
def deco(q):
    i = q['id']; a = acc.get(i) or (acc.get('sp_FOXA') if i == 'sp_FOX' else None) or (acc.get('sp_GOOGL') if i == 'sp_GOOG' else None)
    if a:
        q['jp'] = a.get('name_jp') or q['name']
        q['acc'] = {'s': a.get('status'), 'y0': a.get('y0'), 'y1': a.get('y1'), 'q': a.get('latest_label'), 'flag': a.get('flag') or ''}
    q['label'] = q['name'] if q.get('mkt') == 'nk' or not q.get('jp') else q['jp']
for m in s['market'].values():
    for k in ('buy', 'ready', 'recent', 'sell'):
        for q in m[k]: deco(q)
for q in s['log']: deco(q)
s['charts'] = ch
json.dump(s, open(f'{dst}/data.json', 'w'), ensure_ascii=False, separators=(',', ':'))
keep = ('id', 'code', 'label', 'date', 'close', 'ma200', 'gap200', 'big', 'newhigh', 'acc', 'sector', 'sec_lv', 'sec_m3', 'month', 'caution', 'earn', 'earn_days', 'buy', 'price', 'sell', 'sell_price', 'ret')
n = {'made': s['made'], 'index': [{k: q[k] for k in ('id', 'name', 'date', 'close', 'ma200', 'new', 'hold', 'align', 'hh60', 'month')} for q in s['index']],
     'market': {k: {'name': m['name'], 'index': m['index'], 'date': m['date'], 'ok': m['ok'], 'month': m['month'], 'buy': [{z: q[z] for z in keep if z in q} for q in m['buy']],
                    'sell': [{z: q[z] for z in keep if z in q} for q in m['sell']]} for k, m in s['market'].items()},
     'index_sell': [e for e in s['log'] if e['mkt'] == 'ix' and e.get('sell') and e['sell'] == e['last_date']]}
json.dump(n, open(f'{dst}/notice.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps(n, ensure_ascii=False)[:6000])

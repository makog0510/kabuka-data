"""カナリアボードに載せる形（平らな表）に直す。out/board_stocks.json・out/board_breadth.json・out/board_breadth_hist.json"""
import json, sys
import pandas as pd

o = sys.argv[1] if len(sys.argv) > 1 else '../out'
rows = json.load(open(f'{o}/stocks_nwave.json'))
MK = {'nk': '日経225', 'sp': 'S&P500'}
flat = []
for r in rows:
    x = {'id': f"{r['mkt']}_{r['code']}", 'code': r['code'], 'name': r['name'], 'mkt': MK[r['mkt']], 'mkey': r['mkt'],
         'close': r['close'], 'date': r['date'], 'stale': bool(r.get('stale'))}
    for tf in 'mwd':
        t = r.get(tf, {})
        x[f'{tf}_t'] = t.get('t'); x[f'{tf}_td'] = t.get('td'); x[f'{tf}_tl'] = t.get('tl'); x[f'{tf}_tc'] = bool(t.get('tc'))
        x[f'{tf}_ln'] = t.get('ln'); x[f'{tf}_g'] = t.get('g'); x[f'{tf}_wv'] = t.get('wv'); x[f'{tf}_nd'] = t.get('nd')
    flat.append(x)
json.dump(flat, open(f'{o}/board_stocks.json', 'w'), ensure_ascii=False, separators=(',', ':'))
b = json.load(open(f'{o}/breadth.json'))
json.dump([{'mkey': k, **v} for k, v in b.items()], open(f'{o}/board_breadth.json', 'w'), ensure_ascii=False)
h = pd.read_csv(f'{o}/breadth_hist.csv')
h['market'] = h['mkt'].map(MK)
json.dump(json.loads(h.to_json(orient='records', force_ascii=False)), open(f'{o}/board_breadth_hist.json', 'w'), ensure_ascii=False, separators=(',', ':'))
print('board', len(flat))

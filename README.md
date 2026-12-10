# kabuka-data

カナリアボード用。日経225とS&P500の構成銘柄について、毎日の株価を取り、N波動（月足・週足・日足）の向きと、上昇している銘柄の割合を計算する。

- `.github/workflows/daily.yml` … 自動実行（日本時間 6:40 と 15:50）
- `scripts/fetch_prices.py` … 銘柄一覧と株価の取得
- `scripts/stocks_nwave.py` … N波動の判定と割合
- `out/` … 結果（stocks_nwave.json・breadth.json・breadth_hist.csv）

株価は倉庫に保存せず、GitHubの一時保管（キャッシュ）に置く。

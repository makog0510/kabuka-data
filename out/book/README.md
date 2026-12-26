# 株ドリル判定の共有ファイル
毎日自動で更新する。株式調査・市場調査のプラグイン、ほかの予定タスク、チャットはここを読む。
- screen.csv：日経225とS&P500の全銘柄の判定表。mkt（nk＝日経225、sp＝S&P500）、close 終値、ma25／ma75／ma200 移動平均線、align 3本の線の並びがそろっているか、hh60 前日までの60日の高値、trigger 次に買いの合図が出る値、gap200 200日線までの距離（%）、big 大陽線、newhigh 2015年以降の最高値、hold ルール上は保有中か、since その買いの日、new 今日の合図、ready 次の候補か
- signals.json：今日の合図・候補・指数の状態　・log.json：運用開始後の買いの記録
- charts.json：一覧に載せた銘柄の日足　・backtest.json：検証結果
- backtest_sector.json・backtest_monthly.json：業種の強さと月足の検証。screen.csv の sec_lv は業種の強さ、sec_m3 は業種の3か月の上昇率、month は月足の向き
- backtest_gpa.json・backtest_final.json・backtest_candle.json：GP/A、時価総額と決算日、ローソク足の検証。米国株の「採用後だけ」は、S&P500に入った日より後の買いだけの成績
ルール：買い＝株価＞25日線＞75日線＞200日線、終値が60日高値超え、日経平均／S&P500が200日線の上。売り＝終値が200日線割れ。
売買の推奨ではなく、決めたルールの判定結果。

# When the best backtest looks too good

**Đọc kết quả:** Bốn nghiên cứu sau dùng lại hai bộ nến BTCUSDT. Có 76 dòng kết quả, **không phải** 76 lần kiểm tra độc lập. Hai mươi dòng không đóng lệnh nào; tỷ lệ thắng của các dòng đó không xác định. Không có số liệu mới chứng minh đạt 90%.

Run `python -m tradebot.trial_inventory` from the checkout or installed wheel. It reads the checksum-verified reports distributed with this version. No network, account or database is touched. The JSON contains every registered arm for every included input and cost, including losses, break-even exits, cash and abstentions. A missing/duplicate cell fails closed. Different reports have different settlement/closed-trade definitions; counts are preserved as published rather than pooled.

| Study | Arms including comparator | Input files | Costs per arm | Reported cells | Zero closed |
|---|---:|---:|---:|---:|---:|
| Exit policies (#55) | 4 | 2 | 2 | 16 | 0 |
| Entry filters (#56) | 5 | 2 | 2 | 20 | 0 |
| Selective confidence (#60), pooled folds only | 5 | 2 | 2 | 20 | 16 |
| Regime/ensemble (#61) | 5 | 2 | 2 | 20 | 4 |

The same 1h input digest occurs in all four families; the same 4h input digest also occurs in all four. Their UTC input windows overlap from December 1 through December 26, 2026 inclusive. This describes **input** overlap, not a claim that all entries, fills or assessed folds coincide. Distinct digests, intervals, venues or symbols do not by themselves prove independence. Baseline and doubled-cost versions stress the same arm; they are not two discoveries. The same baseline also recurs across families. No sum across cells is a count of independent trades.

**What is outside this count:** The catalog's SMA/leverage sensitivity grid is a separate search; its rows are not silently converted into arms here. The fixed earlier 2026 historical study includes a cash finalist and is not a fresh prospective period. The win-rate diagnostics and the audit of 234 blocked cases reuse earlier evidence. The full program's trial count is **unknown**, not 19, 76 or 234. An idea discarded manually also counts as a decision affecting selection, even without a published branch. The four-family inventory is not a retrospective registration of these ideas.

## Why a 100% winner can be meaningless

Write down all 32 five-toss predictions before observing five fair coin tosses. Whatever happens, exactly one prediction will match all five tosses and another will match none. Pick only the winner afterwards and it displays 5/5. Across the prewritten predictions, 80 of 160 guesses match; all guesses use the **same five tosses**. The selected prediction has no demonstrated edge on a new toss. The executable test enumerates every possible realized path; it also retains cash and abstention as 0/0 (null, not 0% or 100%). This example is not a market model.

## What to record before another search

| Freeze before looking | Retain after running |
|---|---|
| One decision/question and benchmark; family ID; code revision; fixed candidate IDs (including baselines); features, thresholds, stops, horizons, symbols and costs considered. | Every attempted configuration/status, including losing arms, abandoned runs, missing input, complete abstention and cash. A sign of a loss must never remove the row. |
| Who can access which data; exact input fingerprint, instrument, UTC ranges, selection/calibration dates; predeclared summary metric and handling of ties/negligible sample. | All looks and protocol changes, with dates. If the roster grows after viewing results, open a new development record; do not declare the old period untouched. |
| Name **one** selection rule and reserve future data outside the search. Use the [existing candidate receipt/holdout ledger](CANDIDATE_GATE.md) and the prospective protocol linked in the [research catalog](RESEARCH_CATALOG.md). | Keep prospective custody separate, never reuse an inspected horizon, verify nonoverlap and review access. A clean hash does not prove nobody saw the data. |

Searching across parameters and publishing the best-looking rate creates false discoveries. The archive has no complete research-program roster of tests or suitable candidate-level null p-values. Consequently this command emits **no** multiplicity-adjusted win rate, p-value or promoted strategy. Do not turn a nominal Wilson interval for a selected case into a post-selection confidence statement. A predeclared correction can address a different question: Holm controls the probability of *any* false rejection across a specified family given valid marginal p-values; it does not convert the chosen rate into a trading forecast, fix serial dependence inside a test, or compensate for unreported trials. White's Reality Check tackles best-model performance relative to a benchmark in a specification search; it is not calculated here. Neither changes the project's existing, separate prospective thresholds.

**Original sources:** [Halbert White, “A Reality Check for Data Snooping,” Econometrica (2000)](https://onlinelibrary.wiley.com/doi/10.1111/1468-0262.00152); [Sture Holm, “A Simple Sequentially Rejective Multiple Test Procedure,” Scandinavian Journal of Statistics (1979)](https://www.jstor.org/stable/4615733).

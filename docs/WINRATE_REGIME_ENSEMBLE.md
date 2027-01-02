# Nghiên cứu bộ lọc regime / ensemble: mục tiêu thắng 90%

**Kết quả: 0/20 ca đạt bộ tiêu chí đã khóa; không triển khai chiến lược.**
Chỉ tiền mô phỏng, hai tập BTC đã xem trước đây, không phải holdout mới.
Không giao dịch thật, không tải thêm dữ liệu, không giả định có dữ liệu
order book/spread/news không tồn tại trong snapshot lịch sử.

Protocol đã freeze trước replay: [PR #61, commit f02da644](https://github.com/PhiHungVo00/trading-bot/commit/f02da64418ed27c14912db9fbfdb3ac89e2990d1). Xem
[rules cố định](WINRATE_REGIME_ENSEMBLE_PROTOCOL.md), [JSON đầy đủ](research/regime-ensemble/development-20261228.json),
[CSV](research/regime-ensemble/summary.csv).

## Phát hiện quan trọng

- 100 ngày/1h: trend-regime chỉ 52 lệnh không terminal, 25% thắng, −0,715%
  net và coverage 5,45%; dual 32 lệnh, 28,13% thắng, −0,215%. Tăng chọn lọc
  không giúp vượt tiêu chí; số lệnh ít đi không tự biến dự đoán thành đúng.
- Regime-switch có 533 lệnh không terminal, 34,52% thắng, −6,391% net;
  khi stress phí, còn 252 lệnh, 13,10% thắng, −9,961% net; account halt
  drawdown, DD sampled vượt 10% (10,032%). Không có bảo đảm cap lỗ cứng.
- Tháng 12/4h: trend-regime và dual đều **100% thắng (chính xác 1/1 lệnh)**
  ở hai mức chi phí. Coverage 1,19%, P&L chỉ +0,044% hoặc +0,025%, PF
  không xác định (không có lệnh thua) và Wilson lower danh nghĩa chỉ **26,99%**.
  Thất bại 100-lệnh tối thiểu, không được quảng bá là bot thắng 100%.
- Control dùng gate đầy đủ thực: **0 lệnh**, win rate không xác định.
  Tất cả observation bị abstain khi thiếu dữ liệu chi phí/thanh khoản thật.
  Dữ liệu OHLCV đủ để mô tả regime, không chứng minh điều kiện khớp lệnh.
- 20/20 ca thất bại định lượng, tất cả 5 policy không qua đồng thời 4 cell;
  dù có ca vượt tiêu chí mô tả, dữ liệu đã xem và thiếu bằng chứng execution
  vẫn chặn promotion. Không chọn ca thắng nhất, không tăng đòn bẩy.

## Toàn bộ ca kết quả

Warm-up 72 bar cho cả baseline và hypotheses (khác warm-up 30 của PR #55
nên không so như cùng kỳ). Chỉ báo điểm win trên **nonterminal** realized
closes, tie tính vào mẫu; N all bao gồm terminal và dùng cho EV/PF/net.
Phí và trượt giá mỗi bên 5/5 bps và 10/10 bps, không phải bid/ask thực.
Exposure là số bar có vị thế thật theo fill mô phỏng; coverage là số target
khác 0 từ observation thật có thể thực thi trong test horizon. Tỷ lệ notional
mark/equity lấy mẫu tại close, không phải đỉnh intrabar. Gate: N≥100, win≥90%,
Wilson one-sided nominal≥85%, block5/10 p05 win≥80% và EV>0, net/EV dương,
PF>1, DD≤10%, exposure/coverage≥10%, mark ratio≤20%, không liq/halt.
Block 5/10 length, 1000 resamples từ N≥30 — chưa kiểm giả định IID hoặc
stationary, không coi như xác suất tương lai.

### BTCUSDT 1h — 2400 bars, 2328 evaluation bars
UTC 2026-09-19T07:00:00+00:00 tới 2026-12-28T06:00:00+00:00 (open cuối). Funding supplied: 300.
Validated dataset SHA-256: `309de060cab3086c1e1bf5c430f5d4a35fdabe2e826d14414f93ef4b20d264d4`.
Raw input SHA-256: `2dc37da7262951d9e03c0a1da6ecd6da3cb6555aecc80c23ac8dbdbef7cc0a93`.
Regimes trên các observation đóng nến (kể cả tín hiệu cuối không thực thi): range 1084, uncertain 1047, trend_down 67, trend_up 63, volatile 68.

| Policy | Cost | N all/nonterminal | Win nonterminal | EV net | PF | Net | DD | Target coverage | Actual exposure | Wilson lower | Gate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| trend8-24 | 1× | 114/113 | 30.09% | 0.628 | 1.085 | 0.72% | 4.09% | 99.96% | 99.96% | 23.53% | BLOCK |
| trend8-24 | 2× | 114/113 | 25.66% | -1.356 | 0.845 | -1.55% | 5.68% | 99.96% | 99.96% | 19.53% | BLOCK |
| trend-regime | 1× | 53/52 | 25.00% | -1.349 | 0.608 | -0.71% | 0.71% | 5.46% | 5.46% | 16.53% | BLOCK |
| trend-regime | 2× | 53/52 | 9.62% | -3.319 | 0.350 | -1.76% | 1.76% | 5.46% | 5.46% | 4.76% | BLOCK |
| trend-regime-dual | 1× | 32/32 | 28.12% | -0.672 | 0.822 | -0.22% | 0.51% | 3.61% | 3.61% | 17.16% | BLOCK |
| trend-regime-dual | 2× | 32/32 | 9.38% | -2.655 | 0.509 | -0.85% | 0.85% | 3.61% | 3.61% | 3.81% | BLOCK |
| regime-switch | 1× | 534/533 | 34.52% | -1.197 | 0.556 | -6.39% | 6.49% | 52.02% | 52.02% | 31.22% | BLOCK |
| regime-switch | 2× | 252/252 | 13.10% | -3.953 | 0.058 | -9.96% | 10.03% | 26.59% | 26.55% | 9.99% | BLOCK |
| strict-evidence-cash | 1× | 0/0 | — | — | — | 0.00% | 0.00% | 0.00% | 0.00% | — | BLOCK |
| strict-evidence-cash | 2× | 0/0 | — | — | — | 0.00% | 0.00% | 0.00% | 0.00% | — | BLOCK |

Chi tiết scenario p05, đóng lệnh không terminal (— = không đủ mẫu):

| Policy | Cost | block5 win | block5 EV | block10 win | block10 EV |
|---|---:|---:|---:|---:|---:|
| trend8-24 | 1× | 22.12% | -3.813 | 23.01% | -3.779 |
| trend8-24 | 2× | 18.58% | -5.725 | 18.58% | -5.696 |
| trend-regime | 1× | 15.38% | -3.740 | 19.23% | -3.606 |
| trend-regime | 2× | 0.00% | -5.691 | 1.92% | -5.564 |
| trend-regime-dual | 1× | 18.75% | -4.024 | 18.75% | -3.409 |
| trend-regime-dual | 2× | 0.00% | -5.995 | 3.12% | -5.387 |
| regime-switch | 1× | 30.77% | -1.695 | 30.77% | -1.751 |
| regime-switch | 2× | 9.92% | -4.328 | 9.92% | -4.279 |
| strict-evidence-cash | 1× | — | — | — | — |
| strict-evidence-cash | 2× | — | — | — | — |

### BTCUSDT 4h — 156 bars, 84 evaluation bars
UTC 2026-12-01T00:00:00+00:00 tới 2026-12-26T20:00:00+00:00 (open cuối). Funding supplied: 78.
Validated dataset SHA-256: `df77d5429242f5c24b4e300c5b2684b92529b34579c397d236b3dbaeb347faf6`.
Raw input SHA-256: `f0bba8dc051c6f57ab629579ee691ed6160f3c2f3ba50b02f4af58e2f58651d0`.
Regimes trên các observation đóng nến (kể cả tín hiệu cuối không thực thi): uncertain 75, range 9, trend_down 1.

| Policy | Cost | N all/nonterminal | Win nonterminal | EV net | PF | Net | DD | Target coverage | Actual exposure | Wilson lower | Gate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| trend8-24 | 1× | 6/5 | 60.00% | -5.034 | 0.700 | -0.30% | 1.28% | 98.81% | 98.81% | 27.25% | BLOCK |
| trend8-24 | 2× | 6/5 | 40.00% | -7.031 | 0.603 | -0.42% | 1.30% | 98.81% | 98.81% | 14.27% | BLOCK |
| trend-regime | 1× | 1/1 | 100.00% | 4.446 | — | 0.04% | 0.01% | 1.19% | 1.19% | 26.99% | BLOCK |
| trend-regime | 2× | 1/1 | 100.00% | 2.452 | — | 0.02% | 0.02% | 1.19% | 1.19% | 26.99% | BLOCK |
| trend-regime-dual | 1× | 1/1 | 100.00% | 4.446 | — | 0.04% | 0.01% | 1.19% | 1.19% | 26.99% | BLOCK |
| trend-regime-dual | 2× | 1/1 | 100.00% | 2.452 | — | 0.02% | 0.02% | 1.19% | 1.19% | 26.99% | BLOCK |
| regime-switch | 1× | 7/6 | 50.00% | -3.277 | 0.393 | -0.23% | 0.36% | 10.71% | 10.71% | 22.13% | BLOCK |
| regime-switch | 2× | 7/6 | 33.33% | -5.271 | 0.223 | -0.37% | 0.46% | 10.71% | 10.71% | 11.73% | BLOCK |
| strict-evidence-cash | 1× | 0/0 | — | — | — | 0.00% | 0.00% | 0.00% | 0.00% | — | BLOCK |
| strict-evidence-cash | 2× | 0/0 | — | — | — | 0.00% | 0.00% | 0.00% | 0.00% | — | BLOCK |

Chi tiết scenario p05, đóng lệnh không terminal (— = không đủ mẫu):

| Policy | Cost | block5 win | block5 EV | block10 win | block10 EV |
|---|---:|---:|---:|---:|---:|
| trend8-24 | 1× | — | — | — | — |
| trend8-24 | 2× | — | — | — | — |
| trend-regime | 1× | — | — | — | — |
| trend-regime | 2× | — | — | — | — |
| trend-regime-dual | 1× | — | — | — | — |
| trend-regime-dual | 2× | — | — | — | — |
| regime-switch | 1× | — | — | — | — |
| regime-switch | 2× | — | — | — | — |
| strict-evidence-cash | 1× | — | — | — | — |
| strict-evidence-cash | 2× | — | — | — | — |

JSON có đủ 100% lý do gate theo ca, kể cả thiếu mẫu, không có bằng chứng
execution thật, expectancy/drawdown/exposure, chi phí, funding và return.

## Cách chạy lại offline

```sh
python -m pytest -q tests/test_regime_ensemble_research.py
python -m tradebot.regime_ensemble_research --dataset /path/to/known-btc-1h.json --dataset /path/to/known-btc-4h.json > /tmp/regime-ensemble.json
```

Bộ test tổng hợp xác nhận cơ chế, không phải bằng chứng lãi: regime lên/xuống
và range/volatile, zero-volume, fail-closed missing evidence, prefix invariance,
strict future-open với baseline parity, turnover/exposure/mark liquidation,
terminal exclusion, zero trades / tie / 1-lệnh thắng, mỗi điều kiện acceptance
và CLI thật. Không sửa engine, supervisor, giao diện hoặc chiến lược đang dùng.

Không được dùng nghiên cứu này hay 1/1 thắng để hứa lợi nhuận. Trước mọi
paper forward trial phải có dữ liệu holdout mới, thống nhất rule/cost/depth
và kiểm định độc lập; không mở lệnh tiền thật.

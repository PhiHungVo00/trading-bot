# Kết quả thử quản lý thoát lệnh: tăng tỷ lệ thắng chưa chắc có lời

**Paper only · exploratory · không chọn chiến lược thắng cuộc.** Mọi dữ liệu
ở đây từng được xem trong nghiên cứu trước, không phải holdout mới. Không tải
thêm dữ liệu, không giao dịch thật, không sử dụng kết quả mẫu tổng hợp làm
bằng chứng lời/lỗ. Dữ liệu gốc chỉ được nạp cục bộ; Git lưu báo cáo và hash.

Protocol đã được ghi trước khi replay trong [PR #55, commit c32b406](https://github.com/PhiHungVo00/trading-bot/commit/c32b4064131ad2f3edbf9b967cc92c2f96ec4e62).
Xem [quy tắc cố định](WINRATE_EXIT_RESEARCH_PROTOCOL.md),
[CSV đầy đủ](research/exit-policy/summary.csv) và hai JSON chứa các khoảng
bất định, phí, funding, nguyên nhân thoát và mẫu không đủ.

## Kết luận nổi bật (không phải khuyến nghị giao dịch)

- BTC 100 ngày/1h: target gần hơn tăng tỷ lệ thắng từ **30,43% lên 41,74%** (35 → 48
  lệnh thắng trên cùng 115 lệnh), nhưng P&L chuyển từ **+1,139% sang −2,091%**,
  PF từ 1,133 xuống 0,620. Kỳ vọng lãi ròng/lệnh cũng đổi +0,991 thành −1,818
  USDT mô phỏng. Tăng win rate ở đây là đổi phân phối lãi/lỗ, **không cải thiện
  sức kiếm tiền**.
- Balanced và trailing cũng tăng win rate ở chi phí chuẩn, nhưng cả hai đều âm.
  ATR quản lý giảm thời gian phơi nhiễm và drawdown quan sát, song số vòng
  vào/ra vẫn 115; chi phí theo lượt còn đáng kể.
- Gấp đôi phí và trượt giá: **toàn bộ 8/8 ca âm** trên hai tập. Dữ liệu tháng
  12/4h chỉ có 8 lệnh mỗi ca; 50% thắng vẫn lỗ, khoảng Wilson rất rộng.
- Không có thanh lý hay halt trong 16 lần chạy này, KHÔNG chứng minh an toàn.
  10% drawdown là điều kiện halt theo mẫu đóng nến, không phải giới hạn lỗ
  đảm bảo. Không kết hợp tuỳ ý với policy entry của nhánh khác hoặc chọn
  thông số bằng cách nhìn lại kết quả.

## Toàn bộ 16 trường hợp

Phí/slippage: chi phí 1× = 5/5 bps mỗi lần khớp, 2× = 10/10 bps. EV là
lãi/lỗ ròng kỳ vọng mô tả trên một vòng đóng (đơn vị USDT ảo, gồm phí và
funding); PF = tổng lãi ròng dương / trị tuyệt đối tổng lỗ ròng âm; DD đo
đỉnh tới đáy tại giá mark đóng nến; Exposure tỷ lệ số thanh có phơi nhiễm;
Turnover tổng notional khớp/mức vốn đầu 10.000 (không tính notional thanh lý).
Wilson chỉ minh hoạ giả thiết thắng/thua độc lập, không áp dụng như chứng
nhận thống kê cho chuỗi lệnh có phụ thuộc. Bootstrap 5 lệnh liên tiếp
1.000 mẫu cố định seed, báo theo từng case từ 30 lệnh, không phải CI mới
độc lập hay phép kiểm sự khác biệt giữa các case.

### btc-100d-1h — khai báo binance-usdm BTCUSDT, 1h
UTC 2026-09-19T07:00:00+00:00 đến 2026-12-28T06:00:00+00:00 (open của bar cuối),
2400 bars / 2370 evaluation bars sau warm-up, 300 funding events.
Input SHA-256: `2dc37da7262951d9e03c0a1da6ecd6da3cb6555aecc80c23ac8dbdbef7cc0a93`.
Validated dataset SHA-256: `309de060cab3086c1e1bf5c430f5d4a35fdabe2e826d14414f93ef4b20d264d4`.
[Kết quả JSON](research/exit-policy/btc-100d-1h.json).

| Policy | Cost | N | Win | EV | PF | Net return | DD | Exposure | Turnover | Wilson 95% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| signal-only | 1× | 115 | 30.43% | 0.991 | 1.133 | 1.14% | 4.11% | 99.96% | 22.697× | 22.8–39.4% |
| signal-only | 2× | 115 | 25.22% | -1.002 | 0.886 | -1.15% | 5.76% | 99.96% | 22.430× | 18.2–33.9% |
| atr-small-target | 1× | 115 | 41.74% | -1.818 | 0.620 | -2.09% | 2.99% | 27.97% | 22.654× | 33.1–50.9% |
| atr-small-target | 2× | 115 | 29.57% | -3.627 | 0.388 | -4.17% | 4.73% | 27.76% | 22.400× | 22.0–38.5% |
| atr-balanced-time | 1× | 115 | 40.00% | -2.271 | 0.594 | -2.61% | 3.25% | 34.09% | 22.562× | 31.5–49.1% |
| atr-balanced-time | 2× | 115 | 29.57% | -4.291 | 0.393 | -4.93% | 5.29% | 35.27% | 22.285× | 22.0–38.5% |
| atr-trailing-time | 1× | 115 | 37.39% | -0.685 | 0.881 | -0.79% | 2.60% | 51.90% | 22.707× | 29.1–46.5% |
| atr-trailing-time | 2× | 115 | 30.43% | -2.733 | 0.612 | -3.14% | 4.52% | 50.89% | 22.421× | 22.8–39.4% |

Bootstrap có điều kiện trên mẫu đã biết:

| Policy | Cost | Win interval | EV interval (USDT ảo) |
|---|---:|---:|---:|
| signal-only | 1× | 21.7–39.1% | -4.365 – 7.699 |
| signal-only | 2× | 17.4–33.1% | -6.284 – 5.603 |
| atr-small-target | 1× | 33.0–52.2% | -4.073 – 0.511 |
| atr-small-target | 2× | 20.9–40.0% | -5.720 – -1.448 |
| atr-balanced-time | 1× | 31.3–50.4% | -4.571 – 0.070 |
| atr-balanced-time | 2× | 21.7–38.3% | -6.477 – -2.158 |
| atr-trailing-time | 1× | 27.8–47.0% | -3.430 – 2.149 |
| atr-trailing-time | 2× | 21.7–40.0% | -5.383 – 0.131 |

### btc-dec-4h — khai báo binance-usdm BTCUSDT, 4h
UTC 2026-12-01T00:00:00+00:00 đến 2026-12-26T20:00:00+00:00 (open của bar cuối),
156 bars / 126 evaluation bars sau warm-up, 78 funding events.
Input SHA-256: `f0bba8dc051c6f57ab629579ee691ed6160f3c2f3ba50b02f4af58e2f58651d0`.
Validated dataset SHA-256: `df77d5429242f5c24b4e300c5b2684b92529b34579c397d236b3dbaeb347faf6`.
[Kết quả JSON](research/exit-policy/btc-dec-4h.json).

| Policy | Cost | N | Win | EV | PF | Net return | DD | Exposure | Turnover | Wilson 95% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| signal-only | 1× | 8 | 37.50% | -17.445 | 0.332 | -1.40% | 2.24% | 99.21% | 1.592× | 13.7–69.4% |
| signal-only | 2× | 8 | 37.50% | -19.430 | 0.290 | -1.55% | 2.35% | 99.21% | 1.590× | 13.7–69.4% |
| atr-small-target | 1× | 8 | 50.00% | -4.005 | 0.796 | -0.32% | 1.05% | 35.71% | 1.618× | 21.5–78.5% |
| atr-small-target | 2× | 8 | 37.50% | -9.229 | 0.609 | -0.74% | 1.25% | 44.44% | 1.616× | 13.7–69.4% |
| atr-balanced-time | 1× | 8 | 37.50% | -1.924 | 0.914 | -0.15% | 1.05% | 47.62% | 1.622× | 13.7–69.4% |
| atr-balanced-time | 2× | 8 | 37.50% | -3.974 | 0.831 | -0.32% | 1.07% | 47.62% | 1.620× | 13.7–69.4% |
| atr-trailing-time | 1× | 8 | 37.50% | -13.745 | 0.375 | -1.10% | 1.86% | 73.02% | 1.602× | 13.7–69.4% |
| atr-trailing-time | 2× | 8 | 25.00% | -15.750 | 0.326 | -1.26% | 1.98% | 73.02% | 1.600× | 7.1–59.1% |

Toàn bộ mẫu dưới 30 lệnh đóng: không đủ mẫu, không tính khoảng bootstrap.

## Kiểm tra và chạy lại

```sh
python -m pytest -q tests/test_exit_policy_research.py
python -m tradebot.exit_policy_research --dataset /path/to/already-saved-1h.json > /tmp/exit-1h.json
python -m tradebot.exit_policy_research --dataset /path/to/already-saved-4h.json > /tmp/exit-4h.json
```

Đoạn mô phỏng giữ engine hiện có, không thay giao diện, bộ chạy forward hay
logic chiến lược mặc định. Bộ test tổng hợp chỉ xác nhận cơ chế: long/short
gặp cả stop/target ưu tiên stop nhưng không khớp ngưỡng giả; gap/fee/funding
và mark liquidation, ATR dừng theo trailing/time, rearm, prefix-invariance,
hòa khớp baseline với engine nguyên trạng, báo cáo toàn bộ case/CI.

## Tài liệu phương pháp

- [NIST Engineering Statistics Handbook, Wilson proportion interval](https://itl.nist.gov/div898/handbook/prc/section2/prc241.htm):
  cơ sở công thức khoảng tỷ lệ nhị thức; chỉ minh hoạ có điều kiện IID.
- [Politis & Romano, A Circular Block-Resampling Procedure for Stationary Data](https://statistics.stanford.edu/technical-reports/circular-block-resampling-procedure-stationary-data):
  ý tưởng resampling theo khối khi có phụ thuộc; độ dài block cố định 5 là
  lựa chọn minh hoạ đã định trước, không chứng minh giả thiết stationary.

Chưa có tập holdout mới; không bật chiến lược theo kết quả này, không hứa
tỷ lệ thắng, lãi liên tục hoặc nhân vốn.

# Kết quả kiểm định 2026: không chọn lại người thắng sau khi xem dữ liệu

**Dữ liệu lịch sử thật, tiền và lệnh mô phỏng; chưa có giao dịch tài khoản thật hay testnet.** Giao thức [định trước](../../RESEARCH_2026_PROTOCOL.md) và code đã được commit trước khi truy xuất bộ dữ liệu mới (mốc Git c9ac8ce). Giai đoạn 2024–25 không được dùng để tối ưu tham số. Đây là kiểm định lịch sử do nhóm lập trình thực hiện, không phải nghiên cứu tiền đăng ký độc lập hay thử forward thật.

## Dữ liệu và kết luận chính

- Binance USD-M BTCUSDT và ETHUSDT: mỗi mã 334 nến đóng UTC từ 01/01 đến 30/11/2026, 334 giá đánh dấu cùng mốc và 1.002 lần thanh toán funding. Kiểm định cuối từ 01/07 đến 30/11 (153 nến). Không có dữ liệu tháng 12.
- Quy tắc khóa theo 02/03–30/06 là **tiền mặt** vì điểm thấp hơn của hai thị trường đối với mọi ứng viên có giao dịch đều âm. Do đó kết quả chính trong 153 ngày là **0% ròng, 0% drawdown, 0 giao dịch, win rate không xác định** trên cả BTC lẫn ETH. Không có tín hiệu đủ theo tiêu chí đã đặt ra.
- Kết quả bên dưới của các ứng viên khác chỉ là so sánh thứ cấp đã định trước, không dùng để thay thế quy tắc được chọn. Phí và funding đã được tính. Chưa có đủ bằng chứng rằng bot có lợi thế lâu dài; đích x10.000 vốn không được chứng minh.

### Điểm thăm dò (cao hơn tốt hơn, trung vị lợi suất ròng ba đoạn trừ drawdown lớn nhất)

| Quy tắc | BTC | ETH | Điểm thấp hơn |
|---|---:|---:|---:|
| cash | 0.0000 | 0.0000 | 0.0000 |
| momentum-60 | -0.0168 | -0.0171 | -0.0171 |
| volatility-gated-momentum-60 | -0.0168 | -0.0082 | -0.0168 |
| channel-55-20 | -0.0082 | -0.0121 | -0.0121 |
| range-reversal-20 | -0.0402 | -0.0422 | -0.0422 |
| funding-gated-momentum-60 | -0.0168 | -0.0171 | -0.0171 |

### Kết quả ngoài mẫu (không chỉnh tham số)

Vốn khởi đầu mô phỏng 10.000 đơn vị mỗi thị trường, 1x leverage, 10% tiền khả dụng khi vào lệnh, 5 bps phí và 5 bps trượt giá mỗi bên. Mốc long cùng ngân sách không tương đương đầu tư 100% vốn vào spot. Funding là dòng tiền ký dấu; phí được báo riêng để minh bạch, không cộng phí hai lần vào lợi nhuận ròng.

| Mã | Quy tắc | Ròng | Drawdown | GD đóng | Win rate | Phí | Funding | Ròng chi phí 2x |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | cash | +0.00% | 0.00% | 0 | — | 0.00 | +0.00 | +0.00% |
| BTCUSDT | momentum-60 | +1.40% | 2.79% | 11 | 18.2% | 11.02 | -3.67 | +1.18% |
| BTCUSDT | volatility-gated-momentum-60 | +1.40% | 2.79% | 11 | 18.2% | 11.02 | -3.67 | +1.18% |
| BTCUSDT | channel-55-20 | +0.31% | 1.88% | 4 | 50.0% | 3.94 | -5.58 | +0.23% |
| BTCUSDT | range-reversal-20 | -1.61% | 2.66% | 8 | 62.5% | 8.07 | +0.08 | -1.77% |
| BTCUSDT | funding-gated-momentum-60 | +1.40% | 2.79% | 11 | 18.2% | 11.02 | -3.67 | +1.18% |
| BTCUSDT | long-perpetual | -0.17% | 4.62% | 1 | 0.0% | 1.01 | -31.29 | -0.19% |
| BTCUSDT | adaptive v1 | +0.00% | 0.00% | 0 | — | 0.00 | +0.00 | +0.00% |
| ETHUSDT | cash | +0.00% | 0.00% | 0 | — | 0.00 | +0.00 | +0.00% |
| ETHUSDT | momentum-60 | +3.38% | 2.41% | 5 | 40.0% | 5.08 | -5.12 | +3.27% |
| ETHUSDT | volatility-gated-momentum-60 | +1.94% | 2.41% | 7 | 42.9% | 7.02 | +0.84 | +1.79% |
| ETHUSDT | channel-55-20 | +0.40% | 3.08% | 3 | 33.3% | 2.93 | -6.36 | +0.34% |
| ETHUSDT | range-reversal-20 | -1.31% | 2.86% | 7 | 57.1% | 7.04 | +3.99 | -1.45% |
| ETHUSDT | funding-gated-momentum-60 | +3.38% | 2.41% | 5 | 40.0% | 5.08 | -5.12 | +3.27% |
| ETHUSDT | long-perpetual | +0.32% | 6.91% | 1 | 100.0% | 1.03 | -25.27 | +0.30% |
| ETHUSDT | adaptive v1 | +0.00% | 0.00% | 0 | — | 0.00 | +0.00 | +0.00% |

Không có ca thanh lý trong tập kiểm trên. Momentum-60 có kết quả dương thứ cấp (BTC +1,40%, ETH +3,38%) nhưng số giao dịch nhỏ (11 và 5); không phải bằng chứng về độ tin cậy hoặc lợi thế trong tương lai. Win rate riêng mốc long ETH đạt 100% với **chỉ một lệnh**; không thể suy rộng. Momentum BTC có win rate thấp nhưng lãi ròng dương; đảo chiều BTC thắng 62,5% nhưng tổng lại lỗ. Đó là lý do không tối ưu win rate độc lập. Bộ lọc funding không thay đổi kết quả ngoài mẫu so với momentum-60 trong hai mã; không được suy diễn rằng quyền thu funding luôn sinh lời. Bộ lọc biến động thay đổi kết quả ETH nhưng không phải là vị thế hedged hoặc volatility targeting liên tục.

## Tái lập

    python -m tradebot futures fetch --symbol BTCUSDT --interval 1d --start 2026-01-01T00:00:00Z --limit 334 --out run/BTCUSDT-2026.json
    python -m tradebot futures fetch --symbol ETHUSDT --interval 1d --start 2026-01-01T00:00:00Z --limit 334 --out run/ETHUSDT-2026.json
    python -m tradebot.research_v2 --btc run/BTCUSDT-2026.json --eth run/ETHUSDT-2026.json > run/result2026.json

Tệp chi tiết đầy đủ: [RESULT.json](RESULT.json). Dữ liệu được truy xuất dùng API công khai không có khóa. SHA-256 đầu vào xác minh việc tái lập; không phải chữ ký của sàn, sàn có thể điều chỉnh giá lịch sử sau này. Không đưa raw export lên repo.

- BTCUSDT: f6485e6710dc913160b3d24f1a689e0f1520228ae309401634a0ee90ad32ac34
- ETHUSDT: 71f6666cedfdc82169a642dffcc0432390deb7b29a2de01714a4645d849bf0cd

## Kiểm thử

6 test mới xác nhận xu hướng/biến động, breakout/đảo chiều, funding tại biên không lọt trước thời điểm quyết định, lựa chọn không đổi khi dữ liệu holdout bị thay số, từ chối dữ liệu sai cửa sổ và cash thắng khi hòa. Full suite: **128 tests + 170 subtests** qua với pytest; git diff --check sạch. Không chạy lệnh bên ngoài; chưa kiểm chứng khả năng khớp, latency, phí thực tài khoản hay thị trường tương lai.

Không chọn momentum-60 lại từ bảng trên rồi tái gọi 2026 là tập kiểm độc lập. Nếu muốn thử nó trong giai đoạn tiếp theo, khóa cấu hình và đánh giá trên dữ liệu mới đến sau thời điểm chốt, với testnet/paper.

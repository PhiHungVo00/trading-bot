# Kiểm định BTCUSDT và ETHUSDT, 2024–2025

**Đây là kết quả mô phỏng trên giá lịch sử, không phải sao kê tài khoản hay tín hiệu hôm nay.** Giả thuyết và quy tắc chọn được viết trước khi chạy hai thị trường này; đây không phải một nghiên cứu đăng ký trước độc lập. BTC và ETH là hai hợp đồng lớn còn tồn tại, không đại diện cho tất cả coin.

**Một cấu hình cố định cho cả hai**: nến ngày UTC của hợp đồng vĩnh cửu USDⓈ-M, từ 01/01/2024 tới hết 31/12/2025 (731 nến mỗi mã). 180 nến huấn luyện trước mỗi đợt; sau đó tối đa 60 nến ngoài mẫu. Đợt cuối ngắn hơn vẫn được giữ. Bốn ứng viên, quy tắc chọn và quỹ đạo tài khoản liên tục như [phương pháp](../../RESEARCH.md). Vốn giả lập 10.000 USDT, phân bổ 10%, leverage 2×, tỷ lệ ký quỹ duy trì 0,5%, dừng sụt giảm ở 20% theo đóng nến. Phí và trượt giá mỗi bên đều 5 bps. Tài khoản mô phỏng đóng vị thế còn lại cuối kỳ và chịu chi phí thoát. Benchmark long giữ 1 vị thế theo cùng cấu hình/rủi ro, **không** phải lợi nhuận giá coin khi đầu tư 100% vốn.

| Hợp đồng | Đợt kiểm | Nến kiểm | GD đã đóng | Lãi/lỗ ròng | Sụt giảm lớn nhất | Lãi/lỗ khi nhân đôi phí & trượt giá | Mốc long | Sụt giảm mốc long |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 10 | 551 | 0 | +0.00% | 0.00% | +0.00% | +6.05% | 11.28% |
| ETHUSDT | 10 | 551 | 0 | +0.00% | 0.00% | +0.00% | -10.00% | 12.56% |

**Lựa chọn trên từng đợt:** BTCUSDT: 10 × cash; ETHUSDT: 10 × cash. Benchmark tiền mặt lãi/lỗ 0%. Nếu không có giao dịch đóng thì tỷ lệ thắng **không xác định**, không phải 100%. Mốc long có một giao dịch đóng không đủ để suy ra tỷ lệ thắng tương lai. Không tăng rủi ro hoặc chỉnh cách chọn sau khi thấy các kết quả trên; mọi thử nghiệm mới cần thời gian kiểm chưa xem.

**Tái lập:** lặp các lệnh sau cho mỗi mã; dùng tệp mới nếu đã có tệp cùng tên.

```sh
python -m tradebot futures fetch --symbol BTCUSDT --interval 1d --start 2024-01-01T00:00:00Z --limit 731 --out run/BTCUSDT-2024-25.json
python -m tradebot futures research --dataset run/BTCUSDT-2024-25.json --train-bars 180 --test-bars 60 --json
```

Dữ liệu giao dịch, giá đánh dấu và kỳ funding đọc qua [API thị trường của Binance](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Kline-Candlestick-Data) khi chạy kiểm thử. Các SHA-256 bên dưới là dấu kiểm của tệp đầu vào đã dùng, **không phải** chữ ký của sàn. Giá lịch sử có thể được sàn điều chỉnh về sau. Báo cáo chi tiết với toàn bộ các cửa sổ: [BTCUSDT](BTCUSDT.json), [ETHUSDT](ETHUSDT.json).

* `BTCUSDT`: `9ea3be5ffb9b499c773ad8b410fd0e81cf1e1fb9ecb9271e4b60cf3ac98cb727` (2193 kỳ funding).
* `ETHUSDT`: `2556ad7dcf98d4df2d4fe985500f3fa594559be0b71da7cd0467fcb50fd16691` (2193 kỳ funding).

# Vua Cờ Bạc — dashboard mô phỏng V3

## Cơ sở thiết kế

- [Material 3 / Android Adaptive Layout](https://developer.android.com/codelabs/adaptive-material-guidance): mobile dùng thanh ba mục phía dưới, có nhãn; màn desktop chuyển sang rail trái và bố trí biểu đồ/vị thế cạnh nhau. Hỗ trợ vùng an toàn và thao tác từ bàn phím.
- [Fluent 2 Layout](https://fluent2.microsoft.design/layout) và [Fluent 2 Nav](https://fluent2.microsoft.design/components/web/react/core/nav/usage): phân cấp nội dung, khoảng trắng có chủ đích, điều hướng có cả biểu tượng và nhãn.
- [TradingView mobile chart](https://www.tradingview.com/charting-library-docs/latest/mobile_specifics/) và [Coinbase Advanced dashboard](https://help.coinbase.com/en/coinbase/trading-and-funding/advanced-trade/dashboard-overview): ưu tiên thị trường và biểu đồ, phân loại lịch sử riêng. Tự vẽ nến OHLC bằng SVG từ dữ liệu đã ghi; không sao chép giao diện, mã hay hình độc quyền và không có đặt lệnh thật.
- [NN/g Progressive Disclosure](https://www.nngroup.com/articles/progressive-disclosure/): tài sản ảo và lãi/lỗ đặt nổi bật; phí vốn, trạng thái dừng, khối lượng và giá mở chỉ mở khi cần.
- Nhận diện nguyên bản: kem/mint, tương phản xanh rừng, robot nhỏ đội vương miện với nét viền nhất quán. Vàng cho cảnh báo, đỏ cho giảm/lỗ; lãi/lỗ dùng dấu và chữ chứ không chỉ màu. Không biểu tượng casino, nạp/rút hay phần thưởng.

## Ảnh trình duyệt thật

Cùng sổ DEMOUSDT tổng hợp, 240 nến 1h từ tháng 1/2024, 17 lượt khớp mô phỏng, số dư ảo 10.049,64 USDT. Dữ liệu đã cũ, không phải thị trường hay kết quả đầu tư thật. Các hình dưới có thể xem sau khi mở link:

| Khung/màn | Minh chứng |
|---|---|
| Mobile nhỏ | [320 px](overview-320.webp) |
| Mobile | [390 px](overview-390.webp) |
| Desktop | [1280 px](overview-1280.webp) |
| Biểu đồ vốn | [390 px](equity-390.webp) |
| Lịch sử | [390 px](history-390.webp) |
| Rủi ro | [390 px](risk-390.webp) |
| Nền tối và tiếng Anh | [390 px](dark-en-390.webp) |
| Spot/backtest, bộ dữ liệu tổng hợp khác | [390 px](spot-390.webp) |

Ảnh bản cũ (cùng thiết kế tối nhưng sổ BTC khác): [PR #24](https://github.com/PhiHungVo00/trading-bot/pull/24). Không dùng sự khác biệt kết quả giữa hai sổ để đánh giá lợi nhuận.

## Kiểm chứng

- Python 3.12: 397 test + 401 subtest đạt trên nhánh kể cả supervisor và bộ kiểm định tích hợp đã có.
- Chromium qua 320/390/1280, VI/EN, nến thật từ mark OHLC SQLite, chọn 30/60/tất cả điểm, chuyển Giá/Vốn, điều hướng Lịch sử/Rủi ro, tùy chỉnh nền và mật độ qua reload, tình trạng sổ trống/cũ. Spot chỉ có chuỗi vốn/sụt giảm từ kết quả mô phỏng, không giả tạo giá thị trường.
- Giá đánh dấu, open/high/low/close lấy từ bản ghi thật đã có. Cửa sổ tối đa 120 nến; mobile mặc định 60 nhưng có thể xem tất cả. Phần trăm cạnh giá/vốn tính từ điểm đầu của chuỗi đang hiển thị, **không phải thay đổi 24h**.
- Không truy cập tài khoản sàn, không đặt lệnh, không triển khai. Chưa thử thiết bị Android hay Windows vật lý. Không thêm dependency.

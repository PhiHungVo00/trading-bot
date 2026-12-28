# Kiểm chứng dashboard v2

Ảnh bên dưới là ảnh chụp trình duyệt thật (Chromium headless, DPR 1, chiều cao viewport 900 px), hai phiên bản mở **cùng một** sổ BTCUSDT khung 5 phút. Nguồn nến đã ghi: Binance USDⓈ-M; **tiền mô phỏng, dữ liệu cũ**, không phải giá trực tiếp hay tài khoản sàn. Không công khai tệp SQLite, khóa, tài khoản hoặc nhật ký hệ thống.

| Khung | Trước | Sau |
|---|---|---|
| 320 px | [Mở ảnh trước](before-320.webp) | [Mở ảnh sau](after-320.webp) |
| 390 px | [Mở ảnh trước](before-390.webp) | [Mở ảnh sau](after-390.webp) |
| 1280 px | [Mở ảnh trước](before-1280.webp) | [Mở ảnh sau](after-1280.webp) |

![Dashboard mới ở 390 px](after-390.webp)

### Kiểm được gì?

- Sổ thử có 60 nến, 10.000 USDT mô phỏng, 0 giao dịch khớp. Đường **Giá** là giá đánh dấu đóng nến; đường **Vốn** không giả vờ tăng khi vốn vẫn bằng ban đầu. Giá thực không biến bài thử thành giao dịch tiền thật. Ảnh chụp giữ nguyên byte của sổ.
- Toàn bộ bộ kiểm Python 3.12 trên bản thay đổi: **328 test + 375 subtest đạt**. Kiểm HTTP chặn POST, host lạ và không lộ đường dẫn; xác nhận mức giá lấy từ mark đã ghi, không dùng giá giao dịch thay thế hay dữ liệu P&L.
- Browser smoke ở 320/390/1280, VI/EN, không tràn chiều ngang. Đổi Giá sang Vốn, đổi giao diện sáng/gọn, tải lại, mở lịch sử và chi tiết rủi ro. Bản spot cũng được thử đổi biểu đồ, ngôn ngữ và theme qua reload. Ca có giao dịch dùng fixture tổng hợp ghi nhãn, không dùng để suy luận lợi nhuận.
- Chưa kiểm điện thoại/desktop vật lý, chưa chạy tài khoản sàn, không đặt lệnh và không triển khai Internet.

### Chạy lại kiểm tra

```sh
python -m pytest -q tests/test_dashboard.py tests/test_futures_dashboard.py
python tests/browser_futures_dashboard.py --browser /path/to/chromium --out run/dashboard-qa
```

Kiểm thị giác tự động tạo sổ tổng hợp riêng. Để xem sổ của chính mình, chạy `python -m tradebot dashboard --futures-db /path/to/ledger.sqlite --port 8766`. Xem [hướng dẫn đọc các chỉ số](../../FUTURES_DASHBOARD.md).

# Bảng tổng quan futures paper

Mở một sổ **mô phỏng cục bộ đã tồn tại**, trong terminal riêng với tiến trình theo dõi:

```sh
python -m tradebot dashboard --futures-db run/btc-cash.sqlite --port 8766
```

Sau đó mở `http://127.0.0.1:8766/`. Lệnh này **không** tạo sổ, lấy giá từ sàn, kết nối tài khoản, mở/đóng lệnh hay điều chỉnh rủi ro. `dashboard` không có `--futures-db` mở màn spot/backtest. Không kết hợp `--futures-db` và `--csv`; chỉ xem file được chỉ định lúc khởi động, không chọn file qua URL. Nếu chưa có sổ futures, xem [cách tạo thí nghiệm tiền ảo](FUTURES_WATCH.md), sau đó mới mở bảng tổng quan.

## Đọc kết quả

- **Vốn mô phỏng** là vốn cuối nến đánh dấu gần nhất, tính cả vị thế còn mở. Lãi/lỗ ròng = vốn cuối trừ vốn ban đầu, bao gồm phí/trượt giá và funding theo quy ước của simulator; vốn là USDT ảo, không phải số dư có thể rút.
- **Funding ròng** dương là khoản nhận, âm là khoản trả. **Tổng phí**, mức sụt giảm, số lần thanh lý và số vị thế đã đóng lấy trực tiếp từ sổ. Không có vị thế đóng thì tỷ lệ thắng chưa xác định; không hiển thị 100%.
- **Giá trị theo mark** = số lượng vị thế đang mở × giá đóng mark cuối đã ghi. Không phải tiền ký quỹ, giá khớp hiện tại hay báo giá tick. Mark và báo cáo vốn được đọc trong cùng transaction SQLite. Lãi/lỗ của vị thế đã đóng lấy từ các lần đóng, và đóng góp ròng vị thế mở là phần còn lại của lãi/lỗ toàn sổ (bao gồm định giá, phí/funding liên quan). Ý định chờ không phải lệnh đã khớp.
- **Dữ liệu cũ:** xem mốc nến đóng và mốc đọc xong quan sát được chấp nhận cuối cùng, tất cả theo UTC. Trang báo cũ nếu một trong hai mốc đã qua `max(120 giây, 2 × độ dài nến)` hoặc báo bất thường nếu đồng hồ không nhất quán. Dữ liệu gần đây không chứng minh watcher đang hoạt động; cảnh báo không đọc được sổ ẩn số liệu cũ. Dữ liệu từ log lỗi của watcher chưa được đưa vào bảng, nên đây là **độ mới của sổ**, không phải heartbeat của tiến trình.
- **Nguồn:** hiển thị venue được lưu trong sổ (`binance-usdm`, synthetic hoặc custom), không tự xác thực nguồn từ bên ngoài. Dữ liệu giả lập có nhãn riêng. Trang không lấy dữ liệu giá mới, chỉ đọc lại sổ mỗi 15 giây khi tab hiện, hoặc bấm **Làm mới**.
- Chọn **Giá** để xem tối đa 120 giá đánh dấu cuối nến, mới nhất, từ sổ; chọn **Vốn** để xem giá trị tài khoản mô phỏng. Đường vốn giữ hai đầu và cực trị từng đoạn, giới hạn 800 điểm hiển thị; số drawdown dùng giá trị đầy đủ từ sổ. Bảng hiển thị 100 lượt khớp mô phỏng gần nhất; dùng `python -m tradebot futures status --db ... --json` để xem sổ đầy đủ. Trên điện thoại có thể vuốt bảng ngang.

## Giao diện và tùy chỉnh

- Đầu trang trả lời ba câu: vốn ảo hiện còn bao nhiêu, đang lãi/lỗ bao nhiêu, và bot đang giữ vị thế gì. Dữ liệu cũ vẫn được gắn cảnh báo; bấm cảnh báo để đọc thời điểm quan sát và ngưỡng.
- Dùng ba lối tắt **Biểu đồ / Giao dịch / Rủi ro**. Chi phí, dữ liệu khớp và giá đóng nến được đọc trực tiếp từ sổ. “Tín hiệu đang chờ” không phải một lệnh đã khớp.
- Nút tùy chỉnh ở góc phải chuyển **Nền sáng** hoặc **Hiển thị gọn**; nút **EN/VI** đổi ngôn ngữ. Trình duyệt ghi nhớ lựa chọn trên thiết bị tại cùng địa chỉ và cổng. Nếu chặn bộ nhớ trình duyệt, lựa chọn vẫn có tác dụng trong trang hiện tại.
- Biểu đồ không khôi phục hay nội suy giá chưa ghi nhận. Bảng thử spot/backtest sử dụng cùng bảng màu và tùy chỉnh; chỉ cho đổi giữa vốn và mức sụt giảm vì kết quả spot không chứa chuỗi giá thị trường.

## Ranh giới an toàn

Server chỉ bind loopback, kiểm `Host`, chỉ có GET/HEAD và không có thao tác điều khiển. Kết nối SQLite `mode=ro`, `query_only`, một transaction nhất quán; không truyền đường dẫn file, mã chiến lược tùy ý hoặc thông tin tài khoản ra giao diện. Giữ port cục bộ, không công khai, không đưa file SQLite hay NDJSON vào Git. Không cho AI agent sửa quy tắc của mô phỏng qua trang này.

## Kiểm thử

```sh
python -m pytest -q tests/test_futures_dashboard.py
```

Các ca dùng sổ mô phỏng thực để tính P&L, mark exposure, funding, dữ liệu cũ, cờ dừng và HTTP thật; xác nhận trạng thái DB không đổi qua GET/HEAD, lệnh POST/PUT/PATCH/DELETE bị từ chối, Host ngoài loopback bị chặn, lỗi file không tiết lộ đường dẫn. Browser smoke bổ sung kiểm 320/390/1280 và VI/EN bằng Chromium, cùng hai trạng thái có vị thế/trade history và đứng ngoài với dữ liệu cũ. Fixture giao diện là **synthetic**, không phải kết quả giao dịch thị trường. Đọc lại sổ giấy có dữ liệu công khai nếu đã có, nhưng không đặt lệnh hoặc đọc tài khoản để kiểm giao diện.

Nếu máy đã cài Playwright và Chromium cho QA (không cần cài khi chỉ dùng ứng dụng), chạy riêng browser smoke và tùy chọn xuất ảnh:

```sh
python tests/browser_futures_dashboard.py --out run/dashboard-previews
```

Có thể truyền `--browser /duong/dan/chromium` để dùng bản Chromium đã có.

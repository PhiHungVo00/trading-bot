# Vua Cờ Bạc · Sổ tay sử dụng và vận hành mô phỏng

**Phiên bản 1.3 · 28/12/2026 · 26 mục/26 trang.** [Mở bản PDF có hình](So-tay-Trading-Bot.pdf) · [Tải tệp Word](So-tay-Trading-Bot.docx) · [Đọc ngay trên GitHub](SO_TAY.md).

| Bạn muốn | Mục trong sổ tay |
|---|---|
| Chạy miễn phí không cần tài khoản, hiểu cách bot quyết định | 1–7 |
| Cấu hình quy tắc, ví chung hoặc sổ riêng; điều phối worker | 8–10 |
| Cài Windows/Android, ghép nối, bật/tạm dừng bằng web | 11–14 |
| Ví dụ có 17 lượt khớp, dùng offline, biết nghĩa của phí/funding, spot và basis | 15–17 |
| Giải thích 180 ca BTCUSDT từ 1× tới 10×, phân loại thị trường và kiểm định ngoài mẫu | 18–20 |
| Tự so sánh nhiều chiến lược trên web, kiểm sàn Demo **không gửi lệnh** | 21–23 |
| Xem nhận diện, dashboard desktop và các tab điện thoại | 24–26 |

**Có thể dùng:** mã nguồn mô phỏng miễn phí; ví chung [#21](https://github.com/PhiHungVo00/trading-bot/pull/21), cấu hình [#22](https://github.com/PhiHungVo00/trading-bot/pull/22), worker [#23](https://github.com/PhiHungVo00/trading-bot/pull/23), kiểm Windows [#25](https://github.com/PhiHungVo00/trading-bot/pull/25) và mẫu offline [#27](https://github.com/PhiHungVo00/trading-bot/pull/27) đã vào main tại mốc tài liệu. **Gói kiểm thử**, không phải bản cửa hàng: [Windows x64](https://github.com/PhiHungVo00/trading-bot/actions/runs/52264928643/artifacts/18036793098), [Android 8+ debug](https://github.com/PhiHungVo00/trading-bot/actions/runs/52264928643/artifacts/18035819078). GitHub có thể yêu cầu đăng nhập; artifact có hạn 30 ngày. Các gói trong lần chạy này có thể vẫn dùng diện mạo Paper Lab cũ. Windows là máy chủ, không phải dịch vụ hosting; Android điều khiển qua USB hoặc mạng riêng HTTPS đã chuẩn bị. iOS chưa phát hành.

**Minh hoạ đúng bản chạy.** Ảnh thương hiệu mới: [trạm điều khiển](https://github.com/PhiHungVo00/trading-bot/pull/33), [dashboard](https://github.com/PhiHungVo00/trading-bot/pull/24) và [Strategy Lab](https://github.com/PhiHungVo00/trading-bot/pull/37). Ảnh minh hoạ từ Chromium 390/1280 px, **không** phải kiểm điện thoại vật lý. Một số ảnh cũ của Paper Lab được giữ ở mục 3 và 11 để đối chiếu, không coi là thiết kế đã duyệt. [Video luồng điều khiển trước khi đổi nhận diện](https://github.com/PhiHungVo00/trading-bot/pull/36) · [Video nghiên cứu và đòn bẩy](https://github.com/PhiHungVo00/trading-bot/pull/38).

**Các mốc:** 1.0 khởi chạy và đọc số liệu; 1.1 danh mục, cấu hình, worker và dashboard; 1.2 nền tảng và kiểm định; 1.3 ứng dụng Vua Cờ Bạc, hình thật, bản tải, video và Strategy Lab. Chỉ mô phỏng: không có lệnh tiền thật, không cam kết sinh lời. Các thay đổi cần có E2E đạt trước khi gộp, và các giao diện chưa có phê duyệt không được coi là đã phát hành. Mỗi lần thay đổi cần cập nhật Word/PDF/Markdown cùng nhau.

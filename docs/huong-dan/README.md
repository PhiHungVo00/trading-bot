# Vua Cờ Bạc · Sổ tay sử dụng và vận hành mô phỏng

**Phiên bản 1.6 · 28/12/2026 · 36 mục / 36 trang.**

- [Tải Word](So-tay-Trading-Bot.docx) · [PDF có hình](So-tay-Trading-Bot.pdf) · [Đọc trực tiếp](SO_TAY.md)
- **[Bảng bàn giao toàn bộ PR, tình trạng và bước tiếp](BAN_GIAO.md)**: mã nguồn/CI/E2E/gói/ảnh/video, ghi rõ phần còn lỗi và nhánh đang làm.
- [Video Android đủ 5 tab (gate #50)](https://github.com/PhiHungVo00/trading-bot/pull/52) · [Video kiểm 5 tab và News #48](https://github.com/PhiHungVo00/trading-bot/pull/53) · [Video nghiên cứu win rate #59](https://github.com/PhiHungVo00/trading-bot/pull/59).

| Nội dung | Mục |
|---|---|
| Chạy miễn phí, nguyên lý, đọc kết quả, xử lý sự cố | 1–7 |
| Ví chung, cấu hình, worker, giao diện trước | 8–11 |
| Cài Windows/Android, ghép nối, điều khiển, mẫu offline | 12–15 |
| Cấu trúc thị trường, chiến lược, đòn bẩy, kiểm định | 16–20 |
| Strategy Lab và probe Binance Demo chỉ đọc | 21–23 |
| Nhận diện, dashboard/màn nhỏ V3 đã thử – chưa duyệt | 24–26 |
| Nguồn RSS, trạng thái lỗi, bối cảnh, app 5 tab | 27–31 |
| Điểm ra/vào, win rate, chi phí và chuẩn bị dữ liệu độc lập | 32–34 |
| Gate native #54 và bàn giao dự án | 35–36 |

## Mốc kỹ thuật

- Lõi nghiên cứu ở main; các thí nghiệm #55–58 giữ đủ ca lỗ. 56% thắng từng đi cùng −1,749% ròng trên lịch sử mô phỏng ít giao dịch. Mục tiêu chấp nhận 90% thắng chưa đạt, không phải bảo đảm; cần kiểm độc lập chưa xem, đủ mẫu, dương sau stress và không thanh lý. Không tự kích hoạt.
- [#57](https://github.com/PhiHungVo00/trading-bot/pull/57): quy trình audit nguồn spot độc lập; Kraken archive chỉ được HEAD một lần và timeout, không byte/hash/gaps thật. Coinbase không dùng theo điều khoản. Kiểm 30 ca synthetic + CLI từ wheel sạch, 588+441 toàn repo, CI/security xanh. Không có kết quả giao dịch độc lập mới.
- [#44](https://github.com/PhiHungVo00/trading-bot/pull/44) head 6ce8274 CI/security xanh sau hardening; cloud thật ba nguồn RSS lỗi và 0 bài. Fixture không phải tin thật. [#48](https://github.com/PhiHungVo00/trading-bot/pull/48) opt-in cập nhật tin giữ mặc định tắt, core/browser xanh, app smoke gốc Android đỏ; gate phụ thuộc #54 đã sửa và qua.
- [#54](https://github.com/PhiHungVo00/trading-bot/pull/54) head dcbf7166: [4/4 app jobs](https://github.com/PhiHungVo00/trading-bot/actions/runs/52279633238), core 5/5, browser độc lập xanh: cài đúng APK, ghép nối, năm tab và logout trên **Android giả lập API35**, chưa provision tin; [Windows portable](https://github.com/PhiHungVo00/trading-bot/actions/runs/52279633238/artifacts/18043711240) · [APK debug](https://github.com/PhiHungVo00/trading-bot/actions/runs/52279633238/artifacts/18043746197) · [Ảnh/video emulator](https://github.com/PhiHungVo00/trading-bot/actions/runs/52279633238/artifacts/18043318375). Những gói trên là artifact kiểm thử có hạn, có thể yêu cầu đăng nhập; Windows giữ vai trò host.
- **UI chưa duyệt.** #46 SVG bị từ chối; [#49](https://github.com/PhiHungVo00/trading-bot/pull/49) là hướng art A/B chưa có bản raster mới được duyệt. Hình V3 cũ giữ để đối chiếu, không là thành phẩm. Chưa kiểm điện thoại vật lý/VPN, không phát hành cửa hàng/iOS, không đặt lệnh tiền thật.

Các phiên bản trước lưu trong Git. Chỉ cập nhật theo bằng chứng, mỗi đầu việc một PR và E2E exact trước gộp.

# Vua Cờ Bạc · Sổ tay sử dụng và vận hành mô phỏng

**Phiên bản 1.7 · 28/12/2026 · 38 mục / 38 trang.**

- [Tải Word](So-tay-Trading-Bot.docx) · [PDF có hình](So-tay-Trading-Bot.pdf) · [Đọc trực tiếp](SO_TAY.md)
- **[Bảng bàn giao toàn bộ PR, tình trạng và bước tiếp](BAN_GIAO.md)**: mã nguồn/CI/E2E/gói/ảnh/video, ghi rõ phần còn lỗi và nhánh đang làm.
- [Video Android 5 tab và logout #52](https://github.com/PhiHungVo00/trading-bot/pull/52) · [Video kiểm 5 tab và News #48](https://github.com/PhiHungVo00/trading-bot/pull/53) · [Video nghiên cứu 90% đợt 1 #59](https://github.com/PhiHungVo00/trading-bot/pull/59) · [Video đợt 2 #63](https://github.com/PhiHungVo00/trading-bot/pull/63).

| Nội dung | Mục |
|---|---|
| Chạy miễn phí, nguyên lý, đọc kết quả, xử lý sự cố | 1–7 |
| Ví chung, cấu hình, worker, giao diện trước | 8–11 |
| Cài Windows/Android, ghép nối, điều khiển, mẫu offline | 12–15 |
| Cấu trúc thị trường, chiến lược, đòn bẩy, kiểm định | 16–20 |
| Strategy Lab và probe Binance Demo chỉ đọc | 21–23 |
| Nhận diện, dashboard/màn nhỏ V3 đã thử; A Sương Mai đã chọn, UI chưa duyệt | 24–26 |
| Nguồn RSS, trạng thái lỗi, bối cảnh, app 5 tab | 27–31 |
| Điểm ra/vào, win rate, chi phí và chuẩn bị dữ liệu độc lập | 32–34 |
| Gate native #54 | 35 |
| Độ tin cậy, regime/ensemble, tiêu chí 90% và audit 234 dòng | 36–37 |
| Bàn giao dự án | 38 |

## Mốc kỹ thuật 18:54 ICT

- Lõi nghiên cứu ở main. Các nghiên cứu #55–58 giữ đủ ca lỗ; #60 bốn ứng viên đứng ngoài toàn bộ (win rate không xác định), #61 0/20 đạt, #62 234/234 audit đều bị chặn. Một dòng 1/1 apparent 100% không phải bằng chứng; mục tiêu 90% chưa đạt, không có tập prospective mới hợp lệ. [#63 video kết quả thực](https://github.com/PhiHungVo00/trading-bot/pull/63). Không tự kích hoạt.
- [#57](https://github.com/PhiHungVo00/trading-bot/pull/57): quy trình audit nguồn spot độc lập; Kraken archive HEAD timeout, không byte/hash/gaps thật. Coinbase không dùng theo điều khoản. 30 ca synthetic + CLI từ wheel sạch, 588+441 toàn repo, CI/security xanh.
- [#44](https://github.com/PhiHungVo00/trading-bot/pull/44) CI/security xanh; ba nguồn RSS thật lỗi/0 bài. [#48](https://github.com/PhiHungVo00/trading-bot/pull/48) mặc định tắt tin, core/browser xanh, smoke Android gốc đỏ; gate phụ thuộc #54 đã sửa.
- [#54](https://github.com/PhiHungVo00/trading-bot/pull/54) exact **8cd9512**, [4/4 app jobs](https://github.com/PhiHungVo00/trading-bot/actions/runs/52281299011), [core](https://github.com/PhiHungVo00/trading-bot/actions/runs/52281298983), [browser](https://github.com/PhiHungVo00/trading-bot/actions/runs/52281298971) xanh. Cài đúng APK trên **Android giả lập API35**, biểu đồ Market đã tải, ghép cặp, 5 tab và logout thật. [Windows portable](https://github.com/PhiHungVo00/trading-bot/actions/runs/52281299011/artifacts/18044587071) · [APK debug](https://github.com/PhiHungVo00/trading-bot/actions/runs/52281299011/artifacts/18044876334) · [Ảnh/2 clip](https://github.com/PhiHungVo00/trading-bot/actions/runs/52281299011/artifacts/18043268352). Bản trước, artifact QA có hạn, không phát hành.
- **Đã chọn A Sương Mai 18:44:** [raster gốc](https://github.com/PhiHungVo00/trading-bot/blob/b1edb02dff2400932d87df78e9b678aa00e2fd5e/docs/qa/vcb-anime-art-direction/suong-mai-master.png), #49. Không đồng nghĩa duyệt app tích hợp; [#64 cổng nghiệm thu](https://github.com/PhiHungVo00/trading-bot/pull/64) còn nháp, [#65 catalog chỉ đọc](https://github.com/PhiHungVo00/trading-bot/pull/65) mới nháp, ảnh mới chỉ bổ sung sau chạy thật. Giữ ảnh V3 cũ làm hồ sơ; không dùng SVG #46 bị từ chối. Chưa kiểm điện thoại vật lý/VPN, iOS chưa phát hành, không đặt lệnh tiền thật.

Các phiên bản trước lưu trong Git; mỗi đầu việc một PR, giữ code và bằng chứng, không gộp trước E2E exact và duyệt tương ứng.

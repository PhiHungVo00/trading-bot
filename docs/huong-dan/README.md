# Vua Cờ Bạc · Sổ tay sử dụng và vận hành mô phỏng

**Phiên bản 1.8 – checkpoint 19:24 ICT, 28/12/2026 · 42 mục / 42 trang.** Chưa nghiệm thu tích hợp cuối, không phải bản phát hành.

- [Tải Word](So-tay-Trading-Bot.docx) · [PDF có hình](So-tay-Trading-Bot.pdf) · [Đọc trực tiếp](SO_TAY.md)
- **[Bảng bàn giao toàn bộ PR, tình trạng và bước tiếp](BAN_GIAO.md)**.
- [Video trước/sau Sương Mai #70](https://github.com/PhiHungVo00/trading-bot/blob/ed60fbacc1f177081274d6f4a3aa24ac8fdc3626/docs/qa/suong-mai-dashboard-control/Suong-Mai-xem-truoc.mp4) · [Video kiểm định 90% đợt 2 #63](https://github.com/PhiHungVo00/trading-bot/pull/63).

| Nội dung | Mục |
|---|---|
| Chạy miễn phí, nguyên lý, đọc kết quả, xử lý sự cố | 1–7 |
| Ví chung, cấu hình, worker, giao diện trước | 8–11 |
| Cài Windows/Android, ghép nối, điều khiển, mẫu offline | 12–15 |
| Cấu trúc thị trường, chiến lược, đòn bẩy, kiểm định | 16–20 |
| Strategy Lab và probe Binance Demo chỉ đọc | 21–23 |
| A Sương Mai đã chọn, ảnh sổ/màn nhỏ #70 preview | 24–26 |
| Nguồn RSS, trạng thái lỗi, bối cảnh, app 5 tab | 27–31 |
| Điểm ra/vào, win rate, chi phí và chuẩn bị dữ liệu độc lập | 32–34 |
| Gate native #54 bản trước | 35 |
| Độ tin cậy, regime/ensemble, tiêu chí 90% và audit 234 dòng | 36–37 |
| Sương Mai trước/sau, catalog và gate tích hợp/ảnh checkpoint | 38–41 |
| Bảng bàn giao | 42 |

## Tình trạng đúng mốc checkpoint

- #70 exact ed60fbac đã có preview chạy thật Chromium 320/390/1280, ảnh/video; #66 Lab/News, #65 catalog 8 báo cáo/16 artifact pin SHA, đọc không sửa sổ. Không dùng kết quả thành tín hiệu tự động; 90% chưa đạt, #62 234/234 audit bị chặn, #60 0 vị thế, #61 0/20 pass.
- #67 bản ghép mới local 94a874e/d1240cbe 56/56 độc lập qua trên wheel sạch. **Remote c518010f core/security xanh nhưng browser/paper-apps đỏ.** Lỗi overflow 320 px trên host đang sửa; kiểm exact mới còn phải chạy. [Browser checkpoint](https://github.com/PhiHungVo00/trading-bot/actions/runs/52292606757), [paper-apps](https://github.com/PhiHungVo00/trading-bot/actions/runs/52292606819). Ảnh 390px không chứng minh đủ 320px; không gộp hoặc gọi release.
- #54 8cd9512 app/core/browser từng xanh trên bản trước, không xác nhận Sương Mai. #68 icon/native/PWA có gate riêng; #71 validator checksum và gói thử đang chờ tổ hợp đúng SHA. Điện thoại vật lý/VPN/iOS và nguồn thật chưa xác minh, không trả phí, không tiền thật.
- #57 không archive Kraken thật (HEAD timeout), chưa có holdout independent đủ điều kiện; #44 ba nguồn RSS thật lỗi và 0 bài, nguồn mẫu/offline có nhãn. Đã chọn artwork A Sương Mai, **chưa duyệt app tích hợp**.

Mọi tệp GitHub giữ lịch sử; cập nhật đúng bằng chứng và cổng exact trước gộp.

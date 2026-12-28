# Vua Cờ Bạc · Sổ tay sử dụng và vận hành mô phỏng

**Phiên bản 1.5 · 28/12/2026 · 32 mục / 32 trang.**

- [Tải Word](So-tay-Trading-Bot.docx) · [PDF có hình](So-tay-Trading-Bot.pdf) · [Đọc trực tiếp](SO_TAY.md)
- **[Bảng bàn giao toàn bộ PR, tình trạng và bước tiếp](BAN_GIAO.md)**: mã nguồn/CI/E2E/gói/ảnh/video, ghi cả phần đang lỗi; không tạo PR trùng.
- [Video Android đủ 5 tab (gate #50)](https://github.com/PhiHungVo00/trading-bot/pull/52) · [Video kiểm luồng 5 tab và News #48](https://github.com/PhiHungVo00/trading-bot/pull/53)

| Nội dung | Mục |
|---|---|
| Chạy miễn phí, nguyên lý, đọc kết quả, troubleshooting | 1–7 |
| Ví chung, cấu hình, worker, giao diện trước | 8–11 |
| Cài Windows/Android, ghép nối, điều khiển, mẫu offline | 12–15 |
| Cấu trúc thị trường, chiến lược, đòn bẩy, kiểm định | 16–20 |
| Strategy Lab và probe Binance Demo chỉ đọc | 21–23 |
| Nhận diện, dashboard/màn nhỏ V3 đã thử – chưa duyệt | 24–26 |
| Nguồn RSS, trạng thái lỗi, bối cảnh, app 5 tab | 27–30 |
| Tự cập nhật tin opt-in, hardening và bàn giao | 31–32 |

## Mốc kỹ thuật

- Lõi nghiên cứu ở main; 180 ca BTC lịch sử có cả lỗ/thanh lý, kèm mẫu synthetic và tiêu chí không dùng lại holdout. Không có cam kết lợi nhuận hoặc lệnh tiền thật.
- [#44](https://github.com/PhiHungVo00/trading-bot/pull/44) head 6ce8274 CI/security xanh sau bổ sung NAT64/IPv6 special và deadline child 12 giây. Cloud thực tế ba nguồn lỗi, 0 bài; fixture HTTP được ghi synthetic. Không lách hạn chế.
- [#45](https://github.com/PhiHungVo00/trading-bot/pull/45) head 1989972c: browser E2E 41/41, unit/security xanh, app workflow native riêng còn đỏ. [#50](https://github.com/PhiHungVo00/trading-bot/pull/50) head 4159f514: app 4/4, browser/CI xanh; cài đúng APK, đi đủ 5 tab và logout trên **Android giả lập API35**, Windows portable/web clean wheel. [Windows thử nghiệm](https://github.com/PhiHungVo00/trading-bot/actions/runs/52274314811/artifacts/18040572678) · [APK debug](https://github.com/PhiHungVo00/trading-bot/actions/runs/52274314811/artifacts/18041971276) · [Ảnh/video emulator](https://github.com/PhiHungVo00/trading-bot/actions/runs/52274314811/artifacts/18040258616).
- [#48](https://github.com/PhiHungVo00/trading-bot/pull/48) head 38744d4: 715 test +441 subtest local, hosted unit và browser E2E xanh, Windows/APK build/web pass; Android-device smoke chưa thấy nhãn Bắt đầu (app 3/4). Native auto-news còn mở. Không dùng gate #50 offline để xác nhận #48.
- **UI chưa duyệt.** #46 SVG bị từ chối; [#49](https://github.com/PhiHungVo00/trading-bot/pull/49) chỉ brief A/B, chưa có raster mới. Hình V3 cũ dùng để đối chiếu, không là thành phẩm. Chưa kiểm máy Android vật lý/VPN, không phát hành cửa hàng/iOS. Các gói GitHub là artifact test có hạn, có thể cần đăng nhập; Windows giữ vai trò host.

Mốc đã lưu: 1.0–1.4 lịch sử trong Git; 1.5 thêm handoff, hardening, exact #48 và #50, video QA. Chỉ cập nhật theo bằng chứng và giữ E2E exact trước gộp.

# Kiểm thử Android: bật và tạm dừng

[Xem video 25 giây, có thuyết minh nam tiếng Việt và phụ đề](./vua-co-bac-android-e2e-vi.mp4) · [Phụ đề SRT](./subtitles.vi.srt)

**Giao diện cũ đang thiết kế lại, không phải bản phát hành.** CI đối chiếu SHA-256, kiểm chữ ký và cài đúng [APK của PR #33](https://github.com/PhiHungVo00/trading-bot/actions/runs/52268836264/artifacts/18037769379) lên máy giả lập Android 15/API 35. [Job Android](https://github.com/PhiHungVo00/trading-bot/actions/runs/52268836264/job/161640709806) · [Bản quay và ảnh gốc](https://github.com/PhiHungVo00/trading-bot/actions/runs/52268836264/artifacts/18038362814).

| Mốc | Thao tác và kết quả |
|---|---|
| 00:00 | Ảnh thật trước ghép nối, ô nhập trống. Thao tác nhập mã không xuất hiện trong clip. |
| 00:06 | Bản quay thật sau khi ghép nối: bấm **Bắt đầu quan sát**; trạng thái đổi sang **Đã yêu cầu chạy**. |
| 00:13 | Bấm **Tạm dừng** và thấy nút **Bắt đầu quan sát** trở lại. |
| 00:18 | Job đọc lại SQLite sau từng thao tác: yêu cầu chạy bật rồi tắt. Khung kết là ảnh thật của app; không phải ảnh bảng dữ liệu. |

Không gửi lệnh hoặc liên hệ sàn; không đo lợi nhuận. Không chứng minh kết nối VPN hay thiết bị vật lý. Bản quay được phát chậm; ảnh mở và kết lấy từ cùng lần chạy. Giọng nam tổng hợp bằng Piper ngoại tuyến, [bộ giọng Trầm Vàng](https://huggingface.co/vnhellboy/vietnamese-piper-voices). Không dùng nhạc.

Mốc mã: `d7159ed37d248e598eb76bd83ec1a4b7dfa32ef5`. SHA-256 video: `ebe0441e2d243f088d02cda1c02002060c35bd725ae398df103493760f88f38e`.

# Android #54: sửa cuộn sau ghép nối, năm tab, tin tự thu mặc định tắt

[Xem video 30 giây](./vua-co-bac-android-logout-qa-vi.mp4) · [Phụ đề VI](./subtitles.vi.srt)

**Giao diện cũ đang thiết kế lại, QA, chưa phát hành.** [PR #54](https://github.com/PhiHungVo00/trading-bot/pull/54) head `8cd9512add085d904a22d2275f59d7e17037bce1` [paper-apps 4/4 xanh](https://github.com/PhiHungVo00/trading-bot/actions/runs/52281299011). [Android API35 job](https://github.com/PhiHungVo00/trading-bot/actions/runs/52281299011/job/161682176241) tải đúng [APK debug đã kiểm SHA/chữ ký](https://github.com/PhiHungVo00/trading-bot/actions/runs/52281299011/artifacts/18044876334), host chạy từ wheel mới, không gọi thị trường/sàn hay dịch vụ thu tin thật. [Windows portable của run](https://github.com/PhiHungVo00/trading-bot/actions/runs/52281299011/artifacts/18044587071).

| Thời điểm | Nguồn tư liệu thật |
|---|---|
| 0–4s | [Ảnh lỗi run đỏ](https://github.com/PhiHungVo00/trading-bot/actions/runs/52278032851/artifacts/18043716623): sau logout đã về login nhưng scroll còn dưới, che tiêu đề/trường mã. |
| 4–12s | Quay thật sau khi ghép: bấm Bắt đầu/Tạm dừng; SQLite xác nhận trạng thái. |
| 12–20s | Ảnh Market đã tải tổng vốn & giá đánh dấu synthetic, Lab chạy kết quả so sánh, News mẫu/quá hạn. |
| 20–23s | Ảnh Settings, tự cập nhật tin **chưa được chủ máy cấp quyền**. |
| 23–30s | Quay thật thao tác ngắt ghép nối → thấy đầy đủ tiêu đề, nhãn mã, trường trống và nút Ghép nối; giữ ảnh cuối chụp *sau* logout. |

Các ảnh và hai đoạn quay xanh đều từ [artifact native đã qua](https://github.com/PhiHungVo00/trading-bot/actions/runs/52281299011/artifacts/18043268352), ZIP SHA-256 `d336b9b12aefa1445ec313670837e183c248763e5ef33fd9cbbdce04661a6514`. Ảnh lỗi đỏ có SHA-256 ZIP `408828d5e3a1333fad2fe540ba0b503fe8eb3c2d0a436023d8c8118b9ba618a3`. Không điền mã trong clip, không tái dựng thao tác, không dùng ảnh trước ghép giả làm hậu kiểm. Lời dẫn nam tổng hợp ngoại tuyến Piper [Trầm Vàng](https://huggingface.co/vnhellboy/vietnamese-piper-voices); phụ đề; không nhạc. H.264/AAC 720×1280 30s, SHA-256 MP4 `76c0b23ec612d2e9ed0f374e74b04b44b1e2668825f09db95abe71014ef5f6bf`.

Lỗi scroll đã tái hiện đỏ trên wheel cũ và xanh sau sửa ở 320/390/1280. Máy giả lập này không chứng minh điện thoại vật lý/VPN/chạy tiền thật.

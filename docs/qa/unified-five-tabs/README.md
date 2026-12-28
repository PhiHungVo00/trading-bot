# Vua Cờ Bạc — phát lại thao tác thật 5 tab (bản thử)

**Giao diện robot cũ chưa được chủ dự án duyệt.** Đây là minh chứng chức năng, không phải giao diện cuối, bản phát hành hay lời khuyên giao dịch. Chỉ tiền ảo, không đặt lệnh thật, không tài khoản sàn.

- [Xem/tải MP4 có tiếng và phụ đề](./Vua-Co-Bac-5-tab-kiem-thu.mp4) — 1 phút 27,9 giây, 720×1440, 1.905.051 byte; H.264/AAC 48 kHz.
- [Phụ đề VI dạng SRT](./unified-five-tabs.vi.srt).
- Source: [PR #48](https://github.com/PhiHungVo00/trading-bot/pull/48) exact head `38744d4b1283b41d722b7d799cb64dd64df92c77`; tree `1f9e6103960507071ae7e7ef7042901f7b26b7a6`; phụ thuộc [#45](https://github.com/PhiHungVo00/trading-bot/pull/45).
- Wheel 0.1.0 build từ Git archive sạch; SHA-256 `8eba7785621f866baa6d842fec0ad9b687db16fc93954fdb25eed71e4d308b0f`.
- MP4 SHA-256 `0d4a918e0329a8b4abfb9436234c910452b5f89e6bae1b06458c09091e857420`.

## Nội dung đã chạy thật
17 ảnh chụp UI 390×844 từ luồng Chromium thật, phát tuần tự chậm và ghi phụ đề riêng ngoài vùng app. Hai phiên ghép máy độc lập, không lưu mã ghép hoặc token. 
1. Bot/Cài đặt: chọn xu hướng, khung 1 giờ, 10.000 vốn ảo; bật và tắt yêu cầu quan sát. Bài kiểm tra không khởi chạy tiến trình thị trường (không diễn đạt như đang chạy thật).
2. Nạp sổ mẫu từ engine dùng nến tổng hợp; vốn cuối 10.049,64 USDT mô phỏng. Xem danh sách thị trường và biểu đồ cặp mẫu.
3. Chiến lược: chạy so sánh dữ liệu mẫu; kết quả tính từ mô phỏng, không mặc định chọn phương án thắng.
4. Tin tức: chủ máy cho phép bộ thu; bộ thu thật phân tích 3 RSS fixture cục bộ → SQLite → snapshot; lọc 1/3. Lượt mới lỗi (giả lập lỗi ghi) giữ bản tin cũ với dấu cũ và thời điểm thất bại, không hiện bối cảnh sự kiện mới. Pause và logout có hiệu lực.
5. Phiên khác đọc snapshot *chính thức* thu trước đó: 0 bài, Fed/SEC/Kraken báo lỗi. Không trộn nguồn giả với nguồn thật, không truy cập lại Internet. Snapshot timestamp `2026-12-28T09:38:06.251225Z`, SHA-256 `bb6f6da7456b44a71665766749bfe5509d0f41894f722fb727b367ad05fc29b9`.

## Kiểm chứng
Exact frozen tree: 715 unit tests + 441 subtests, 3/3 chiều rộng thực tế 320/390/1280 cho browser opt-in với failure/cooldown, nguồn fixture; hosted và độc lập theo CI của PR #48, không suy ra green từ bản trước. 
Video dùng ảnh chụp thật (không là bản ghi liên tục), giọng nam VI tổng hợp cục bộ qua [Piper](https://huggingface.co/vnhellboy/vietnamese-piper-voices), phụ đề cháy vào video. Không có nhạc nền hoặc gửi văn bản lời dẫn ra ngoài; FFmpeg kiểm giải mã video/audio sạch, âm lượng trung bình -16,3 dB, peak -1,2 dB. Không có dữ liệu tài khoản, khóa, mã ghép trong video. Không phải bản UI đã duyệt hay bằng chứng giao dịch trên Internet.

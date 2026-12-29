# Studio Sương Mai — video kiểm thử 5 tab tích hợp

**Video xem duyệt, chưa phát hành. Không gộp PR này cho tới khi người dùng chấp thuận bản tích hợp và các cổng kiểm thử xanh.** Quay từ bản đóng băng cục bộ `c27c0d36e0e5f876259425f360067a6b96032a58`, tree `c78792058ac6e13973ddec2102c1c3b80cf2a5f7`. Bản điều chỉnh test-only `94a874e` không đổi bytes sản phẩm. #67 checkpoint GitHub `c518010f52a317d863b3e7f16dc718a25fe59824` chứa runtime tương ứng. Video là giao diện browser ở 390×844 và 1280×900, không phải thiết bị Android vật lý.

- [Video MP4](Suong-Mai-tich-hop-5-tab.mp4): 94,6 giây, 720×1280, H.264/AAC, 1.907.867 byte; lời dẫn nam tiếng Việt (Piper tramvang offline), phụ đề chèn vùng riêng.
- [Phụ đề SRT](Suong-Mai-tich-hop-5-tab.vi.srt).
- SHA256 video: `9d7508234ef523fab3d6897f198ea20e078c24cc86d1b7ae0472e1f5f13c4417`.
- Wheel dựng từ archive sạch của freeze nói trên, cài vào một thư mục mới và import từ wheel đã cài: SHA256 `1d5bc63dddc622992f6db4382f6be12e020fcbb67da246c40ca3fd71e6503a77`.

| Thời điểm | Thao tác thật / kết quả |
|---|---|
| 0:00 | Ảnh trước chụp ở bản #54; vào giao diện Sương Mai được chọn. |
| 0:12 | Ghép nối thật ngoài khung quay, cấu hình, Start/Pause của host cục bộ. |
| 0:24 | Sổ DEMOUSDT, nến 30 điểm, đường vốn, lịch sử, rủi ro. |
| 0:40 | Chạy Lab chiến lược giữ tiền mặt bằng dữ liệu tổng hợp: 0/0 lệnh, tỷ lệ thắng —. |
| 0:52 | Mở danh mục nghiên cứu và báo cáo prospective-audit, chưa có ứng viên được phê duyệt. |
| 1:05 | Bật bộ thu tin thử nghiệm **cục bộ**, dữ liệu RSS tổng hợp có nhãn MẪU; giả lập lỗi nguồn làm dữ liệu cũ được giữ và cảnh báo. |
| 1:20 | Tạm dừng thu tin, chuyển VI/EN & dark/light, mở desktop, logout thật. |

Voiceover tổng hợp cục bộ, không gửi nội dung đến TTS ngoài; không có nhạc. Cả video decode thành công; âm lượng trung bình −17,2 dB, đỉnh −1,2 dB. Đã kiểm 16 frame hình và các trạng thái xác nhận. Toàn bộ giao dịch chỉ mô phỏng: không worker sàn, không request ngoài browser localhost, không mã/token trong khung quay; ledger nguồn tổng hợp byte-identical. Bộ RSS là fixture, không có tin thật mới. Không tuyên bố tỷ lệ thắng 90% đã đạt.

**Giới hạn kiểm thử:** capture thực chạy xanh ở hai viewport trên, không thay thế gate độc lập. [CI checkpoint #67](https://github.com/PhiHungVo00/trading-bot/actions/runs/52292606757) phát hiện thanh đầu ở 320px với DejaVu Sans tràn chiều ngang; việc sửa và kiểm lại đang thực hiện. Video không tuyên bố đã vượt cổng 320px/Android/Windows hoặc đã triển khai. Đổi kích thước 1280 ở Chromium, không phải Windows native installer. Xem #67 để theo dõi kết quả cuối.

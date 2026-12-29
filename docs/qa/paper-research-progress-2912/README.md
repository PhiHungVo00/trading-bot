# Sương Mai: bốn phép kiểm trên bản mô phỏng

[▶ Video dọc, có tiếng Việt (71 giây)](./Suong-Mai-bon-phep-kiem.mp4) · [Phụ đề rời](./tien-do-vi.srt) · [Lệnh và output kiểm chứng](./terminal.md).

Đây là bản phát lại của terminal thật, dừng ở đầu ra để người xem đọc. Các tệp lệnh chỉ lọc các trường JSON cần thấy. Không dùng giá thị trường thật, không gửi lệnh, không có thông tin tài khoản. Dữ liệu tổng hợp không chứng minh lãi hay tỷ lệ thắng thực. [#67](https://github.com/PhiHungVo00/trading-bot/pull/67) và [#71](https://github.com/PhiHungVo00/trading-bot/pull/71) đã vào main. Bốn thay đổi dưới đây được kiểm **riêng từng nhánh**; clip không phải thông báo phát hành.

| Mốc | Bản chạy | Thao tác |
| --- | --- | --- |
| 00:00 | #74 a91d62e3 | Chạy doctor với thư mục trống và cổng loopback riêng: đủ tài sản PWA; chưa có dịch vụ, dữ liệu và tin; không kiểm tra mạng bên ngoài. |
| 00:13 | #75 313a8e12; #62 b7dbf582 | Tạo bản chốt kế hoạch mẫu bằng #62; đăng ký tại công cụ tiếp nhận của #75. Chưa lấy bộ dữ liệu độc lập, chưa đánh giá. |
| 00:27 | #77 ab132a96 | Tính thử lộ trình ba cặp với dữ liệu tổng hợp của repo: +2,485511 danh nghĩa, −6,479326288 nếu bất lợi trên vốn 1.000 giả lập. Không chấp nhận kết quả, không có khớp lệnh thật. |
| 00:41 | #78 0f2946e6 | 4 nhóm, 2 bộ dữ liệu, 76 tổ hợp, 20 không đóng lệnh. |
| 00:55 | #78 0f2946e6 | 0 quan sát độc lập mới. Không suy ra xác suất thắng; không thăng cấp chiến lược. |

Dựng năm wheel riêng từ mã đóng gói của từng commit (các tệp sửa so với nhánh gốc được đối chiếu theo SHA blob Git); cài không tải phụ thuộc và chạy ngoài checkout. Các lát ghi terminal có đầu ra thật từ PTY; rút gọn bằng jq, không thay số. Khi gõ lại, dùng thư mục trống riêng cho sổ thử; không dùng sổ nghiên cứu thật. Giọng tổng hợp nam tiếng Việt bằng Piper chạy **cục bộ**, không gửi lời dẫn tới dịch vụ ngoài. Không có nhạc.

MP4 H.264 900×1180; AAC mono 44,1 kHz; đã giải mã toàn bộ video/âm thanh và rà khung hình từng cảnh. SHA-256: `529f7b098c642419ac81b89dbb431c8011f5606cbe8e6628057d45c9fd271f54`.

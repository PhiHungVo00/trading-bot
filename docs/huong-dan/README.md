# Sổ tay giao dịch mô phỏng

**[Đọc bản PDF trên điện thoại](So-tay-Trading-Bot.pdf)** · **[Tải bản Word để chỉnh sửa](So-tay-Trading-Bot.docx)**

Không cần tài khoản hay khóa sàn để chạy ví dụ ngoại tuyến. Tài liệu giải thích cách chạy, tùy chỉnh và kiểm tra kết quả; không hướng dẫn giao dịch tiền thật.

| Mục | Nội dung |
|---|---|
| 1–2 | Chọn cách thử, chạy nguồn trên Windows, mở web localhost, lưu sổ spot |
| 3–4 | Đọc số dư, mark, P&L; theo dõi futures, tùy chỉnh phí, rủi ro và chu kỳ |
| 5–6 | Trình tự nến → tín hiệu → khớp mô phỏng → SQLite; kết quả ngoài mẫu và giới hạn |
| 7 | Khôi phục, lỗi mạng, sổ cũ, phân biệt phần sẵn dùng và phần thử |
| 8 | Replay nhiều thị trường trong **một** ví, gross/net và stress budget ([#21](https://github.com/PhiHungVo00/trading-bot/pull/21)) |
| 9 | Tệp cấu hình, validate, replay và watch ([#22](https://github.com/PhiHungVo00/trading-bot/pull/22)) |
| 10 | Start/stop quan sát, **mỗi mã một sổ độc lập** ([#23](https://github.com/PhiHungVo00/trading-bot/pull/23)) |
| 11 | Dashboard v2 với biểu đồ Giá/Vốn, ảnh sổ thật, không phải dữ liệu trực tiếp ([#24](https://github.com/PhiHungVo00/trading-bot/pull/24)) |

> Đường dẫn PR có trạng thái hiện tại; DOCX/PDF là ảnh chụp theo phiên bản. Sau khi chụp bản 1.1, #21 đã gộp vào main; các mục còn lại cần xem PR tương ứng. Một tính năng đang xem xét không tự có trong main. Không hiểu “đã thử Chromium 390 px” là “đã chạy trên máy Android thật”. Không dùng SQLite hoặc NDJSON của người dùng làm dữ liệu phát hành.

### Nhật ký

- **1.1, 28/12/2026:** thêm mục 8–11, bốn nhánh phát triển có kết quả kiểm riêng; ảnh giao diện trước/sau trên sổ BTCUSDT paper. Chưa có kết luận về ứng dụng cài trên thiết bị thật.
- **1.0, 28/12/2026:** 7 mục nền tảng cho bản main sau #20, hướng dẫn miễn phí và thông số thử nghiệm.

### Khi cập nhật tính năng

1. Chạy ví dụ đúng phiên bản hoặc chỉ rõ việc nào chưa kiểm. Với chức năng mới, liên kết PR, ghi trạng thái (đang thử, đã gộp, đã phát hành) và đừng coi các trạng thái này là một.
2. Khi giao diện đổi, thay ảnh bằng ảnh thật có nhãn nguồn/thời gian. Chỉ dùng ví dụ đóng gói hoặc số liệu paper được phép công khai; che mọi đường dẫn cá nhân, thông tin đăng nhập và token.
3. Cập nhật cả DOCX và PDF tại cùng đường dẫn, tăng phiên bản tài liệu, kiểm lại các trang/liên kết. Không kết luận lợi nhuận từ synthetic, không tính tỷ lệ thắng khi chưa có giao dịch đóng.

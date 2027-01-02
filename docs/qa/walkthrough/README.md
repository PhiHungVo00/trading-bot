# Video hướng dẫn Paper Lab — 28/12/2026

[Tải video MP4](paper-lab-huong-dan-2026-12-28.mp4) · 1 phút 52,4 giây · 720×1280 · 1,62 MB · có thuyết minh tiếng Việt và phụ đề. 

SHA-256: `fd8bf51b6a00b83b7821f9e33a7474036118b1c486eff2180ee577ebc157af3a`

## Nội dung và giới hạn

1. Trạm điều khiển web thật sau khi ghép nối; khung đầu tiên được quay sau xác minh phiên. Không có mã ghép nối, token, API key hay tài khoản sàn trong hình.
2. Chọn cặp, khung nến, phân bổ và giới hạn sụt giảm; lưu cấu hình thật qua HTTP. Bấm Bắt đầu rồi Tạm dừng và xác minh trạng thái đã ghi trong supervisor. **Worker tắt ở phiên quay để không truy cập nguồn giá mạng**, nên không khẳng định bot đang nhận giá.
3. Mở **sổ DEMOUSDT độc lập, dữ liệu tổng hợp 2024 đã cũ**, không phải thị trường hay kết quả tiền thật. Số vốn/lãi lỗ, biểu đồ giá/vốn, lịch sử giao dịch và rủi ro đều lấy từ sổ thật đã tạo bằng bộ mô phỏng. Không tạo dữ liệu bằng thao tác UI.
4. Thử tùy chỉnh sáng/tối, hiển thị gọn, VI/EN. Quay trình duyệt mobile 390 px và desktop 1280 px; **chưa quay máy Android/Windows vật lý hay xác minh APK**.

Nguồn UI: [Dashboard PR #24](https://github.com/PhiHungVo00/trading-bot/pull/24), [Supervisor PR #23](https://github.com/PhiHungVo00/trading-bot/pull/23). Trạm điều khiển được quay từ nhánh phát triển cross-platform. Các phần này được ghép vào bản thử cục bộ riêng biệt lúc quay; đây không phải phát hành production.

Thuyết minh là giọng nam tổng hợp, tạo hoàn toàn offline bằng Piper, model [Vietnamese Piper voices · tramvang](https://huggingface.co/vnhellboy/vietnamese-piper-voices). Không nhạc, không gửi văn bản thuyết minh ra dịch vụ. FFmpeg kiểm giải mã toàn file thành công (H264, AAC mono, peak −1,3 dB). Model card có ghi giới hạn nguồn dữ liệu huấn luyện; không phân phối model trong repo.

## Cách thử tại máy mình

Sau khi các tính năng tương ứng đã sẵn sàng trên nhánh dùng để thử:

```sh
python -m tradebot.paper_control --root ./paper-data --worker --open
python -m tradebot.guided_sample --out run/guided-sample
python -m tradebot dashboard --futures-db run/guided-sample/futures-paper.sqlite --port 8766
```

Không nhập API key; giữ riêng mã ghép nối. Lệnh thứ nhất có worker quan sát dữ liệu công khai khi bắt đầu phiên; video đã tắt worker để tránh truy cập mạng. Lệnh thứ hai và thứ ba chỉ dùng dữ liệu tổng hợp ngoại tuyến. Không giao dịch tiền thật.
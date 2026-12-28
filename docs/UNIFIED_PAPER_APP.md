# Vua Cờ Bạc — ứng dụng paper cùng một origin

**PR tích hợp nháp, giữ để chủ dự án duyệt UI. Không bật giao dịch thật.**

## Chạy cùng một phiên trên máy cục bộ

```sh
python -m tradebot.paper_control --root run/practice --open
```

Trình điều khiển bắt đầu ở địa chỉ localhost được in trong terminal. Ghép nối
bằng mã dùng một lần in ở máy chủ. Cùng một phiên trên tab trình duyệt dùng
được Bot, Thị trường, Chiến lược, Tin tức và Cài đặt. Worker công khai chỉ chạy
khi người vận hành thêm `--worker`; không có lệnh sàn trong server này.

| Màn | Đường dẫn |
| --- | --- |
| Bot | `/#bot` |
| Thị trường | `/#watch`; chi tiết `/market/SYMBOL/` |
| Chiến lược | `/lab/` |
| Tin tức | `/news/` |
| Cài đặt | `/#settings` |
| Ví dụ spot riêng biệt | `/sample/` |

Strategy Lab giữ nguyên chức năng so sánh offline với vốn ảo; không tự chọn
hay chạy chiến lược trên tài khoản. News đọc ảnh chụp JSON đã chuẩn hóa do chủ
máy chọn lúc khởi chạy, không tự lấy tin hoặc chạy lệnh. Khi thiếu file, màn
Tin tức hiện ngoại tuyến, không tạo nội dung giả hay giá thật.

Ví dụ cung cấp tùy chọn chủ máy, không cho trình duyệt nhập đường dẫn:

```sh
python -m tradebot.paper_control --root run/practice --news-file run/market-news.json --news-events run/event-context.json --lab-futures-dataset run/futures-history.json
```

Có thể bỏ cả ba tham số nguồn để dùng hai tập tổng hợp trong Lab và màn News
ngoại tuyến. `--lab-spot-csv` cần `--lab-spot-symbol` và `--lab-spot-interval`.
Chiến lược mặc định đòn bẩy 1x; kết quả tổng hợp không chứng minh tỷ lệ thắng
hoặc lợi nhuận thực tế.

## Ranh giới quyền và bảo mật

- `GET /api/lab/catalog`, `POST /api/lab/backtest`, `GET /api/news`, cùng API
  ví cũ đòi bearer của phiên ghép nối. Không mở server thứ hai hoặc proxy qua
  web bên thứ ba; Lab/News nhận trực tiếp logic module cục bộ.
- Token chỉ ở sessionStorage của tab, không nằm trong URL hoặc localStorage.
  Trang Lab/News ghép nối mà mất phiên sẽ về màn nhập mã.
- POST yêu cầu exact Origin và JSON; hạn chế kích thước, loại bỏ duplicate key,
  từ chối nonce/token sai, không nhận đường dẫn từ browser. Backtest chạy một
  lần mỗi lượt cho toàn server. Các API GET bảo vệ từ chối Origin sai.
- Nội dung trang công khai chỉ là shell và ví dụ spot tổng hợp đã ghi nhãn.
  Nguồn cá nhân được chọn lúc chạy chỉ xuất qua các API đã xác thực.
- CSP hash đúng từng script/style đã mount, không nới sang unsafe-inline.
  Không cache trên worker. Không có thanh toán, thông tin khóa sàn hoặc API
  đặt lệnh nào.

## Dependency

- #33 `cd79cefea18d340304bc88ca151ce4276748378f`
- #40 `5d9442fcd23bb755bf82d0b2a983c4c1bb70f582` (thay #24)
- #37 `4b6c3ba8f4118d5362f051582cae2d710cb303d3`
- #41 `4717bfb750bcb62f0eecd9261fe8d5c7e87cac5b`

Mã ghép chính: `tradebot/paired_app.py`, `tradebot/paper_control.py`.
Tiến hành kiểm HTTP thực và E2E Chrome trong `tests/browser_paper_control.py`.
Chưa coi UI là hoàn tất: người dùng chưa duyệt thiết kế hình; nội dung Lab và
News hiện tiếng Việt, chưa có bản dịch giao diện đầy đủ EN. Chưa xác nhận các
gói Android/Windows vật lý sau khi ghép. Phải giữ PR nháp đến khi hoàn tất QA
và có duyệt UI; không gộp dựa vào E2E cục bộ riêng lẻ.

Mốc kiểm cục bộ 28/12: 621 test + 441 subtest; coverage 92,01%, nhánh 87,59%, đoạn thay đổi 96,06% statement / 90,83% branch. Chrome 320/390/1280 đạt flow 5 tab, cả checkout và wheel chạy ngoài repo. Independent axe báo thiếu EN đầy đủ tại Lab/News; bổ sung role region cho #sources rồi cần chạy lại audit. Giữ PR nháp.

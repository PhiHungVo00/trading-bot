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

- #33 `d7159ed37d248e598eb76bd83ec1a4b7dfa32ef5`
- #40 `5d9442fcd23bb755bf82d0b2a983c4c1bb70f582` (thay #24)
- #37 `c5ae21f36df90ca268efb2ff43d3aca5a8047c8e`
- #41 `481baa70a282fe297d1b986a1e1210a34cc1f4b7`
- #42 `b9ac42f37585d8501779fee67e6d45b34caa312f` (independent acceptance harness/workflow)

Mã ghép chính: `tradebot/paired_app.py`, `tradebot/paper_control.py`.
Tiến hành kiểm HTTP thực và E2E Chrome trong `tests/browser_paper_control.py`.
Chưa coi UI là hoàn tất: người dùng chưa duyệt thiết kế hình. Bản Lab/News VI/EN đã đồng bộ; Chrome xác nhận đổi ngôn ngữ trong bản tích hợp, cần chạy lại toàn bộ audit độc lập trên đúng tree mới. Chưa xác nhận các
gói Android/Windows vật lý sau khi ghép. Phải giữ PR nháp đến khi hoàn tất QA
và có duyệt UI; không gộp dựa vào E2E cục bộ riêng lẻ.

Mốc kiểm cục bộ 28/12: 621 test + 441 subtest; coverage 92,01%, nhánh 87,59%, đoạn thay đổi 96,06% statement / 90,83% branch. Chrome 320/390/1280 đạt flow 5 tab, cả checkout và wheel chạy ngoài repo. Independent axe ở bản trước báo thiếu EN và role region tại #sources. Đã đồng bộ các nhánh UI giải quyết cả hai. Chrome W3C trên bản đồng bộ VI/EN chạy 320/390/1280 qua cả 5 tab, đổi ngôn ngữ Lab/News, lọc tin và giữ bộ lọc lúc đổi ngôn ngữ, logout và kiểm chặn truy cập. Independent/hosted audit của #42 cần chạy trên head mới. Giữ PR nháp.

Kiểm CI Python 3.12 từng lỗi reset TCP trong fixture HTTP vì gửi thân GET/HEAD `null` dù server không dùng. Tái hiện packet tách trên server cũ: 11/100 reset. Đã gửi GET/HEAD rỗng như trình duyệt thật và server từ chối thân đọc sai, đọc bỏ tối đa 4 KiB trước phản hồi 400; test giữ nguyên kiểm độ dài đầy đủ, thêm ca split-packet. Sau vá: 100/100 phản hồi hợp lệ đầy đủ, 100/100 từ chối đúng, 0 reset; 28/28 test controller. Không retry hay bỏ qua test. Cũng sửa locator của harness theo tên truy cập VI thực và xác nhận VI/EN (không bỏ test).

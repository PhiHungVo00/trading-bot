# Thu tin chính thức tự động theo lựa chọn chủ máy

**Nháp phụ thuộc PR tích hợp #45 và collector #44; không tính năng giao dịch thật.**

## Bật hoặc không bật

Mặc định **không** tự thu tin từ Internet:

```sh
python -m tradebot.paper_control --root run/practice --open
```

Chỉ chủ máy có nhu cầu kết nối chủ động chọn:

```sh
python -m tradebot.paper_control --root run/practice --open --collect-news --news-every 300
```

Trên Windows có launcher riêng `Start-Paper-Lab-with-News.cmd`. Launcher mặc
định không bật news. Android/Web nối vào máy chủ đã chọn, không tự thu thập tin.
Khi chủ máy đã provision chế độ này, Cài đặt mới hiện nút Bật / Tạm dừng cập
nhật và trạng thái thật của tiến trình. Tiếp tục không gửi thêm lượt tức thời:
giữ cooldown ít nhất 300 giây sau lượt cuối. Lượt đang xử lý có thể hoàn tất yêu
cầu đã được cho phép; khi tạm dừng không được bắt đầu yêu cầu nguồn tiếp theo.

Khi không provision, Cài đặt nêu cách chạy host và không hiện nút giả. Có thể
dùng `--news-file` với snapshot có sẵn nhưng không đồng thời với
`--collect-news` để tránh ghi đè dữ liệu khác. News auto chỉ ghi
`ROOT/news/headlines.sqlite`, `ROOT/news/feed.json` và dấu lượt chưa hoàn tất
`ROOT/news/incomplete-poll.json` cùng khóa host SQLite riêng; không nhận đường dẫn
tùy ý từ trình duyệt. Một root chỉ có một host provision thu tin. Host thứ hai
bị từ chối thay vì gọi trùng nguồn; khóa giữ tới khi lượt đang chạy kết thúc,
và hệ điều hành giải phóng khi tiến trình thoát. Cooldown giữ khi tắt/mở và
dựa trên thời điểm snapshot gần
nhất khi khởi động lại.

## Dữ liệu và trạng thái

- Chỉ dùng collector #44 với ba endpoint RSS chính thức cố định; không dùng
  proxy, API trả tiền, tài khoản hoặc token sàn. Không tải bài báo toàn văn.
- Khi nguồn lỗi, snapshot ghi trạng thái lỗi/thiếu dữ liệu hoặc nguồn cũ đúng
  như collector. Không đổi nguồn để né chặn và không ghép tin tổng hợp vào
  kết quả thật. Giữ chế độ offline bằng cách không provision hoặc pause.
- Nếu lượt mới lỗi trước khi xuất snapshot, API báo trạng thái lỗi mới,
  bản tin giữ lại chỉ là **nguồn cũ** với thời điểm gốc (không thay timestamp),
  nhãn sự kiện bị loại. News hiển thị cả thời điểm lần thu lỗi mới nhất (VI/EN).
  Bối cảnh chỉ được hiện với nguồn hợp lệ có đúng SHA-256 và dấu thời gian
  snapshot mà evaluator thực sự đọc. Dấu lượt chưa hoàn tất ghi trước
  khi xin nguồn và giữ
  qua restart hoặc crash, nên dữ liệu cũ không được trở lại trạng thái tốt.
  Khi lượt sau hoàn tất, dấu này mới được xóa; cooldown vẫn được giữ.
- Không đánh đồng vừa đọc snapshot với giá/tin mới. Giao diện đọc lại local
  snapshot mỗi 30 giây, theo dõi riêng thời điểm nguồn và thời điểm đọc.
- Tin chỉ để xem. Không được chuyển headline thành tín hiệu mua/bán, không có
  mã đặt lệnh. Bộ bối cảnh sự kiện nhận file chuẩn nếu chủ máy cung cấp riêng.
- GET `/api/news/status` và POST `/api/news/poll` cùng Bearer của phiên ghép,
  thay đổi yêu cầu exact Origin + JSON boolean. Chủ máy chưa provision trả 409
  khi gọi bật; không nhận URL hoặc đường dẫn từ request.

## Kiểm chứng

Test unit kiểm opt-out không gọi collector; nguồn thứ nhất đã được nhận trước
pause thì các nguồn kế tiếp bị đánh dấu offline. Kiểm cooldown qua pause/resume
và restart theo snapshot gần nhất, nguồn lỗi, DB không liên quan bị từ chối,
API sai Bearer/Origin và tài khoản đã logout bị từ chối.

```sh
python -m pytest -q tests/test_news_polling.py tests/test_official_news.py tests/test_paper_control.py
PYTHONPATH=. python tests/browser_news_polling.py --browser /path/to/chromium
```

Browser E2E tại 320/390/1280 bật/tắt/tiếp tục trên Settings thật → collector
phân tích RSS fixture đã ghi nhãn synthetic → SQLite → JSON → News thật, đúng
cooldown. Không thử lại các endpoint cloud đã báo lỗi. Chưa nghiệm thu Android/
Windows bản native mới và chưa duyệt UI. Không gộp khi các điều kiện còn thiếu.

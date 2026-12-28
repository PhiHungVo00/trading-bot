# Vua Cờ Bạc — Tin thị trường và sự kiện

Trang đọc bản tin công khai đã được **bộ thu riêng ghi thành JSON**, không
trực tiếp tải nội dung bên ngoài. Không tạo tin giả khi file trống, không gợi
ý mua/bán, đặt lệnh, gửi API key, hay thực thi văn bản trong bản tin.

## Chạy trên máy chủ bot

```sh
python -m tradebot.market_news_ui --feed run/news.json --events run/events.json --port 8769
```

Mở **http://127.0.0.1:8769/news/** ngay trên máy đang chạy lệnh. Cả
`--feed` và `--events` là đường dẫn tùy chọn do chủ máy chọn; nếu chưa có
tệp, màn hiện rõ chưa có dữ liệu. Chỉ truyền tệp context khi đã chạy
evaluator cho đúng tập tin và thị trường cần xem. Dùng Ctrl+C để đóng.
Windows có `scripts\Open-Market-News.cmd` (nhập thêm đường dẫn qua đối số
nếu cần). Màn responsive; không mở loopback ra LAN/Internet; controller
ghép đôi phải có lớp xác thực riêng.

### Sử dụng

- Xem tình trạng ảnh chụp nguồn (có dữ liệu, thiếu một phần, cũ, lỗi,
  ngoại tuyến), thời gian UTC và giờ theo thiết bị, độ trễ kể từ ảnh chụp.
  Mặc định xem ảnh chụp cũ hơn 600 giây là stale; chỉnh
  `--stale-after 900` nếu cần (60–86.400). **Ảnh chụp mới không chứng minh
  mọi nguồn mới**, không có cam kết cập nhật tức thời.
- Tự đọc lại file mỗi 30 giây, hoặc bấm **Làm mới**. Đây là nhịp đọc file,
  không phải nhịp truy vấn sàn hoặc báo chí. Bộ thu công khai phải được
  vận hành riêng. Nếu mất nguồn hoặc file hỏng, màn không giả làm mới.
- Lọc theo tiêu đề/nguồn, loại tin và ký hiệu thị trường. Mốc công bố,
  mốc thu thập, mốc sự kiện và hết hạn (nếu có) được tách riêng. Mở bài
  gốc ở tab khác bằng liên kết HTTPS, thấy tên miền thực; không tự gửi
  tiêu đề, URL, hay nội dung sang dịch vụ khác.
- Mọi mục synthetic đều có nhãn **MẪU GIẢ — KHÔNG PHẢI TIN THẬT**, không
  mở liên kết như tin thật. Không có dữ liệu mẫu tự sinh khi mở trang.
- Bối cảnh sự kiện từ evaluator được gắn nhãn mức độ theo đúng thị trường
  của báo cáo. Chỉ hiển thị mức độ và trạng thái scope, không hiện
  recommendation/reason tùy ý, không thi hành đề nghị nào. Báo cáo cũ
  hơn snapshot hoặc quá hạn không được ghép thành bối cảnh mới; báo cáo
  synthetic không dùng cho tin thật.

## Hợp đồng tệp nguồn

Đọc tối đa 512 KiB, 200 mục. UTF-8 JSON, các khóa trùng bị từ chối. Đầu
vào phiên bản 1; tên category thuộc
`market|exchange|regulation|security|macro|protocol|other`.
Mỗi item có `id`, `title`, `source`, `url`, `category`, `symbols`,
`published_at` (UTC ISO, null nếu không rõ), `observed_at` (UTC ISO),
`is_synthetic` boolean bắt buộc; tùy chọn `event_at`, `expires_at`, `scope`.
Top-level gồm `schema_version:1`, `generated_at`, `source_status` và
`items`. Nguồn và nội dung do file khai báo, UI không chứng thực publisher.
Chỉ chuyển tiếp tiêu đề giới hạn 400 ký tự, tên nguồn và liên kết; không
chuyển bài toàn văn, HTML, hướng dẫn lẫn trong nội dung hay khóa riêng.
Không cho nhập path/URL từ trang trình duyệt.

Tệp evaluator phải qua adapter `tradebot.news_context` (schema phiên bản 1): `paper_only:true`,
`is_synthetic`, `as_of`, `source_status`, `symbol`, `venue`, `events`
với `item_id`, `status`, `risk_level`. Mức `unknown|low|moderate|high|critical`;
trạng thái active/scheduled/excluded/refused. Ngoài ra bắt buộc
`snapshot_generated_at` khớp chính xác mốc UTC và `input_sha256` khớp
SHA-256 **cùng bytes** của file đang đọc, `execution_authorized:false`.
Hash được tính trên bytes đã nạp trong một lần đọc, không đọc lại file
để tránh ghép sai phiên bản khi collector thay thế file nguyên tử.
Nguồn hiện tại phải còn mới và effective ok (kể cả trạng thái từng
publisher hợp lệ); stale/error/partial/offline, report cũ, mismatch
hoặc report evaluator cũ không có binding không gắn nhãn risk.
Hash chỉ xác nhận hai file có quan hệ, không chứng thực publisher hoặc
chống sửa file nếu tác nhân đã có quyền ghi máy chủ. Phải dùng adapter
cục bộ đáng tin. Lọc theo item ID và thị trường được evaluator đánh giá;
không diễn giải khuyến nghị trong file.

## Kiểm thử

HTTP chỉ cho GET `/news/`, `/news/feed`, yêu cầu loopback Host, không CORS,
CSP hash script/style. Không POST, không cho đường dẫn qua query string.
Tests kiểm malformed/oversized JSON, duplicate ID/field, link nguy hiểm,
timestamp tương lai, trạng thái nguồn và event stale, XSS ký tự như văn bản.
Script browser tùy chọn `tests/browser_market_news.py` kiểm tương tác thật
320/390/1280px với fixture **gắn nhãn mẫu QA**; không coi đó là tin thật.

Bộ thu `official_news` có thể xuất thêm `sources`: các trường `source`,
`status`, `last_success`, `accepted`, `rejected`. Màn hiển thị trạng thái
riêng từng publisher (Federal Reserve, SEC, Kraken), không đưa nội dung
lỗi thô. Ví dụ vận hành bộ thu riêng:

```sh
python -m tradebot.official_news --out run/market-news.json --db run/market-news.sqlite --once
python -m tradebot.market_news_ui --feed run/market-news.json
```

Thử thật ngày 28/12/2026: snapshot lúc 09:38:06 UTC từ bộ thu báo lỗi cả
ba nguồn và không có mục hợp lệ. Màn đọc đúng trạng thái lỗi và 0 mục,
không tự lấy tin thay thế hoặc tự tạo tin. Cần kết nối Internet hợp lệ
để bộ thu có tin mới; không coi phép thử này là thu thập tin thành công.

Màn hỗ trợ nút VI/EN và lựa chọn chung `paperlab.ui.language`. Nhãn
trạng thái, bộ lọc, thời điểm, điều hướng, chú thích rủi ro và thông báo
lỗi đều đổi ngôn ngữ. Tiêu đề do publisher cung cấp giữ nguyên chữ,
không tự dịch hoặc tóm tắt làm thay đổi nội dung tin. Khắc phục
`aria-prohibited-attr` của danh sách publisher bằng vùng ngữ nghĩa.
Đã kiểm Chromium + axe-core 320/390/1280 với EN fixture, EN nguồn lỗi
thực tế và VI nguồn lỗi thực tế; không còn vi phạm axe ở các trạng thái
đó. Script browser hỗ trợ `--axe <axe.min.js>` tự kiểm lại.

Nếu bộ thu tự động thất bại trước khi ghi snapshot mới, controller trả
trạng thái stale/error và `last_poll_failed_at`; UI giữ rõ mốc ảnh chụp
cũ và giờ lần thu thất bại, không để badge mẫu che mất trạng thái lỗi.
Hồi quy HTTP kiểm digest sai/mốc thời gian sai, report từ ảnh chụp cũ,
source degraded và ký tự surrogate độc hại: không gắn risk nhầm hoặc
làm hỏng phản hồi UTF-8. Báo cáo trực tiếp từ evaluator cũ có thể vẫn
xem riêng bằng CLI, nhưng không được coi là bối cảnh đã xác minh.

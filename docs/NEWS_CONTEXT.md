# Từ bộ thu tin đến ngữ cảnh nghiên cứu an toàn

Kết nối trực tiếp file JSON schema 1 do `tradebot.official_news` ghi với
`tradebot.event_risk`, bằng adapter có giới hạn dữ liệu, đối chiếu trạng
thái và ghi báo cáo nguyên tử. **Không có lệnh, không tự chọn chiến lược,
không điều chỉnh ký quỹ tự động, không gửi thông tin sang AI hoặc sàn.**

```sh
python -m tradebot.official_news --out run/market-news.json --db run/market-news.sqlite --once
python -m tradebot.news_context --input run/market-news.json --out run/events.json --symbol BTCUSDT --venue binance
python -m tradebot.market_news_ui --feed run/market-news.json --events run/events.json
```

Ba lệnh tương ứng bộ thu công khai, adapter offline, UI chỉ đọc.
Adapter chỉ cần file sẵn có; không gọi mạng hay yêu cầu chạy lại bộ thu
khi nguồn đang lỗi. Chạy lại adapter sau mỗi snapshot mới, cho đúng cặp
và venue đang nghiên cứu. `--as-of` cho phân tích lịch sử, phải là UTC;
mặc định dùng UTC hiện tại. `--synthetic` dành riêng cho dữ liệu mẫu,
không dùng với tin thực. Báo cáo ghi atomically tại `--out`; cấm ghi
đè input. Khi file nguồn lỗi, adapter vẫn xuất trạng thái unknown,
abstain và mã thoát 2 để UI/runner biết không có ngữ cảnh mới.

## Hai lớp ngữ cảnh khác nhau

1. **Tiêu đề thông tin**: bộ thu RSS hiện mới có title/source/URL,
   category, mốc công bố và quan sát, scope asset nếu nguồn nêu rõ.
   Adapter kiểm host công khai đúng loại nguồn, UTC, publication <=
   observed <= generated <= as_of. Phân loại category và scope rõ ràng
   (broad_market, matching_symbol, other_symbol, unmapped). Không đoán
   mã coin, hướng giá, sự cố hay lịch họp từ tiêu đề. Công bố số mục,
   category, phạm vi, độ cũ quan sát và unknown risk, không chuyển tiêu
   đề/summary/HTML vào evaluator hoặc báo cáo. Tin cũ hơn giới hạn quan
   sát mặc định 24h mang nhãn stale; không giả là thông tin mới.
2. **Sự kiện đã xác minh có cấu trúc**: cần metadata do nguồn cung cấp
   hoặc được xác minh rõ ràng: event_type, scope, symbol/venue, event_at,
   expires_at. Trình `event_risk` có allowlist host theo loại sự kiện,
   thời gian công bố/quan sát/cutoff/expiry, lịch hiệu lực, và venue/symbol.
   Adapter giữ nguyên luật đó và từ chối cửa sổ hiệu lực dài hơn 7 ngày
   sau thời điểm muộn hơn giữa sự kiện và quan sát. Không tự sinh
   `event_type` hay `expires_at`. Bản tin Kraken thông thường chỉ là
   thông tin; không coi giống sự cố Coinbase vì tên sàn khác. Chỉ báo
   cáo đúng mức risk_level của sự kiện đủ cấu trúc; các đề nghị pause/
   reduce ở engine cũ là cờ nghiên cứu giấy, **không** phải hướng dẫn
   thực thi. Adapter luôn ghi `execution_authorized:false`.

Nếu snapshot lỗi/offline/partial/stale, sai thời điểm, hoặc từng nguồn
báo lỗi mâu thuẫn với top-level ok, trả unknown/abstain, không tạo sự kiện.
Bản ghi quan sát sau cutoff không làm đổi thông tin/risk tại cutoff.
Digest file raw dùng tái lập có thể khác nếu bổ sung suffix mặc dù
ngữ cảnh quá khứ giữ nguyên. Trùng ID, host giả, window quá dài và dữ
liệu mẫu nhầm chế độ không cho chấm điểm. Đọc tối đa 512 KiB/200 items,
32 publisher, duplicate JSON key bị từ chối.

Schema kết quả tương thích với UI `market_news_ui`:
`schema_version,paper_only,is_synthetic,as_of,source_status,symbol,venue,policy,events`;
thêm `context_state`, `snapshot_generated_at`, `input_sha256`,
`informational_context` và `execution_authorized:false`. UI chỉ dùng
risk label khi report còn phù hợp snapshot, thời gian, trạng thái nguồn;
synthetic không được gắn nhãn tin thật. Không tự động truyền recommendation
vào watch, broker hay execution.

## Bằng chứng chạy thật CLI (file cục bộ)

| Đầu vào | Kết quả | Phân loại |
|---|---|---|
| Snapshot bộ thu công khai 28/12/2026 09:38:06 UTC: Federal Reserve, SEC, Kraken đều error; 0 mục | Unknown, abstain, 0 sự kiện; mã thoát 2 | Kết quả truy cập thực tế không thành công; [JSON](qa/news-context/actual-source-error.json) |
| Snapshot từ phép thử HTTP cục bộ của collector, 08:00 UTC, title Fed gắn is_synthetic=true | Informational_only, abstain, một tiêu đề, risk unknown | Mẫu kiểm thử, không phải tin thật; [JSON](qa/news-context/collector-fixture.json) |
| Fixture sự kiện có cấu trúc giả lập | Structured_context, cờ paper pause theo phạm vi Coinbase, có active/scheduled | Mẫu kiểm thử, không phải sự kiện thật; [JSON](qa/news-context/structured-fixture.json) |

Kiểm thêm: đưa các file trên vào đúng bộ đọc News UI; snapshot lỗi vẫn
hiện lỗi và 0 mục, hai mẫu synthetic không được gắn risk context thật.
Không thử lấy nguồn khác thay cho nguồn đã bị lỗi. Để hoạt động với tin
công khai mới, bộ thu phải kết nối được nguồn chính thức; hiện chưa có
bằng chứng lấy thành công tin mới ở lần kiểm tra này.

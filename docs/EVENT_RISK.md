# Bối cảnh rủi ro sự kiện cho mô phỏng

Đọc snapshot JSON cục bộ bằng Python 3.11 trở lên. Kết quả là cờ rủi ro để nghiên cứu trên sổ mô phỏng. Lệnh chỉ in JSON và không đọc thông tin tài khoản, truy cập mạng, đổi cấu hình chiến lược hay gửi lệnh.

```sh
python -m tradebot.event_risk --input examples/event-risk-synthetic.json --as-of 2026-01-15T14:00:00Z --symbol BTCUSDT --venue coinbase --synthetic
```

File ví dụ dùng thời gian và sự kiện giả lập. URL minh họa nguồn phát hành và không phải bằng chứng cho dữ liệu mẫu. Với bộ dữ liệu này, BTCUSDT trên Coinbase có cờ `pause` do tình huống sàn gián đoạn. Đổi `--venue binance` để thấy `reduce` từ lịch FOMC và quyết định cấu trúc thị trường. Với dữ liệu thật, bỏ `--synthetic` và khai báo `is_synthetic: false` theo từng bản ghi.

## Hợp đồng dữ liệu

Dùng snapshot JSON phiên bản 1 chung với luồng tin tức. Ghi file theo kiểu thay thế nguyên tử. Lưu riêng snapshot ở từng thời điểm nếu cần chạy lại lịch sử.

| Trường snapshot | Ý nghĩa |
|---|---|
| `schema_version` | Số nguyên `1`. |
| `generated_at` | Thời gian phát hành snapshot, theo UTC. |
| `source_status` | `ok`, `partial`, `stale`, `error` hoặc `offline` tại thời điểm snapshot. |
| `items` | Các bản ghi tin tức và sự kiện trong snapshot. |

Mỗi bản ghi dùng `id` duy nhất và ổn định theo sự kiện, `published_at` là thời điểm nguồn công bố thông tin tương ứng, `observed_at` là thời điểm bộ thu thập thực sự thấy thông tin đó, `url` là liên kết nguồn HTTPS, cùng `category`, `symbols`, và boolean `is_synthetic`. Các timestamp dùng RFC 3339 với giây và hậu tố `Z` hoặc `+00:00`. Khi nguồn cập nhật lịch hay trạng thái, lưu bản mới ở snapshot mới với thời điểm quan sát mới. Khi sự cố được xác nhận đã kết thúc hoặc lịch bị hủy, bỏ bản ghi rủi ro tương ứng khỏi snapshot mới và giữ snapshot cũ để phát lại.

Một mục đủ điều kiện chấm điểm cần có thêm metadata đã xác minh:

| Trường bổ sung | Giá trị |
|---|---|
| `scope` | `broad_market` đi cùng `symbols: []`; `symbols` đi cùng danh sách mã chính xác như `["BTCUSDT"]`. Với sự cố của sàn, phạm vi rộng chỉ áp dụng trên sàn đó. Tên mạng, ticker và cặp giao dịch cần được ánh xạ rõ ở bộ thu thập. |
| `event_type` | Loại sự kiện có trong bảng quy tắc bên dưới. |
| `event_at` | Thời gian dự kiến với lịch định trước, hoặc thời điểm sự kiện đã xảy ra. |
| `expires_at` | Kết thúc khoảng hiệu lực, do người thu thập khai báo từ chính sách nghiên cứu. Phải sau cả `event_at` và `observed_at`. |
| `venue` | Bắt buộc là `coinbase` khi nguồn là `status.coinbase.com`. Bỏ trường này với nguồn khác. Khi đánh giá sự cố sàn, cung cấp `--venue` theo thị trường đang nghiên cứu. |

Các trường `title`, `summary` và `source` dành cho hiển thị. Trình đánh giá không dùng nội dung các trường đó. URL được kiểm tra hostname chính xác theo loại sự kiện. Bộ thu thập chịu trách nhiệm xác minh tài liệu nguồn, thời gian, phạm vi và loại sự kiện trước khi ghi metadata. Một URL chính thức tự nó không chứng minh nội dung JSON. Dùng mã thị trường đúng định dạng của dữ liệu mô phỏng và phân biệt rõ testnet với mainnet.

## Quy tắc phiên bản 1

| Category | Event type | Nguồn cho phép | Điểm |
|---|---|---|---:|
| `macro` | `rate_decision` (lịch) | [Lịch FOMC của Federal Reserve](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) | 3 |
| `macro` | `inflation_release` (lịch) | [Lịch CPI của BLS](https://www.bls.gov/schedule/news_release/cpi.htm) | 3 |
| `exchange` | `exchange_maintenance` (lịch), `exchange_degraded` | [Coinbase Status](https://status.coinbase.com/api) | 2 |
| `exchange` | `exchange_outage` | [Coinbase Status](https://status.coinbase.com/) | 4 |
| `regulation` | `market_structure_decision` | [Ví dụ quyết định ETP của SEC](https://www.sec.gov/newsroom/speeches-statements/gensler-statement-spot-bitcoin-011023) | 2 |
| `regulation` | `trading_suspension` | [Thông báo đình chỉ giao dịch của SEC](https://www.sec.gov/enforcement-litigation/trading-suspensions) | 3 |
| `protocol` | `protocol_upgrade` (lịch) | [Thông báo Pectra của Ethereum Foundation](https://blog.ethereum.org/2025/04/23/pectra-mainnet) | 2 |
| `protocol` | `network_disruption` | [Thông báo sự cố Sepolia của Ethereum Foundation](https://blog.ethereum.org/en/2025/03/05/sepolia-pectra-incident) | 3 |
| `security` | `confirmed_security_incident` | `blog.ethereum.org`, `status.coinbase.com` | 4 |

Chỉ đánh giá snapshot phát hành tại hoặc trước `--as-of`. Bản ghi có `observed_at` sau cutoff bị bỏ qua trước khi kiểm tra ID trùng hay các trường khác. Bản ghi nhìn thấy tại cutoff phải có `published_at <= observed_at <= generated_at`. Sự kiện đã xảy ra cần có `event_at <= observed_at`. Lịch có hiệu lực từ `event_at - scheduled_lead_seconds` đến trước `expires_at`, luôn mang trạng thái `scheduled`. Thiếu phép xác minh không biến thời điểm lịch thành sự kiện đã xảy ra. Mọi bản ghi có cùng `id` nhìn thấy trong một snapshot đều bị từ chối. Bộ thu thập cần quy về cùng ID khi nhiều tài liệu cùng mô tả một sự kiện.

Báo cáo mang `paper_only: true`, cấu hình đã áp dụng, trạng thái nguồn và danh sách `events` theo `item_id`, với `status`, `risk_level`, `score` và mã `reason`. Mỗi cảnh báo chỉ ảnh hưởng đến ngữ cảnh mô phỏng:

- `pause` khi nguồn được báo lỗi hoặc offline, file đầu vào không đọc được, hay sự kiện đủ điều kiện có điểm từ `pause_score`.
- `reduce` khi điểm cao nhất đạt `reduce_score` và dưới `pause_score`. Không cộng điểm qua nhiều bản ghi.
- `abstain` khi snapshot thiếu, cũ, ở tương lai hoặc không có dữ liệu đủ điều kiện, trừ lỗi đọc file và trạng thái nguồn bị gián đoạn đã nêu ở trên. Một bản ghi bị từ chối có lý do riêng. Các bản ghi hợp lệ vẫn có thể đưa ra cảnh báo thận trọng hơn.

Lệnh trả mã 2 khi không thể đọc hoặc diễn giải file, cấu hình hay thời điểm snapshot. Snapshot có trạng thái nguồn hợp lệ vẫn cho báo cáo với mã 0, kể cả khi khuyến nghị `pause`. Cờ rủi ro không kết luận hướng giá hay nguyên nhân biến động.

## Tùy chỉnh và kiểm định

Truyền `--policy policy.json` để thay các giá trị mặc định. File tùy chọn phải có `schema_version: 1` và có thể ghi đè các trường sau:

```json
{
  "schema_version": 1,
  "max_snapshot_age_seconds": 900,
  "max_observation_age_seconds": 86400,
  "scheduled_lead_seconds": 1800,
  "reduce_score": 2,
  "pause_score": 4
}
```

Hai giới hạn độ tuổi nhận số nguyên từ 1 đến 604800 giây, thời gian báo trước từ 0 đến 86400 giây. Ngưỡng điểm tuân theo `1 <= reduce_score < pause_score <= 4`. Với lịch công bố sớm, bộ thu thập cần xác nhận lại từ nguồn trong giới hạn độ tuổi quan sát và không hồi tố thời điểm đã biết.

Để kiểm định thay đổi, cố định policy trước mỗi giai đoạn ngoài mẫu và lưu snapshot, cutoff, symbol, venue cùng kết quả. Đối chiếu với mô phỏng cùng chiến lược, chi phí, khoảng thời gian và điều kiện thanh khoản tương đương. Theo dõi tỷ lệ thiếu dữ liệu, số lần `reduce`/`pause`, thời gian đứng ngoài, drawdown và chi phí cơ hội. Chỉ thay ngưỡng thủ công sau khi xem kết quả trên nhiều giai đoạn chưa dùng để chỉnh. Dữ liệu giả lập chỉ kiểm tra đường đi và tính nhất quán của quy tắc.

## Nối với bộ thu tin và giao diện

Dùng [adapter news_context](NEWS_CONTEXT.md) thay cho gọi evaluator trực tiếp
với file của collector. Adapter phân biệt tiêu đề thông tin (risk unknown,
không tự suy event metadata), trạng thái nguồn và sự kiện có cấu trúc;
xuất báo cáo atomically cho màn News. Nếu nguồn không khả dụng, adapter
trả unknown/abstain và không cho phép thực thi. API evaluator cũ vẫn giữ
hành vi cờ nghiên cứu giấy độc lập để tương thích các phép replay cũ.

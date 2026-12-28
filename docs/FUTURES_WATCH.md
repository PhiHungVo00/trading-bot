# Theo dõi futures bằng giá thị trường, vốn hoàn toàn ảo

Đây là **forward paper trading**: chương trình đọc dữ liệu hợp đồng USDⓈ-M công khai, giữ một sổ mô phỏng trong SQLite trên máy của mình. Không dùng API key, không đăng nhập sàn, không gửi lệnh kể cả lệnh sàn demo. Việc kết nối [Binance Demo](DEMO_EXCHANGE.md) là một bước đọc độc lập, không xác minh giao dịch nào đã khớp. Không cần tài khoản thật.

Các lần kiểm lịch sử [BTC và ETH 2024–2025](research/2024-2025/README.md) không chứng minh lợi thế ròng. Vì vậy **`futures watch` mặc định đứng ngoài (`cash`)**, không tự tăng đòn bẩy hoặc tự chọn tham số dựa vào báo cáo đã thấy. Muốn theo dõi một giả thuyết cụ thể phải truyền `--strategy trend`, `always-long` hoặc `always-short` chủ động và dùng một sổ khác. Cả bốn vẫn chỉ chạy mô phỏng.

## 1. Kiểm dữ liệu và vận hành, không mở vị thế

```sh
python -m tradebot futures watch --symbol BTCUSDT --interval 1m --limit 240 --cycles 2 --every 15 --db run/btc-cash.sqlite --json
python -m tradebot futures status --db run/btc-cash.sqlite --json
```

Mặc định vốn đầu là 10.000 đơn vị **USDT mô phỏng**, không phải 10 triệu VND. Nếu nến chưa đóng thì không có bản ghi mới. Hai lần đọc có thể cùng một nến; đó là bình thường. Số lần đọc **khác số lệnh**, lợi nhuận 0 phần trăm và chưa có giao dịch không có nghĩa tỷ lệ thắng 100 phần trăm.

## 2. Thử một chiến lược đã cố định, qua ngày sau

Ví dụ chỉ để thử cơ chế mở long/short, **không phải khuyến nghị giao dịch**:

```sh
python -m tradebot futures watch --symbol BTCUSDT --interval 1m --limit 1440 --every 30 --strategy trend --fast 8 --slow 24 --db run/btc-trend-8-24.sqlite --json
```

* Mỗi file chỉ gắn với một tài sản, khung thời gian, chiến lược và thông số vốn/rủi ro. Đổi chiến lược/cấu hình phải dùng file mới, không đổi quy tắc sau khi nhìn lợi nhuận rồi gọi kết quả là kiểm thử độc lập.
* Bỏ `--cycles` để chạy liên tục **chừng nào máy và tiến trình còn hoạt động**. Ctrl+C để dừng tiến trình. Tắt máy không đồng nghĩa bot còn chạy; không có dịch vụ tự bật/điều khiển tài khoản từ xa.
* Tín hiệu chỉ dùng nến đã đóng và đã đọc thật. Lần đầu tính bối cảnh từ lịch sử, không tạo lệnh giả về quá khứ. Giá mở đủ điều kiện phải đến sau mốc quan sát tín hiệu. Một lệnh mô phỏng được ghi nhận khi có dữ liệu nến đóng tương ứng, chứ không khớp trực tiếp ở sàn. Tín hiệu cũ không được tự tạo lại vì đã bỏ lỡ lần quan sát khi máy tắt.
* Sổ lưu vị thế, giá đánh dấu, funding, phí/trượt giá, vốn, mức sụt giảm và thanh lý mô phỏng. Mô hình ký quỹ cô lập đơn giản hóa, không biết độ sâu thị trường, trượt giá thực tế hay thứ tự từng tick, không đảm bảo giới hạn lỗ.
* Dữ liệu được kiểm dải thời gian liên tục, thời điểm nến đóng và lịch sử chồng lên sổ. Nếu lỗi mạng tạm thời, chương trình đợi trước lần đọc tiếp. Nếu lịch sử bị sửa, không có dải nối hoặc sàn chặn, dừng thay vì tự điền dữ liệu, dùng sàn khác hoặc tạo khớp mới.

## 3. Dừng mô phỏng và kiểm sổ

Dùng terminal thứ hai, thay đúng đường dẫn sổ đang chạy:

```sh
python -m tradebot futures status --db run/btc-trend-8-24.sqlite --json
python -m tradebot futures halt --db run/btc-trend-8-24.sqlite --json
python -m tradebot futures resume --db run/btc-trend-8-24.sqlite --json
```

`halt` chặn mô phỏng mở vị thế mới, hủy các ý định chưa đến thời điểm thực hiện và lên lịch thoát vị thế ở thời điểm giá mở hợp lệ sau yêu cầu dừng. Cần có dữ liệu tiếp theo mới cập nhật được lệnh mô phỏng; trong lúc tắt mạng không thể biết mức lỗ hoặc lãi mới. Dữ liệu mark, funding và thanh lý của vị thế chưa đóng vẫn được tính khi có feed hợp lệ. `resume` không tự mở lại vị thế và không gỡ khóa do vượt ngưỡng rủi ro. Hai lệnh chỉ sửa SQLite cục bộ, không tác động đến tài khoản sàn.

## 4. Tiếp tục sau gián đoạn

Giữ đúng sổ và cấu hình. `--limit` là số nến chồng từ API, có thể tăng (tối đa 5.000) để nối lại sau thời gian gián đoạn. Khi khởi động lại, cửa sổ tải về phải chứa ít nhất nến cuối đã ghi trong sổ để đối chiếu cả giá và funding. Nếu vẫn không nối được, giữ sổ cũ để kiểm tra; bản chạy với sổ mới phải ghi nhận rõ việc bắt đầu thí nghiệm mới. Không sửa trực tiếp sổ để tạo kết quả đẹp. Khi lịch sử đã được sàn thay đổi hoặc funding được công bố muộn, phải kiểm lại nguồn và xử lý một cách minh bạch; không thay giá đã dùng hoặc cộng funding hai lần. Mỗi ledger chỉ nên có duy nhất một tiến trình theo dõi. Sổ mô phỏng dùng toàn bộ lịch sử từ lúc bắt đầu để đối chiếu lại kết quả, giới hạn 50.000 nến (khoảng 34,7 ngày với khung 1 phút, tính cả lịch sử ban đầu); chạm giới hạn thì dừng và giữ sổ, không tự gộp hai thí nghiệm. Giới hạn này phù hợp công cụ nghiên cứu, không phải hạ tầng khớp lệnh 24/7 không giới hạn.

## 5. Ghi nhật ký có thể rà lại

Có sẵn lệnh khởi chạy foreground độc lập bằng thư viện chuẩn Python. Nó chuyển JSON lines (mỗi lần đọc một dòng) sang file cục bộ, ghi lỗi sang file khác, và không tạo dịch vụ nền. Từ thư mục dự án:

```sh
python scripts/run_futures_paper.py --symbol BTCUSDT --interval 1m --strategy cash --db run/btc-cash.sqlite --log run/btc-cash.ndjson
```

Thẻ `feed_status` cho biết `warming` (nhận dữ liệu lần đầu), `updated` (nến mới), `unchanged` (không có nến mới), `error`, `backoff`, `stale` (đợi) hoặc `blocked`, `revision`, `gap` (dừng). `ledger_validated` xác nhận sổ chấp nhận mẫu; `ledger_updated` chỉ có khi thêm nến chưa từng ghi. Nếu feed có mẫu hợp lệ nhưng sổ từ chối, dòng log có `ledger_rejection` (`stale`, `gap` hoặc `revision`) và lý do trong `detail`. Không lấy kết quả từ một lần báo lỗi làm số dư mới. `observed_at` là lúc đọc xong; `last_good_end` là cuối dải nến hợp lệ. `trade_count` là số bản ghi khớp mô phỏng; `closed_trades`, `win_rate` (null nếu chưa đóng giao dịch), `fees_paid`, `funding_net`, `total_return`, `max_drawdown`, `liquidations`, `final_equity` là các số liệu kết quả. Lệnh `status --json` trả cả lịch sử, trong khi log `watch` bỏ chuỗi vốn và danh sách giao dịch đầy đủ để tránh lặp cả sổ ở mỗi dòng.

Giữ file DB và log ngoài Git. Theo dõi tuổi quan sát, thời gian nến cuối, số giao dịch đóng, drawdown, lãi/lỗ **ròng sau chi phí** và thời gian thử ngoài mẫu trước khi quyết định có tiếp tục nghiên cứu. Không suy ra kết quả tương lai từ vài lần poll hoặc một đợt tăng giá.
